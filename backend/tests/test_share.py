import asyncio
import logging

import httpx
import pytest
from nfiforge import share
from nfiforge.access import clean as clean_access
from nfiforge.dashboard import routes
from nfiforge.dashboard import statistics as dashboard
from test_access import _cfg
from test_phase0 import _signin, _wait

# key parts that would carry an amount; none may appear anywhere in a share answer
BANNED = ("stake", "amount", "balance", "wallet", "abs", "price", "rate", "cost", "capital", "fiat", "fee", "funding")


def _keys(node, path=""):
  if isinstance(node, dict):
    for key, value in node.items():
      yield f"{path}.{key}", key
      yield from _keys(value, f"{path}.{key}")
  elif isinstance(node, list):
    for value in node:
      yield from _keys(value, path)


def _numbers(node):
  if isinstance(node, dict):
    for value in node.values():
      yield from _numbers(value)
  elif isinstance(node, list):
    for value in node:
      yield from _numbers(value)
  elif isinstance(node, int | float) and not isinstance(node, bool):
    yield node


def _amounts(state, history):
  # every amount-like number the bot gave us
  out = set()
  for trade in [*(state.get("status") or []), *history]:
    for key, value in trade.items():
      if any(banned in key for banned in BANNED) and isinstance(value, int | float) and not isinstance(value, bool):
        out.add(float(value))
  for value in (state.get("balance") or {}).values():
    if isinstance(value, int | float):
      out.add(float(value))
  return {value for value in out if abs(value) > 1}  # 0 / 1 turn up as counts and leverage


def _no_amounts(answer, state, history):
  for path, key in _keys(answer):
    assert not any(banned in key.lower() for banned in BANNED), f"amount-like key {path}"
  leaked = _amounts(state, history) & {float(number) for number in _numbers(answer)}
  assert not leaked, f"amounts in the answer: {leaked}"


def test_bot_view_math():
  day = 86400 * 1000
  now = 1_700_000_000.0
  today = (now - now % 86400) * 1000
  state = {
    "balance": {"starting_capital": 1000, "total": 1150},
    "config": {"max_open_trades": 4, "exchange": "bybit"},
    "status": [{"pair": "A/USDT", "profit_abs": 23, "total_profit_ratio": 0.05, "stake_amount": 400, "leverage": 3}],
  }
  history = [
    {
      "open_timestamp": today - 40 * day,
      "close_timestamp": today - 39 * day,
      "close_profit_abs": 120,
      "close_profit": 0.12,
    },
    {
      "open_timestamp": today - 3 * day,
      "close_timestamp": today - 2 * day,
      "close_profit_abs": -110,
      "close_profit": -0.1,
    },
    {"open_timestamp": today, "close_timestamp": today + 1000, "close_profit_abs": 160, "close_profit": 0.16},
  ]
  view = share.bot_view(state, history, "Bot 1", dict.fromkeys(share.OPTS, True), now=now)
  summary = view["summary"]
  assert summary["all"] == 17.0 and summary["today"] == pytest.approx(160 / 1010 * 100, abs=1e-3)
  assert summary["week"] == pytest.approx(50 / 1120 * 100, abs=1e-3) and summary["month"] == summary["week"]
  assert summary["won"] == pytest.approx(66.667, abs=1e-3) and summary["profit_factor"] == pytest.approx(
    280 / 110, abs=0.01
  )
  assert summary["drawdown"] == pytest.approx(-110 / 1120 * 100, abs=1e-3)
  assert (
    summary["open"] == pytest.approx(23 / 1170 * 100, abs=1e-3) and summary["slots"] == 1 and summary["slots_max"] == 4
  )
  assert [point[1] for point in view["equity"]] == [100.0, 112.0, 101.0, 117.0]
  assert [daily_row["pct"] for daily_row in view["daily"]] == [
    12.0,
    pytest.approx(-110 / 1120 * 100, abs=1e-3),
    pytest.approx(160 / 1010 * 100, abs=1e-3),
  ]
  assert view["open"][0]["pct"] == 5.0 and view["closed"][0]["pct"] == 16.0
  _no_amounts(view, state, history)
  # switches off: no lists, no tags, no exchange
  off = share.bot_view(state, history, "Bot 1", dict.fromkeys(share.OPTS, False), now=now)
  assert "open" not in off and "closed" not in off and off["exchange"] is None
  # no starting capital: no account percentages rather than wrong ones
  bare = share.bot_view({"status": []}, history, "x", dict.fromkeys(share.OPTS, False), now=now)
  assert bare["summary"]["all"] is None and bare["equity"] == [] and bare["daily"] == []


def test_clean():
  ok = share.clean({"name": "friends", "bots": ["A"], "days": 30, "positions": 1}, ["A", "B"])
  assert ok == {
    "name": "friends",
    "bots": ["A"],
    "days": 30,
    "opts": {"positions": True, "trades": False, "tags": False, "names": False},
  }
  for bad in (
    {"name": "", "bots": ["A"]},
    {"name": "x", "bots": []},
    {"name": "x", "bots": ["C"]},
    {"name": "x", "bots": ["A"], "days": 0},
  ):
    with pytest.raises(ValueError):
      share.clean(bad, ["A", "B"])


async def test_share_links(fake, tmp_path, key_file):
  _, url, _ = fake
  from nfiforge.app import create_app

  app = create_app(_cfg(url, tmp_path))
  transport = httpx.ASGITransport(app=app)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=transport, base_url="http://t") as anon,
  ):
    await _signin(app, admin)
    fake_bot = app.state.bots["Fake"]
    assert await _wait(lambda: fake_bot.state["connected"] and fake_bot.history and fake_bot.state["status"])

    # making one: admins only, checked
    body = {"name": "friends", "bots": ["Fake"], "days": 7, "positions": True, "trades": True, "tags": True}
    assert (await anon.post("/api/manage/shares", json=body)).status_code == 401
    assert (await admin.post("/api/manage/shares", json={**body, "bots": ["Nope"]})).status_code == 422
    made = (await admin.post("/api/manage/shares", json=body)).json()
    code = made["code"]
    assert made["path"] == f"/s/{code}" and len(code) >= 40
    listed = (await admin.get("/api/manage/shares")).json()
    assert listed[0]["name"] == "friends" and "code" not in listed[0] and listed[0]["expires"]

    retrieve = f"/api/manage/shares/{made['id']}/link"
    assert listed[0]["recoverable"] and code not in str(listed) and "enc:" not in str(listed)
    assert code not in str(app.state.db.shares())
    assert (await anon.post(retrieve, json={})).status_code == 401
    recovered = await admin.post(retrieve, json={})
    assert recovered.json() == {"path": made["path"]} and recovered.headers["cache-control"] == "no-store"
    key = key_file.read_bytes()
    key_file.unlink()
    assert (await admin.post(retrieve, json={})).status_code == 409
    key_file.write_bytes(key)
    key_file.chmod(0o640)
    assert (await admin.post(retrieve, json={})).status_code == 409
    unsafe = (await admin.post("/api/manage/shares", json=body)).json()
    assert not unsafe["recoverable"] and unsafe["code"] not in str(app.state.db.shares())
    assert (await admin.delete(f"/api/manage/shares/{unsafe['id']}")).status_code == 200
    key_file.chmod(0o600)
    assert (await admin.post(retrieve, json={})).json()["path"] == made["path"]

    # opening it: no account needed, only the shared bot, no amounts anywhere, not cached
    response = await anon.get(f"/api/share/{code}")
    assert (
      response.status_code == 200
      and response.headers["cache-control"] == "no-store"
      and "noindex" in response.headers["x-robots-tag"]
    )
    page = response.json()
    assert page["title"] == "friends" and [bot["name"] for bot in page["bots"]] == ["Bot 1"]  # names off
    assert page["bots"][0]["open"] and page["bots"][0]["closed"]
    _no_amounts(page, fake_bot.state, list(fake_bot.history.values()))
    assert (await admin.get("/api/manage/shares")).json()[0]["opens"] == 1
    # nothing else opens without an account
    for path in ("/api/bots", "/api/bots/Fake/state", "/api/view", "/api/settings"):
      assert (await anon.get(path)).status_code == 401

    # wrong and revoked codes look the same
    assert (await anon.get("/api/share/" + "x" * 43)).status_code == 404
    assert (await admin.delete(f"/api/manage/shares/{made['id']}")).status_code == 200
    assert (await anon.get(f"/api/share/{code}")).status_code == 404
    assert (await admin.post(retrieve, json={})).status_code == 404
    # Without a usable vault, creation still works and leaves the same null field as legacy links.
    key_file.write_text("invalid")
    once = (await admin.post("/api/manage/shares", json=body)).json()
    key_file.write_bytes(key)
    assert not once["recoverable"] and once["code"] not in str(app.state.db.shares())
    assert (await anon.get("/api/share/" + once["code"])).status_code == 200
    legacy = once["id"]
    assert not (await admin.get("/api/manage/shares")).json()[0]["recoverable"]
    assert (await admin.post(f"/api/manage/shares/{legacy}/link", json={})).status_code == 404
    fresh = (await admin.post("/api/manage/shares", json=body)).json()
    retrieve = f"/api/manage/shares/{fresh['id']}/link"
    app.state.db._query("UPDATE shares SET expires = 1", write=True)

    assert (await admin.post(retrieve, json={})).status_code == 404
    assert (await anon.get("/api/share/" + fresh["code"])).status_code == 404

    # percent-only viewer: /api/view for their bots, nothing else
    viewer = httpx.AsyncClient(transport=transport, base_url="http://t")
    async with viewer:
      await _signin(app, viewer, role="viewer", name="pv")
      assert (await viewer.post(retrieve, json={})).status_code == 403
      events = [e for e in app.state.db.audit() if e["action"] == "retrieve share link"]
      assert {200, 401, 403, 404, 409} <= {e["status"] for e in events}
      assert any(e["user"] == "pv" and e["status"] == 403 for e in events)
      assert code not in str(events) and all(e["target"].isdigit() for e in events)
      user_id = app.state.db.user_by_name("pv")["id"]
      app.state.db.update_user(user_id, access=clean_access({"bots": ["Other"], "percent": True}))
      view = (await viewer.get("/api/view")).json()
      assert [bot["name"] for bot in view["bots"]] == ["Other"]
      assert (await viewer.get("/api/bots/Other/state")).status_code == 403
      _no_amounts(view, app.state.bots["Other"].state, list(app.state.bots["Other"].history.values()))


async def test_recovery_limit_and_share_headers(tmp_path, monkeypatch):
  from nfiforge.app import create_app

  web = tmp_path / "web"
  (web / "assets").mkdir(parents=True)
  (web / "index.html").write_text("share page")
  monkeypatch.setenv("NFIFORGE_WEB", str(web))
  cfg = _cfg("http://127.0.0.1:1", tmp_path)
  cfg.bots.clear()
  app = create_app(cfg)
  transport = httpx.ASGITransport(app=app)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=transport, base_url="http://t") as other,
  ):
    page = await admin.get("/s/example")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    assert page.headers["referrer-policy"] == "no-referrer"
    assert page.headers["x-robots-tag"] == "noindex, nofollow"

    await _signin(app, admin)
    await _signin(app, other, name="second")
    path = "/api/manage/shares/42/link"
    for _ in range(10):
      assert (await admin.post(path, json={})).status_code == 404
    blocked = await admin.post(path, json={})
    assert blocked.status_code == 429 and 0 < int(blocked.headers["retry-after"]) <= 60
    assert blocked.headers["cache-control"] == "no-store"
    assert (await other.post(path, json={})).status_code == 404
    assert (await other.post("/api/manage/shares/invalid-text/link", json={})).status_code == 422
    events = app.state.db.audit()
    assert "invalid-text" not in str(events)
    assert any(e["action"] == "retrieve share link" and e["status"] == 429 and e["target"] == "42" for e in events)


def test_access_log_hides_codes():
  # uvicorn's access log call: client, method, path with query, http version, status
  code = "Ab3_x-9" * 6
  hide = share.HideCodes()
  for path, shown in [
    (f"/s/{code}", "/s/<code>"),
    (f"/api/share/{code}", "/api/share/<code>"),
    (f"/s/{code}?ref=1", "/s/<code>?ref=1"),
    (f"//s/{code}/", "//s/<code>/"),
    ("/api/health", "/api/health"),
    ("/assets/index.js", "/assets/index.js"),
  ]:
    record = logging.LogRecord(
      "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", path, "1.1", 200), None
    )
    assert hide.filter(record) and record.getMessage() == f'1.2.3.4:5 - "GET {shown} HTTP/1.1" 200'
    assert code not in record.getMessage()


async def test_share_rate_limit(fake, tmp_path):
  _, url, _ = fake
  from nfiforge.app import create_app

  app = create_app(_cfg(url, tmp_path))
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client,
  ):
    got = await asyncio.gather(*(client.get("/api/share/" + "y" * 43) for _ in range(65)))
    assert sorted({response.status_code for response in got}) == [404, 429]


def _dashboard_config(url, tmp_path):
  cfg = _cfg(url, tmp_path)
  cfg.dashboard.enabled = True
  return cfg


async def test_dashboard_disabled(tmp_path, monkeypatch):
  from nfiforge.app import create_app
  from nfiforge.store import Store

  cfg = _cfg("http://127.0.0.1:1", tmp_path)
  cfg.bots.clear()
  monkeypatch.setattr(Store, "dashboard", lambda db: pytest.fail("dashboard loaded while disabled"))
  monkeypatch.setenv("WEB_CONCURRENCY", "2")
  app = create_app(cfg)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client,
  ):
    assert not (await client.get("/api/health")).json()["dashboard"]
    assert (await client.get("/api/live")).status_code == 404
    await _signin(app, client)
    assert (await client.get("/api/manage/live")).status_code == 404
    assert not (tmp_path / ".nfiforge.lock").exists()


async def test_dashboard(fake, tmp_path):
  from nfiforge.app import create_app

  _, url, _ = fake
  app = create_app(_dashboard_config(url, tmp_path))
  transport = httpx.ASGITransport(app=app)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=transport, base_url="http://t") as anon,
  ):
    await _signin(app, admin)
    bot = app.state.bots["Fake"]
    assert await _wait(lambda: bot.history and bot.state["balance"])
    path = "/api/manage/live"
    body = {
      "title": "Results",
      "public_url": "https://results.example.org/live",
      "sections": dashboard.DEFAULT,
      "bots": [{"bot": "Fake", "name": "Atlas", "description": "<b>test</b>"}],
    }
    assert (await anon.post(path, json=body)).status_code == 401
    assert (await anon.get(path)).status_code == 401
    assert (await admin.post(path, json={**body, "bots": body["bots"] * 2})).status_code == 422

    async def preview(settings):
      response = await admin.post(path + "?preview=true", json=settings)
      assert response.status_code == 200
      return {"X-Dashboard-Preview": response.headers["x-dashboard-preview"]}

    assert (await admin.post(path, json=body)).status_code == 409
    for url in (
      "javascript:alert(1)",
      "http://example.org/live",
      "https://user:pwd@example.org/live",
      "https://example.org/admin",
    ):
      assert (await admin.post(path, json=body | {"public_url": url})).status_code == 422
    headers = await preview(body)
    assert (await anon.get("/api/live")).status_code == 404
    assert (await admin.post(path, json=body, headers=headers)).json()["enabled"]
    assert (await admin.get(path)).json()["public_url"] == body["public_url"]
    result = await anon.get("/api/live")
    assert "results.example.org" not in result.text
    assert result.headers["cache-control"] == "no-store"
    assert "Fake" not in result.text and result.content == (await anon.get("/api/live")).content
    (row,) = result.json()["bots"]
    assert row["name"] == "Atlas" and "open" not in row and "closed" not in row
    _no_amounts(row, bot.state, list(bot.history.values()))
    assert "direction" not in row["ranges"]["0"]
    assert (await admin.post(path, json={**body, "sections": ["raw"]})).status_code == 422
    calendar = {**body, "sections": ["calendar"]}
    assert (await admin.post(path, json=calendar, headers=headers)).status_code == 409
    assert (await admin.post(path, json=calendar, headers=await preview(calendar))).status_code == 200
    hidden = (await anon.get("/api/live")).json()["bots"][0]
    assert "daily" in hidden and "recent" not in hidden and "months" not in hidden
    assert not any(hidden["ranges"].values())
    assert all(set(d) == {"day", "pct", "trades"} for d in hidden["daily"])
    bot._set("config", {**bot.state["config"], "dry_run": False})
    assert (await anon.get("/api/live")).status_code == 404
    assert app.state.db.dashboard()["suspended"]
    assert not (await admin.get(path)).json()["enabled"]
    assert (await admin.post(path, json=body, headers=await preview(body))).status_code == 200
    bot._set("fresh_db", True)
    assert not app.state.db.dashboard()["enabled"]
    assert (await admin.post(path + "?preview=true", json=body)).status_code == 409
    assert (await admin.delete(path)).status_code == 200
    assert (await anon.get("/api/live")).status_code == 404
    events = app.state.db.audit()
    assert {e["action"] for e in events if e["status"] == 200 and e["user"] == "t-admin"} >= {
      "preview dashboard",
      "publish dashboard",
      "update dashboard",
      "unpublish dashboard",
    }
    suspended = [e["target"] for e in events if e["action"] == "suspend dashboard" and e["user"] == "system"]
    assert suspended == ["Fake: database changed", "Fake: connection or trading mode changed"]
    assert any(e["action"] == "publish dashboard" and e["status"] == 409 for e in events)
    assert "Atlas" not in str(events) and "<b>test</b>" not in str(events)
    assert headers["X-Dashboard-Preview"] not in str(events)


def test_calendar_returns():
  now = 1709251200  # March 1, 2024 UTC
  history = [
    {"close_timestamp": (now - days * 86400) * 1000, "close_profit_abs": pnl}
    for days, pnl in [(2, 10), (1, -5), (0, 21)]
  ]
  data = dashboard.performance(history, 100, now * 1000, set(dashboard.DEFAULT))
  assert data["months"] == {"2024-02": 5, "2024-03": 20}
  assert data["years"] == {"2024": 26}
  assert data["daily"][1]["day"] == "2024-02-29"
  assert data["ranges"]["30"]["cards"]["return"] == 26
  assert data["ranges"]["0"]["risk"]["deepest"] == -4.545
  assert data["ranges"]["0"]["risk"]["recovery"] == 172800


def test_dashboard_ranges():
  now = 1709251200000
  history = [
    {
      "close_timestamp": now - days * dashboard.DAY - offset,
      "open_timestamp": now - days * dashboard.DAY - offset - 3600000,
      "close_profit_abs": pnl,
      "is_short": short,
    }
    for days, offset, pnl, short in [(40, 0, 100, False), (3, 500, -30, True), (3, 100, 20, False), (1, 0, 4, False)]
  ]
  data = dashboard.performance(history, 100, now, {"trading", "risk", "direction", "drawdown", "compare"})
  assert "daily" not in data and "months" not in data and "recent" not in data
  week = data["ranges"]["7"]
  assert "cards" not in week and "equity" not in week
  assert week["risk"]["deepest"] == -5
  assert week["compare"]["return"] == -3
  assert week["trading"]["hours"] == 1
  assert week["trading"]["expectancy"] == -1
  assert week["direction"] == {}
  assert data["ranges"]["365"]["direction"]["Long"]["return"] == 124
  assert week["drawdown"] == [0, -5, -3, -3]
  assert data["ranges"]["365"]["compare"]["return"] == 94


def test_daily_permissions_and_delay(monkeypatch):
  now = 1709251200 + 3600
  monkeypatch.setattr(dashboard.time, "time", lambda: now)
  history = [
    {"close_timestamp": (now - i * 60) * 1000, "open_timestamp": (now - i * 60 - 3600) * 1000, "close_profit_abs": 1}
    for i in range(1, 5)
  ]
  data = {"A": (now, True, True, 100, history)}
  settings = {"title": "Demo", "bots": [{"name": "Alias", "bot": "A", "description": ""}], "sections": ["calendar"]}

  def day(**options):
    return dashboard.dashboard_view(data, settings | options)["bots"][0]["daily"][0]

  assert day()["pct"] == 4
  assert set(day()) == {"day", "pct", "trades"}
  assert day(daily_hours=True)["hours"] == 1
  assert "wins" not in day(daily_hours=True)
  assert day(daily_outcomes=True)["wins"] == 4
  assert "hours" not in day(daily_outcomes=True)
  sparse = day(daily_hours=True, daily_outcomes=True, delay_minutes=3)
  assert sparse["trades"] == 2 and "hours" not in sparse and "wins" not in sparse


def test_limiter_bounds(monkeypatch):
  from nfiforge import auth

  clock = [100]
  monkeypatch.setattr(auth.time, "monotonic", lambda: clock[0])
  limit = auth.RateLimit(limit=2, window=10, capacity=2)
  for who in ("a", "a", "b"):
    limit.fail(who)
  assert not limit.blocked("c")
  limit.fail("c")
  assert list(limit.fails) == ["a", "c"] and limit.blocked("a") == 10
  limit.fail("c")
  assert limit.blocked("d")
  limit.fail("d")
  assert list(limit.fails) == ["a", "c"]
  clock[0] += 11
  assert not limit.blocked("d") and not limit.fails

  # Only the first of A's two failures expires. Its newer failure must not keep it locked.
  limit.fail("a")
  clock[0] += 5
  for who in ("a", "b", "b"):
    limit.fail(who)
  clock[0] += 5
  assert not limit.blocked("c") and list(limit.fails) == ["b"]


async def test_publication_guard(tmp_path, monkeypatch):
  import threading

  from nfiforge.app import create_app
  from nfiforge.store import Store

  db = Store(tmp_path)
  legacy = {"enabled": True, "title": "Demo", "bots": [{"bot": "Fake", "name": "Public", "description": ""}]}
  db.save_dashboard(legacy)
  cfg = _dashboard_config("http://127.0.0.1:18080", tmp_path)
  app = create_app(cfg)
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
    assert (await client.get("/api/live")).status_code == 404
  assert not db.dashboard()["enabled"]
  bot = app.state.bots["Fake"]
  info = {"dry_run": True}
  settings = legacy | {"sections": ["calendar"], "bindings": {"Fake": dashboard.identity(bot.bot, info)}}
  db.save_dashboard(settings | {"sections": ["compare"]})
  app = create_app(cfg)
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
    assert (await client.get("/api/live")).status_code == 404
  assert db.dashboard()["suspended"] and not db.dashboard()["enabled"]
  db.save_dashboard(settings)
  replacement = create_app(_dashboard_config("http://127.0.0.1:18081", tmp_path))
  replacement.state.bots["Fake"]._set("config", info)
  assert not db.dashboard()["enabled"]

  db.save_dashboard(settings)
  app = create_app(cfg)
  bot = app.state.bots["Fake"]
  bot._set("config", info)
  bot._set("trades", {})
  started, finish = threading.Event(), threading.Event()
  calls = []
  original = dashboard.dashboard_view

  def pause(*args):
    calls.append(threading.get_ident())
    started.set()
    assert finish.wait(5)
    return original(*args)

  monkeypatch.setattr(dashboard, "dashboard_view", pause)
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
    requests = asyncio.gather(*(client.get("/api/live") for _ in range(3)))
    try:
      assert await asyncio.to_thread(started.wait, 3)
      assert (await client.get("/api/health")).status_code == 200
      bot._set("config", {"dry_run": False})
    finally:
      finish.set()
    assert all(r.status_code == 404 for r in await requests)
    assert len(calls) == 1 and calls[0] != threading.get_ident()
    assert not db.dashboard()["enabled"]
    for _ in range(600 - 3):
      assert (await client.get("/api/live")).status_code == 404
    limited = await client.get("/api/live")
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


async def test_live_expiry_and_recovery(tmp_path, monkeypatch):
  from types import SimpleNamespace

  from nfiforge import app as api
  from nfiforge.store import Store

  cfg = _dashboard_config("http://127.0.0.1:18080", tmp_path)
  info = {"dry_run": True}
  Store(tmp_path).save_dashboard(
    {
      "title": "Example",
      "enabled": True,
      "sections": ["cards", "compare"],
      "delay_minutes": 60,
      "bots": [{"name": b.name, "bot": b.name, "description": ""} for b in cfg.bots],
      "bindings": {b.name: dashboard.identity(b, info) for b in cfg.bots},
    }
  )
  app = api.create_app(cfg)
  now = 1709251200
  clock = SimpleNamespace(time=lambda: now, monotonic=lambda: now)
  monkeypatch.setattr(routes, "time", clock)
  monkeypatch.setattr(dashboard, "time", clock)
  for bot in app.state.bots.values():
    bot._set("config", info)
    bot._set("balance", {"starting_capital": 100})
    bot.state["updated"]["trades"] = now
  original = dashboard.dashboard_view

  def fail(*args):
    raise ValueError("test snapshot failure")

  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
    other = app.state.bots["Other"]
    other.state["updated"].pop("trades")
    partial = (await client.get("/api/live")).json()["bots"]
    assert "ranges" in partial[0] and "ranges" not in partial[1]
    for bad in ({"close_timestamp": "invalid"}, {"close_timestamp": 1000, "close_profit_abs": "nan"}):
      now += 60
      other.state["updated"]["trades"] = now
      other.history[1] = bad
      healthy, failed = (await client.get("/api/live")).json()["bots"]
      assert "ranges" in healthy and failed["unavailable"] and "ranges" not in failed
    other.history.clear()
    now += 60
    for bot in app.state.bots.values():
      bot.state["updated"]["trades"] = now
    first = await client.get("/api/live")
    assert first.status_code == 200 and first.json()["generated"] == now
    assert all("ranges" in b for b in first.json()["bots"])
    now += 60
    monkeypatch.setattr(dashboard, "dashboard_view", fail)
    fallback = await client.get("/api/live")
    assert fallback.content == first.content and fallback.headers["x-live-stale"] == "1"
    assert float(fallback.headers["x-live-time"]) == now
    now += 120
    assert (await client.get("/api/live")).status_code == 503
    monkeypatch.setattr(dashboard, "dashboard_view", original)
    now += 15
    app.state.bots["Other"].state["updated"]["trades"] = now
    recovered = await client.get("/api/live")
    assert "x-live-stale" not in recovered.headers
    old, fresh = recovered.json()["bots"]
    assert "ranges" not in old and "recent" not in old and "ranges" in fresh
    now += 60
    app.state.bots["Fake"].state["updated"]["trades"] = now
    assert all("ranges" in b for b in (await client.get("/api/live")).json()["bots"])


async def test_dashboard_bot_edits(tmp_path, monkeypatch):
  from nfiforge.app import create_app
  from nfiforge.connectors.freqtrade import BotConnector
  from nfiforge.uibots import UiBots

  cfg = _dashboard_config("http://127.0.0.1:18080", tmp_path)
  old = cfg.bots.pop()
  UiBots(tmp_path).save([old])
  app = create_app(cfg)
  info = {"dry_run": True, "exchange": "paper"}
  path = "/api/manage/live"
  edit = "/api/manage/bots/Other"
  body = {"url": old.url, "username": old.username}

  def synced(bot):
    bot._set("config", info)
    bot._set("balance", {"starting_capital": 100})
    bot._set("trades", {})

  async def start(bot):
    # Drive the replacement's first sync explicitly.
    pass

  monkeypatch.setattr(BotConnector, "start", start)
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
    await _signin(app, client)
    original = app.state.bots["Other"]
    synced(original)
    settings = {"title": "Test", "sections": ["cards"], "bots": [{"bot": "Other", "name": "Atlas"}]}
    preview = await client.post(path + "?preview=true", json=settings)
    headers = {"X-Dashboard-Preview": preview.headers["x-dashboard-preview"]}
    assert (await client.post(path, json=settings, headers=headers)).status_code == 200
    first = await client.get("/api/live")
    assert first.status_code == 200
    assert (await client.put(edit, json=body)).status_code == 200
    assert app.state.bots["Other"] is original
    assert (await client.get("/api/live")).content == first.content

    stop = original.stop

    async def during_edit():
      assert (await client.get("/api/live")).status_code == 503
      await stop()

    monkeypatch.setattr(original, "stop", during_edit)
    for change in [{"trading": True}, {"password": "rotated"}, {"name": "Renamed"}]:
      assert (await client.put(edit, json=body | change)).status_code == 200
      assert (await client.get(path)).json()["enabled"]
      assert (await client.get("/api/live")).status_code == 503
      name = change.get("name", "Other")
      synced(app.state.bots[name])
      assert (await client.get("/api/live")).json()["bots"][0]["name"] == "Atlas"
    edit = "/api/manage/bots/Renamed"
    assert (await client.put(edit, json=body | {"username": "another"})).status_code == 200
    assert (await client.get("/api/live")).status_code == 404
    saved = (await client.get(path)).json()
    assert saved["suspended"] and saved["reason"] == "Renamed: connection changed"
    assert saved["bots"][0]["bot"] == "Renamed"
    assert (await client.delete(edit)).status_code == 200
    assert not (await client.get(path)).json()["bots"]


def test_starting_balance_replaces_freqtrades():
  # profits withdrawn: freqtrade's derived start is negative, so there are no percentages until the bot's own is set
  now = 1709251200
  history = [{"trade_id": 1, "open_timestamp": (now - 7200) * 1000, "close_timestamp": (now - 3600) * 1000}]
  history[0]["close_profit_abs"] = 50
  state = {"balance": {"starting_capital": -26}, "status": [], "starting_balance": None}
  off = dict.fromkeys(share.OPTS, False)
  assert share.start_balance(state) == -26
  assert share.bot_view(state, history, "x", off, now=now)["summary"]["all"] is None
  state["starting_balance"] = 200
  view = share.bot_view(state, history, "x", off, now=now)
  assert view["summary"]["all"] == 25.0
  assert 200.0 not in {float(number) for number in _numbers(view)}


async def test_starting_balance_on_the_dashboard(tmp_path):
  from nfiforge.app import create_app

  config = _cfg("http://127.0.0.1:1", tmp_path)
  config.bots.clear()
  config.dashboard.enabled = True
  app = create_app(config)
  transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as admin,
  ):
    await _signin(app, admin)

    def synced():
      bot = app.state.bots["Ui"]
      bot.history = {1: {"trade_id": 1, "open_timestamp": 1000, "close_timestamp": 2000, "close_profit_abs": 50}}
      bot._set("config", {"dry_run": False})
      bot._set("balance", {"starting_capital": -26})
      bot._set("trades", {})

    body = {"name": "Ui", "url": "http://127.0.0.1:1", "username": "u", "password": "p", "starting_balance": ""}
    assert (await admin.post("/api/manage/bots", json=body)).status_code == 200
    synced()
    page = {"title": "T", "sections": ["cards"], "bots": [{"bot": "Ui", "name": "A"}]}
    preview = await admin.post("/api/manage/live?preview=true", json=page)
    assert preview.status_code == 200, preview.text
    assert "ranges" not in preview.json()["bots"][0]
    stamp = {"X-Dashboard-Preview": preview.headers["x-dashboard-preview"]}
    assert (await admin.post("/api/manage/live", json=page, headers=stamp)).status_code == 200
    for bad in (-5, "abc", "inf"):
      assert (await admin.put("/api/manage/bots/Ui", json=body | {"starting_balance": bad})).status_code == 422
    # setting it keeps the page published, and it shows results after the next sync
    assert (await admin.put("/api/manage/bots/Ui", json=body | {"starting_balance": 200})).status_code == 200
    synced()
    live = await admin.get("/api/live")
    assert live.json()["bots"][0]["ranges"]["0"]["cards"]["return"] == 25.0
    assert 200.0 not in {float(number) for number in _numbers(live.json())}
    (row,) = (await admin.get("/api/manage/bots")).json()["bots"]
    assert row["starting_balance"] == 200
    # a save that doesn't mention it keeps it, an empty one clears it
    del body["starting_balance"]
    await admin.put("/api/manage/bots/Ui", json=body | {"username": "v"})
    assert app.state.bots["Ui"].bot.starting_balance == 200
    await admin.put("/api/manage/bots/Ui", json=body | {"starting_balance": ""})
    assert app.state.bots["Ui"].bot.starting_balance is None

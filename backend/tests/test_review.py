import httpx
import pytest
from nfiforge.config import BotConfig
from nfiforge.health import checks
from nfiforge.store import Store
from test_phase0 import _cfg, _signin


def test_read_marker_stays_in_range(tmp_path):
  # a huge id once broke the notifications list for everyone
  db = Store(tmp_path)
  note = db.add_note("b", "alert", "bad", "k", "t")
  db.set_read(10**30)
  assert db.read_marker() == note["id"] and db.unread() == 0
  db.add_note("b", "alert", "bad", "k", "t2")
  assert db.unread() == 1
  db.set_read(-5)
  assert db.read_marker() == 0


@pytest.mark.parametrize("name", ["a/b", "", "  ", "x" * 41, "a%2Fb", "a?b", "tab\there"])
def test_bad_bot_names(name):
  with pytest.raises(ValueError):
    BotConfig(name=name, url="http://x", username="u", password="p")


def test_good_bot_names():
  assert BotConfig(name=" Bybit Live ", url="http://x", username="u", password="p").name == "Bybit Live"


@pytest.mark.parametrize("container", ["bad name", "-x", "a/b", "x" * 129])
def test_bad_container_names(container):
  with pytest.raises(ValueError):
    BotConfig(name="b", url="http://x", username="u", password="p", container=container)


def test_good_container_names():
  bot = BotConfig(name="b", url="http://x", username="u", password="p", container=" freqtrade_container86 ")
  assert bot.container == "freqtrade_container86"
  assert BotConfig(name="b", url="http://x", username="u", password="p", container=" ").container is None


def test_unlimited_slots_health():
  state = {"connected": True, "config": {"stake_amount": 100, "stake_currency": "USDT", "max_open_trades": -1}}
  assert any(check["title"] == "Stake 100 USDT × unlimited slots" for check in checks(state, False, False, None))


async def test_review_routes(fake, tmp_path):
  fake_bot, url, _ = fake
  from nfiforge.app import create_app

  config = _cfg(url)
  config.data_dir = str(tmp_path)
  config.write_actions = True
  config.bots[0].trading = True
  app = create_app(config)
  local = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
  async with app.router.lifespan_context(app), httpx.AsyncClient(transport=local, base_url="http://t") as client:
    await _signin(app, client)
    # read marker: junk is refused
    assert (await client.post("/api/notifications/read", json={"id": "x"})).status_code == 422
    assert (await client.post("/api/notifications/read", json={"id": 10**30})).status_code == 200
    assert (await client.get("/api/notifications")).status_code == 200
    # no infinity sent to a bot
    response = await client.post(
      "/api/trade/Fake/enter", json={"pair": "BTC/USDT:USDT", "side": "long", "price": "inf"}
    )
    assert response.status_code == 422
    # a bot whose dry_run can't be read counts as live
    del fake_bot.state.data["/show_config"]["dry_run"]
    response = await client.post("/api/trade/Fake/lock", json={"pair": "*", "minutes": 5})
    assert response.status_code == 428
    # an unreachable bot on a trade lookup: says so, not a bare 500
    bot = app.state.bots["Fake"]

    async def down(*args, **kwargs):
      raise httpx.ConnectError("refused")

    real, bot.client.get = bot.client.get, down
    response = await client.post("/api/trade/Fake/exit", json={"tradeid": 1})
    bot.client.get = real
    assert response.status_code == 502 and "can't reach Fake" in response.json()["detail"]
    # bad bot details: the real reason, not pydantic's help link
    body = {"name": "a/b", "url": url, "username": "u", "password": "p"}
    response = await client.post("/api/manage/bots", json=body)
    assert response.status_code == 422 and "1-40 characters" in response.json()["detail"]
    response = await client.post("/api/manage/bots", json={**body, "name": "ok", "url": "ftp://x"})
    assert response.status_code == 422 and "http://" in response.json()["detail"]
    # through a proxy on this machine (tailscale serve) isn't "this machine"
    response = await client.post("/api/manage/bots/test", json=body, headers={"X-Forwarded-For": "100.64.0.9"})
    assert response.status_code == 403 and "this machine" in response.json()["detail"]


def _connector(url):
  from nfiforge.config import PollIntervals
  from nfiforge.connectors.freqtrade import BotConnector

  return BotConnector(_cfg(url).bots[0], PollIntervals(), lambda message: None)


async def test_one_failed_request_isnt_down(fake):
  import time

  _, url, _ = fake
  connector = _connector(url)
  try:
    connector._fail("first contact failed")
    assert not connector.state["connected"]
    await connector._bootstrap()
    connector._fail("Fake: /locks -> HTTP 500")  # the bot answered just now: still connected, error noted
    assert connector.state["connected"] and "locks" in connector.state["error"]
    connector._last_ok = time.time() - 20  # nothing has answered for 20 s: down
    connector._fail("Fake: cannot reach")
    assert not connector.state["connected"]
  finally:
    await connector.client.close()


async def test_history_drops_deleted_and_keeps_today(fake):
  import time

  fake_bot, url, _ = fake
  connector = _connector(url)
  try:
    trades = fake_bot.state.data["/trades"]["trades"]
    base = trades[0]
    now = time.time() * 1000
    # 250 closes in the last hours: all of them reach the page, not just the newest 200
    trades[:] = [{**base, "trade_id": i, "close_timestamp": now - i * 60000} for i in range(1, 251)]
    await connector.sync_history(full=True)
    assert len(connector.history) == 250 and len(connector.state["trades"]["trades"]) == 250
    # a trade deleted on the bot goes at the next full read
    trades[:] = trades[1:]
    await connector.sync_history(full=False)
    assert 1 in connector.history
    await connector.sync_history(full=True)
    assert 1 not in connector.history and len(connector.history) == 249
  finally:
    await connector.client.close()


def test_snapshot_carries_kept_events(fake, tmp_path):
  from fastapi.testclient import TestClient
  from nfiforge.app import create_app
  from nfiforge.auth import hash_password
  from test_phase0 import TEST_PW

  _, url, _ = fake
  config = _cfg(url)
  config.data_dir = str(tmp_path)
  app = create_app(config)
  with TestClient(app) as client:
    app.state.db.add_user("w", hash_password(TEST_PW), "viewer")
    assert client.post("/api/auth/login", json={"username": "w", "password": TEST_PW}).status_code == 200
    app.state.bots["Fake"].events.append({"ts": 1.0, "type": "exit_fill", "data": {"pair": "BTC/USDT:USDT"}})
    with client.websocket_connect("/ws") as websocket:
      snapshot = websocket.receive_json()
    assert snapshot["type"] == "snapshot" and snapshot["events"]["Fake"][-1]["type"] == "exit_fill"


async def test_custom_data_404_without_trades_keeps_asking(monkeypatch):
  # freqtrade <= 2026.9 answers 404 when no open trade has custom data; only a missing endpoint ends the poll
  import httpx
  from nfiforge.connectors import freqtrade

  connector = _connector("http://127.0.0.1:1")
  connector.state["is_nfi"] = True
  path = "/trades/open/custom-data"
  data = [{"trade_id": 1, "custom_data": []}]
  answers = iter(["No open trades found.", data, "No custom-data found for any open trades.", "Not Found"])

  async def get(_path):
    answer = next(answers)
    if answer is data:
      return data
    request = httpx.Request("GET", "http://t" + path)
    response = httpx.Response(404, request=request, json={"detail": answer})
    raise httpx.HTTPStatusError("404", request=request, response=response)

  async def sleep(_seconds):
    pass

  monkeypatch.setattr(connector.client, "get", get)
  monkeypatch.setattr(freqtrade.asyncio, "sleep", sleep)
  await connector._poll_loop("custom_data", path, 30)
  assert next(answers, None) is None  # all four were asked for, then it stopped
  assert connector.state["custom_data"] == data and connector.state["error"] is None


def test_closed_trade_wakes_history(fake):
  # an open trade leaving /status reads the closes now, not at the next minute
  _, url, _ = fake
  connector = _connector(url)
  connector._set("status", [{"trade_id": 1}, {"trade_id": 2}])
  connector._set("status", [{"trade_id": 1}, {"trade_id": 2}, {"trade_id": 3}])
  assert not connector._history_wake.is_set()
  connector._set("status", [{"trade_id": 1}, {"trade_id": 3}])
  assert connector._history_wake.is_set()


async def test_logs_poll_reads_100_lines_and_misses_none(monkeypatch):
  # the bot logs 0, 30 then 250 lines between polls: the small read covers 30, the 250 burst falls back to 1000
  import asyncio
  from types import SimpleNamespace

  from nfiforge.connectors import freqtrade

  connector = _connector("http://127.0.0.1:1")
  buffer, limits, bursts = [], [], iter([0, 30, 250, 5])

  def add(count):
    for _ in range(count):
      n = len(buffer)
      buffer.append(["", 1_791_162_000_000 + n, "x", "INFO", f"line {n}"])

  async def get(path, **params):
    limits.append(params["limit"])
    return {"logs": buffer[-params["limit"] :]}

  async def sleep(_seconds):
    try:
      add(next(bursts))
    except StopIteration:
      connector._stopping = True
    await asyncio.sleep(0)

  add(1200)
  monkeypatch.setattr(connector.client, "get", get)
  monkeypatch.setattr(freqtrade, "asyncio", SimpleNamespace(sleep=sleep))
  await connector._logs_loop()
  assert limits == [1000, 100, 100, 100, 1000, 100]
  assert [entry[4] for entry in connector.logs_kept] == [f"line {n}" for n in range(200, 1485)]


def test_unchanged_state_is_not_resent_and_gauges_ride_along():
  from nfiforge.config import PollIntervals
  from nfiforge.connectors.freqtrade import BotConnector

  sent = []
  connector = BotConnector(_cfg("http://127.0.0.1:1").bots[0], PollIntervals(), sent.append)
  connector._set("balance", {"total": 1})
  connector._set("balance", {"total": 1})
  connector._set("health", {"last_process_ts": 100})
  connector._set("health", {"last_process_ts": 106})
  connector.client.last_latency_ms = 12.2
  connector._set("status", [])  # no open trades before or after: only the round trip goes out
  connector._set("status", [])
  connector._set("status", [{"trade_id": 1}])
  assert [list(message["data"]) for message in sent] == [
    ["balance"],
    ["health", "loop_s"],
    ["health", "loop_s"],
    ["latency_ms"],
    ["status"],
  ]
  assert sent[2]["data"]["loop_s"] == 6 and sent[3]["data"]["latency_ms"] == 12


async def test_read_marker_is_per_user(fake, tmp_path):
  # a viewer marking notes read used to move the one shared marker, hiding them from the admin too
  _, url, _ = fake
  from nfiforge.app import create_app

  config = _cfg(url)
  config.data_dir = str(tmp_path)
  app = create_app(config)
  admin_transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
  viewer_transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 2))
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=admin_transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=viewer_transport, base_url="http://t") as viewer,
  ):
    await _signin(app, admin)
    await _signin(app, viewer, role="viewer")
    note = app.state.db.add_note("Fake", "alert", "bad", "k", "Fake: down")
    assert (await viewer.post("/api/notifications/read", json={"id": note["id"]})).json()["unread"] == 0
    listing = (await admin.get("/api/notifications")).json()
    assert listing["unread"] >= 1 and listing["read"] < note["id"]


def test_server_and_btcgate_notes_follow_their_pages(tmp_path):
  # both are stored under a bot name, so they used to be checked against the viewer's bot list
  import json

  from nfiforge.access import Access

  db = Store(tmp_path)
  for bot in ("Live", "Server", "BTCGate"):
    db.add_note(bot, "alert", "bad", "k", f"{bot} note")
  bots_only = Access({"role": "viewer", "access": json.dumps({"bots": ["Live"], "pages": ["notifications"]})})
  pages_too = Access(
    {"role": "viewer", "access": json.dumps({"bots": [], "pages": ["notifications", "server", "btcgate"]})}
  )
  for access, expected in ((bots_only, {"Live"}), (pages_too, {"Server", "BTCGate"})):
    seen = {"bots": access.bots, "host": access.page("server"), "btcgate": access.page("btcgate")}
    assert {note["bot"] for note in db.notes(**seen)} == expected
    assert {note["bot"] for note in db.notes() if access.note(note)} == expected
    assert db.unread(**seen) == len(expected)


async def test_pulse_uses_5m_candles_for_other_timeframes(fake):
  # the pulse counts 5m bars: a 1h bot's own frame made its "15m" change cover 3 h
  _, url, _ = fake
  connector = _connector(url)
  asked: list[str] = []

  class Market:
    async def latest(self, exchange, futures, pair, timeframe, limit):
      asked.append(timeframe)
      return {"candles": []}

  connector.market = Market()
  connector.state["whitelist"] = {"whitelist": ["BTC/USDT:USDT"]}
  connector.state["config"] = {
    "exchange": "bybit",
    "trading_mode": "futures",
    "stake_currency": "USDT",
    "timeframe": "1h",
  }
  assert await connector._btc_rows() == ("BTC/USDT:USDT", []) and asked == ["5m"]


async def test_password_checks_run_off_the_event_loop(fake, tmp_path, monkeypatch):
  # scrypt takes ~50 ms: on the event loop it stalled every request and live message meanwhile
  import threading

  _, url, _ = fake
  from nfiforge import app as app_module

  where: list[bool] = []
  real = app_module.check_login

  def check_login(user, password):
    where.append(threading.current_thread() is threading.main_thread())
    return real(user, password)

  monkeypatch.setattr(app_module, "check_login", check_login)
  config = _cfg(url)
  config.data_dir = str(tmp_path)
  app = app_module.create_app(config)
  transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
  async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport, base_url="http://t") as client:
    await _signin(app, client)
  assert where == [False]


def test_session_last_seen_moves(tmp_path, monkeypatch):
  # last_seen was written at sign-in only, so it couldn't show a stale session
  import time as time_module

  db = Store(tmp_path)
  user_id = db.add_user("u", "x", "admin")
  db.add_session("h", user_id, 30)
  seen = lambda: db._query("SELECT last_seen FROM sessions WHERE id = 'h'")[0][0]  # noqa: E731
  first = seen()
  later = time_module.time() + 3600
  monkeypatch.setattr(time_module, "time", lambda: later)
  assert db.session_user("h")["id"] == user_id
  assert seen() == later > first
  monkeypatch.setattr(time_module, "time", lambda: later + 60)  # within 5 min: no write
  db.session_user("h")
  assert seen() == later


@pytest.mark.parametrize(
  ("line", "masked"),
  [
    ("url?token=abc&x=1", "url?token=•••&x=1"),
    ('{"password": "hunter2", "user": "bob"}', '{"password": "•••", "user": "bob"}'),
    ("{'api_key': 'k1'}", "{'api_key': '•••'}"),
    ("Authorization: Bearer eyJabc.def", "Authorization: Bearer •••"),
    ("https://api.telegram.org/bot123:AAH/sendMessage", "https://api.telegram.org/bot•••/sendMessage"),
    ("Bought 0.5 BTC/USDT at 42000, key metrics fine", "Bought 0.5 BTC/USDT at 42000, key metrics fine"),
  ],
)
def test_log_mask(line, masked):
  # only name=value secrets were hidden; json, bearer and telegram-url ones reached the Logs page
  from nfiforge.connectors.freqtrade import mask_secrets

  assert mask_secrets(line) == masked


async def test_update_button(fake, tmp_path, monkeypatch):
  # admins start `nfiforge update` from the page: only with a newer release, where the install can, one at a time
  _, url, _ = fake
  from nfiforge import app as app_module
  from nfiforge import updates

  config = _cfg(url)
  config.data_dir = str(tmp_path)
  app = app_module.create_app(config)
  release = {"newer": False}
  monkeypatch.setattr(app_module, "check_update", lambda enabled: _done(release))
  blocked, started = ["docker install: run ./install.sh --update"], []
  monkeypatch.setattr(updates, "blocker", lambda: blocked[0])
  busy = "an update is already running"
  monkeypatch.setattr(updates, "start", lambda: started.append(1) or (None if len(started) == 1 else busy))
  monkeypatch.setattr(updates, "job", lambda since: {"running": False, "log": [f"since {since:.0f}"]})
  transport = httpx.ASGITransport(app=app)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=transport, base_url="http://t") as viewer,
  ):
    await _signin(app, admin)
    await _signin(app, viewer, role="viewer", name="v")
    assert (await viewer.post("/api/update", json={})).status_code == 403
    assert (await viewer.get("/api/update/job?since=1")).status_code == 403
    response = await admin.post("/api/update", json={})
    assert response.status_code == 409 and response.json()["detail"] == "already on the newest version"
    release["newer"] = True
    response = await admin.post("/api/update", json={})
    assert response.status_code == 409 and "docker" in response.json()["detail"] and not started
    blocked[0] = None
    response = await admin.post("/api/update", json={})
    assert response.status_code == 200 and response.json()["started"] > 0
    response = await admin.post("/api/update", json={})
    assert response.status_code == 409 and response.json()["detail"] == "an update is already running"
    assert (await admin.get("/api/update/job?since=5")).json() == {"running": False, "log": ["since 5"]}


async def _done(value):
  return value


def test_update_blocker_and_start(monkeypatch):
  from nfiforge import updates

  monkeypatch.setattr(updates.Path, "exists", lambda self: False)
  monkeypatch.delenv("INVOCATION_ID", raising=False)
  assert "nfiforge update" in updates.blocker()  # not the systemd service
  monkeypatch.setenv("INVOCATION_ID", "x")
  monkeypatch.setattr(updates.shutil, "which", lambda name: f"/usr/bin/{name}")
  assert updates.blocker() is None
  calls = []

  def run(args, **kwargs):
    calls.append(args)
    error = "Failed to start transient service unit: Unit nfiforge-update.service was already loaded"
    return updates.subprocess.CompletedProcess(args, 1, "", error)

  monkeypatch.setattr(updates.subprocess, "run", run)
  assert updates.start() == "an update is already running"
  assert calls[0][:4] == ["systemd-run", "--user", "--collect", "--quiet"] and calls[0][-2:] == ["nfiforge", "update"]


async def test_no_api_docs_and_frame_headers(fake):
  # the api map isn't public, and no answer may be framed by another site
  _, url, _ = fake
  from nfiforge.app import create_app

  app = create_app(_cfg(url))
  transport = httpx.ASGITransport(app=app)
  async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport, base_url="http://t") as client:
    for path in ("/openapi.json", "/docs", "/redoc"):
      response = await client.get(path)
      assert "openapi" not in response.text and "swagger" not in response.text.lower(), path
    for response in (await client.get("/api/health"), await client.get("/api/bots")):  # public and refused alike
      assert response.headers["x-frame-options"] == "DENY"
      assert response.headers["content-security-policy"] == "frame-ancestors 'none'"
      assert response.headers["x-content-type-options"] == "nosniff"
    assert (await client.get("/api/bots")).status_code == 401


async def test_grind_reasons_are_kept_from_the_log(tmp_path, monkeypatch):
  from nfiforge.config import PollIntervals
  from nfiforge.connectors import freqtrade
  from nfiforge.store import Store

  def line(level, pair, end):
    head = f"Grinding entry ({level}_entry) [2026-12-19 17:26:23.330697+00:00] [{pair}]"
    return f"{head} | Rate: 0.00986 | Profit: -6.13%{end}"

  messages = [
    line("grind_1", "WOO/USDT:USDT", " | Tag: g0"),
    line("grind_4", "WOO/USDT:USDT", " | Tag: g4_fb1"),
    line("grind_2", "WOO/USDT:USDT", " | Tag: "),  # nfi bought without naming a condition
    line("grind_3", "WOO/USDT:USDT", ""),  # nfi's v2 grinds
    line("grind_1", "ETH/USDT:USDT", " | Tag: g10"),
    "Grinding exit (grind_1_exit) [2026-12-19 17:30:00+00:00] [WOO/USDT:USDT] | Rate: 1",
  ]
  db = Store(tmp_path)
  for _ in range(2):  # a restart reads the bot's buffer again: no doubles
    connector = freqtrade.BotConnector(_cfg("http://127.0.0.1:1").bots[0], PollIntervals(), lambda _: None, store=db)

    async def get(path, **params):
      return {"logs": [["", 1_791_162_000_000 + n, "x", "INFO", msg] for n, msg in enumerate(messages)]}

    async def sleep(_seconds, connector=connector):
      connector._stopping = True

    monkeypatch.setattr(connector.client, "get", get)
    monkeypatch.setattr(freqtrade.asyncio, "sleep", sleep)
    await connector._logs_loop()
  bot = connector.bot.name
  rows = db.grind_reasons(bot, "WOO/USDT:USDT", 0)
  assert [(round(ts, 2), level, reason) for ts, level, reason in rows] == [
    (1797701183.33, "grind_1", "g0"),
    (1797701183.33, "grind_4", "g4_fb1"),
  ]
  assert db.grind_reasons(bot, "WOO/USDT:USDT", 1797701184) == []
  assert db.bot_data(bot)["grinds"] == 3 and db.reset_bot(bot, ["grinds"]) == {"grinds": 3}

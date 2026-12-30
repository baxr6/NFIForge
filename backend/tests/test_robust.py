# things that go wrong around NFIForge (a slow or stopped bot, a full disk, a dropped connection, a new coin) and what
# it does then; each of these broke something before
import asyncio
import json
import logging
import sqlite3
import time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from nfiforge.alerts import Notifier, conditions
from nfiforge.connectors import freqtrade
from nfiforge.push import Push, _raw, b64
from nfiforge.settings import AlertSettings, SettingsStore
from nfiforge.store import Store
from test_phase0 import TEST_PW, _cfg, _signin, _wait
from test_review import _connector

APE = {"pair": "APE/USDT:USDT", "side": "long", "entry_tag": "grind_1_entry", "stakeamount": 20}


@asynccontextmanager
async def _app(url, tmp_path, trading=False, **options):
  # the whole app against the fake bot, signed in as an admin
  from nfiforge.app import create_app

  config = _cfg(url)
  config.data_dir = str(tmp_path)
  config.write_actions = config.bots[0].trading = trading
  app = create_app(config)
  transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234), **options)
  async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport, base_url="http://t") as client:
    await _signin(app, client)
    yield app, client


class FastAsyncio:
  # asyncio with sleep() replaced, for loops that wait a minute between rounds
  def __init__(self, sleep):
    self.sleep = sleep

  def __getattr__(self, name):
    return getattr(asyncio, name)


# =============================================================================
# TRADE ACTIONS
# =============================================================================
async def test_an_unanswered_trade_action_may_have_gone_through(fake, tmp_path, monkeypatch):
  # the bot answers after its current loop and the exchange: a timeout isn't "failed, send it again"
  fake_bot, url, _ = fake
  async with _app(url, tmp_path, trading=True) as (app, client):
    assert await _wait(lambda: app.state.bots["Fake"].state["status"])
    fake_bot.state.slow = 0.5
    monkeypatch.setattr(freqtrade, "ACT_TIMEOUT", httpx.Timeout(0.1))
    response = await client.post("/api/trade/Fake/enter", json={**APE, "tradeid": 1})
    detail = response.json()["detail"]
    assert response.status_code == 504 and "may have gone through" in detail, detail
    assert len(fake_bot.state.calls) == 1  # and it wasn't sent twice
    # the same when the connection drops while waiting; never reached at all is a plain failure
    for error, status in ((httpx.ReadError(""), 504), (httpx.ConnectError("refused"), 502)):

      async def act(*args, error=error):
        raise error

      monkeypatch.setattr(app.state.bots["Fake"].client, "act", act)
      response = await client.post("/api/trade/Fake/enter", json={**APE, "tradeid": 1})
      assert response.status_code == status
      assert ("may have gone through" in response.json()["detail"]) == (status == 504)


async def test_an_add_never_opens_a_new_trade(fake, tmp_path):
  # freqtrade opens a new position when the pair has no open trade: an add to a trade that closed meanwhile did that
  fake_bot, url, _ = fake
  async with _app(url, tmp_path, trading=True) as (app, client):
    assert await _wait(lambda: app.state.bots["Fake"].state["status"])
    assert (await client.post("/api/trade/Fake/enter", json={**APE, "tradeid": 1})).status_code == 200
    assert "tradeid" not in fake_bot.state.calls[-1][1]  # ours, not freqtrade's
    sent = len(fake_bot.state.calls)
    for body, why in (
      ({**APE, "pair": "BTC/USDT:USDT", "tradeid": 9}, "already closed"),
      ({**APE, "pair": "BTC/USDT:USDT", "tradeid": 1}, "trade 1 is"),
      ({**APE, "side": "short", "tradeid": 1}, "trade 1 is"),
      # a new trade on a pair the bot has opened meanwhile would be an add, on that trade's side
      (APE, "already holds"),
      ({**APE, "side": "short"}, "already holds"),
    ):
      response = await client.post("/api/trade/Fake/enter", json=body)
      assert response.status_code == 409 and why in response.json()["detail"], response.text
    assert len(fake_bot.state.calls) == sent


async def test_a_full_disk_doesnt_make_a_sent_order_read_as_failed(fake, tmp_path, monkeypatch):
  # the order was out, then saving its notification or audit line failed: "HTTP 500", and a second try sent it twice
  fake_bot, url, _ = fake
  async with _app(url, tmp_path, trading=True) as (app, client):
    assert await _wait(lambda: app.state.bots["Fake"].state["status"])

    def full(*args, **kwargs):
      raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(app.state.db, "add_note", full)
    monkeypatch.setattr(app.state.db, "add_audit", full)
    response = await client.post("/api/trade/Fake/enter", json={**APE, "tradeid": 1})
    assert response.status_code == 200 and len(fake_bot.state.calls) == 1


# =============================================================================
# TASKS: one error skips a round, it doesn't end them
# =============================================================================
async def test_equity_task_survives_a_database_error(monkeypatch):
  connector, saved = _connector("http://127.0.0.1:1"), []

  class Db:
    def add_equity(self, bot, wallet, open_pnl):
      saved.append(wallet)
      if len(saved) == 1:
        raise sqlite3.OperationalError("database is locked")

  rounds = iter([{"total": 5}, {"total": 5}, {}, {"total": 6}])  # {}: no wallet in the answer, not a wallet of 0

  async def sleep(_seconds):
    try:
      connector.state["balance"] = {"stake": "USDT", **next(rounds)}
    except StopIteration:
      connector._stopping = True
      connector.state["balance"] = None

  connector.store = Db()
  monkeypatch.setattr(freqtrade, "asyncio", FastAsyncio(sleep))
  await asyncio.wait_for(connector._equity_loop(), 5)
  assert saved == [5, 5, 6]


async def test_radar_task_survives_a_database_error(monkeypatch):
  connector, pruned = _connector("http://127.0.0.1:1"), []

  def prune(whitelist, now):
    pruned.append(whitelist)
    if len(pruned) == 2:
      connector._stopping = True
    raise sqlite3.OperationalError("database is locked")

  async def post(path, body):
    return {}

  async def sleep(_seconds):
    pass

  connector.radar = SimpleNamespace(resume=0, add=lambda *args: None, prune=prune)
  connector.state["whitelist"] = {"whitelist": ["BTC/USDT:USDT"]}
  monkeypatch.setattr(connector.client, "post", post)
  monkeypatch.setattr(freqtrade, "asyncio", FastAsyncio(sleep))
  await asyncio.wait_for(connector._radar_loop(), 5)
  assert len(pruned) == 2


async def test_server_history_survives_a_database_error(fake, tmp_path, monkeypatch):
  _, url, _ = fake
  from nfiforge import app as app_module

  tries = []

  def add_server(self, host, loops):
    tries.append(1)
    raise sqlite3.OperationalError("database is locked")

  monkeypatch.setattr(Store, "add_server", add_server)
  monkeypatch.setattr(app_module, "asyncio", FastAsyncio(lambda _seconds: asyncio.sleep(0.01)))
  async with _app(url, tmp_path):
    assert await _wait(lambda: len(tries) > 2)


async def test_orderflow_status_survives_a_write_error(tmp_path, monkeypatch):
  from nfiforge.orderflow import worker as worker_module

  worker, writes = worker_module.Worker(tmp_path), []

  def replace(source, target):
    writes.append(target)
    raise OSError("No space left on device")

  monkeypatch.setattr(worker_module.os, "replace", replace)
  monkeypatch.setattr(worker_module, "asyncio", FastAsyncio(lambda _seconds: asyncio.sleep(0.01)))
  task = asyncio.create_task(worker._status())
  try:
    assert await _wait(lambda: len(writes) > 2, 2)
  finally:
    task.cancel()
    await worker.http.aclose()


# =============================================================================
# BOT DETAILS AND THE LIVE CONNECTIONS
# =============================================================================
async def test_an_updated_bot_shows_its_new_version(fake):
  # a bot back from a restart on a newer freqtrade or another strategy kept the old details until nfiforge restarted
  fake_bot, url, _ = fake
  connector = _connector(url)
  try:
    await connector._bootstrap()
    assert connector.state["version"] == "2026.9" and connector.state["is_nfi"]
    fake_bot.state.data["/show_config"].update(version="2026.10", strategy="Other")
    await connector.refresh_config()
    assert connector.state["version"] == "2026.10" and not connector.state["is_nfi"]
  finally:
    await connector.client.close()


async def test_chart_routes_say_the_bot_is_down(fake, tmp_path, monkeypatch):
  _, url, _ = fake
  async with _app(url, tmp_path, trading=True) as (app, client):
    bot = app.state.bots["Fake"]
    for error in (httpx.ConnectError("refused"), freqtrade.AuthError("Fake: freqtrade rejected username/password")):

      async def down(*args, error=error, **kwargs):
        raise error

      monkeypatch.setattr(bot.client, "request", down)
      for path in ("frame?pair=BTC/USDT:USDT", "frame/columns?pair=BTC/USDT:USDT", "plot_config"):
        response = await client.get(f"/api/bots/Fake/{path}")
        assert response.status_code == 502 and "Fake" in response.json()["detail"], response.text
      response = await client.post("/api/trade/Fake/exit", json={"tradeid": 1})
      assert response.status_code == 502 and "Fake" in response.json()["detail"]


async def test_a_politely_closed_stream_waits_before_reconnecting(monkeypatch):
  # a normal close (1000 / 1001) reconnected at once, as fast as it could, and the page still said "connected"
  connector, connects, waits = _connector("http://127.0.0.1:1"), [], []
  connector.client.access_token = "t"

  class Socket:
    async def __aenter__(self):
      connects.append(1)
      if len(connects) == 5:
        connector._stopping = True
      return self

    async def __aexit__(self, *args):
      return False

    async def send(self, _text):
      pass

    def __aiter__(self):
      return self

    async def __anext__(self):
      raise StopAsyncIteration

  async def sleep(seconds):
    waits.append(seconds)
    connector._stopping = True

  monkeypatch.setattr(freqtrade.websockets, "connect", lambda *args, **kwargs: Socket())
  monkeypatch.setattr(freqtrade, "asyncio", FastAsyncio(sleep))
  await connector._ws_loop()
  assert len(connects) == 1 and waits == [2.0] and connector.state["ws_connected"] is False


def test_a_slow_browser_gets_a_fresh_snapshot(fake, tmp_path):
  # a phone asleep for a while lost the oldest messages: a change that isn't sent again never arrived
  from fastapi.testclient import TestClient
  from nfiforge.app import create_app
  from nfiforge.auth import hash_password
  from nfiforge.hub import Hub

  hub = Hub(3)
  queue = hub.subscribe()
  for n in range(5):
    hub.publish({"type": "host", "data": n})
  left = [queue.get_nowait() for _ in range(queue.qsize())]
  assert left[0]["type"] == "resync" and left[-1] == {"type": "host", "data": 4}

  _, url, _ = fake
  config = _cfg(url)
  config.data_dir = str(tmp_path)
  app = create_app(config)
  with TestClient(app) as client:
    app.state.db.add_user("w", hash_password(TEST_PW), "viewer")
    assert client.post("/api/auth/login", json={"username": "w", "password": TEST_PW}).status_code == 200
    with client.websocket_connect("/ws") as websocket:
      assert websocket.receive_json()["type"] == "snapshot"
      client.portal.call(app.state.hub.publish, {"type": "resync"})
      kinds = []
      while "snapshot" not in kinds and len(kinds) < 50:
        kinds.append(websocket.receive_json()["type"])
      assert "snapshot" in kinds and "resync" not in kinds


def test_changed_access_reaches_an_open_page(fake, tmp_path, monkeypatch):
  # a bot given to a viewer stood there half empty until a reload, and one taken away stayed with its last numbers
  from fastapi.testclient import TestClient
  from nfiforge import app as module
  from nfiforge.access import clean as clean_access
  from nfiforge.auth import hash_password

  _, url, _ = fake
  config = _cfg(url)
  config.data_dir = str(tmp_path)
  app = module.create_app(config)
  fast = SimpleNamespace(**{**vars(time), "monotonic": lambda: time.monotonic() * 200})  # 30 s = 0.15 s
  with TestClient(app) as client:
    db = app.state.db
    db.add_user("w", hash_password(TEST_PW), "viewer")
    viewer = db.user_by_name("w")["id"]
    db.update_user(viewer, access=clean_access({"bots": []}))
    assert client.post("/api/auth/login", json={"username": "w", "password": TEST_PW}).status_code == 200
    monkeypatch.setattr(module, "time", fast)
    with client.websocket_connect("/ws") as websocket:
      assert websocket.receive_json()["data"] == {}

      def after(bots):
        db.update_user(viewer, access=clean_access({"bots": bots}))
        until = time.time() + 10
        while (message := websocket.receive_json())["type"] != "snapshot" and time.time() < until:
          pass
        return message["data"]

      assert "config" in after(["Fake"])["Fake"]
      assert after([]) == {}


async def test_one_warning_per_outage(monkeypatch, caplog):
  # every poll of a bot that is down fails with its own text: ten warnings a second in the log
  connector = _connector("http://127.0.0.1:1")
  connector.state["connected"], connector._last_ok = True, time.time() - 60
  with caplog.at_level(logging.WARNING):
    for path in ("/status", "/health", "/balance") * 3:
      connector._fail(f"Fake: {path} failed (ConnectError: refused)", path)
  assert len([record for record in caplog.records if record.levelno == logging.WARNING]) == 1
  assert not connector.state["connected"] and connector.state["error"]


# =============================================================================
# COINS LISTED AFTER THE START
# =============================================================================
async def test_a_coin_listed_later_is_found():
  # ccxt loads the market list once: a new coin had no chart, price or best / worst move until a restart
  import ccxt.async_support as ccxt
  from nfiforge.connectors.market import CandleSource

  class Exchange:
    reloads, listed = 0, False

    async def load_markets(self, reload=False):
      self.reloads += 1
      self.listed = True

    async def fetch_ohlcv(self, pair, timeframe, **kwargs):
      if not self.listed or pair != "NEW/USDT:USDT":
        raise ccxt.BadSymbol(f"no market symbol {pair}")
      return [[1, 1, 1, 1, 1, 1]]

  source = CandleSource()
  exchange = source._ex[("bybit", "swap")] = Exchange()
  assert (await source.latest("bybit", True, "NEW/USDT:USDT", "5m", 10))["candles"]
  for _ in range(3):  # a pair that isn't there: not a reload for every request
    with pytest.raises(ccxt.BadSymbol):
      await source.latest("bybit", True, "GONE/USDT:USDT", "5m", 10)
  assert exchange.reloads == 1


async def test_one_odd_trade_doesnt_stop_the_older_ones(tmp_path):
  import ccxt.async_support as ccxt
  from nfiforge.excursions import Excursions

  asked = []

  class Market:
    async def trade_candles(self, exchange, futures, pair, start, end):
      asked.append(pair)
      if pair == "ODD/USDT:USDT":
        raise ccxt.BadRequest("strange answer")
      return "1m", 60, [[1000, 1, 2, 0.5, 1, 1]]

  def trade(trade_id, pair):
    times = {"open_timestamp": 1000, "close_timestamp": 1000 + trade_id * 1000}
    return {"trade_id": trade_id, "pair": pair, "is_open": False, "open_rate": 1.0, **times}

  config = {"exchange": "bybit", "trading_mode": "futures"}
  history = {1: trade(1, "OLD/USDT:USDT"), 2: trade(2, "ODD/USDT:USDT")}
  bot = SimpleNamespace(state={"config": config}, history=history)
  store = Store(tmp_path)
  excursions = Excursions(store, Market(), {"Fake": bot})
  await excursions._bot("Fake", 0)
  await excursions._bot("Fake", 0)
  assert (1, 1000) in store.excursions("Fake") and (2, 1000) not in store.excursions("Fake")
  assert asked.count("ODD/USDT:USDT") == 1  # asked again later, not every minute


async def test_order_flow_finds_a_coin_listed_later(monkeypatch):
  from nfiforge.orderflow import sources
  from nfiforge.orderflow.worker import Exchanges

  class Client:
    def __init__(self):
      self.markets, self.loads = {}, 0

    async def load_markets(self, reload=False):
      self.loads += 1
      self.markets = {"BTC": {}} if self.loads == 1 else {"BTC": {}, "NEW": {"id": "NEW"}}

    def market(self, symbol):
      if symbol not in self.markets:
        raise sources.ccxtpro.BadSymbol(symbol)
      return self.markets[symbol]

  client = Client()
  monkeypatch.setattr(sources, "make_exchange", lambda exchange, market: client)
  exchanges = Exchanges()
  assert (await exchanges.get("bybit", "swap", "BTC")).loads == 1
  assert (await exchanges.get("bybit", "swap", "NEW")).market("NEW") == {"id": "NEW"}
  for _ in range(3):
    await exchanges.get("bybit", "swap", "GONE")  # the caller's market() says it isn't there
  assert client.loads == 2


# =============================================================================
# ALERTS
# =============================================================================
def test_one_bad_phone_doesnt_stop_the_others(tmp_path, monkeypatch):
  store = Store(tmp_path)
  user_id = store.add_user("p", "x", "viewer")
  push, sent = Push(tmp_path, store), []
  store.add_push(user_id, "https://fcm.googleapis.com/fcm/send/a-broken", "AAAA", "BBBB", "ua")
  key = b64(_raw(ec.generate_private_key(ec.SECP256R1()).public_key()))
  store.add_push(user_id, "https://fcm.googleapis.com/fcm/send/b-fine", key, b64(b"0123456789abcdef"), "ua")

  async def post(self, url, content=None, headers=None):
    sent.append(url)
    return httpx.Response(201, request=httpx.Request("POST", url))

  monkeypatch.setattr(httpx.AsyncClient, "post", post)
  assert asyncio.run(push.send({"bot": "Live", "key": "liq", "level": "bad", "title": "t"})) == 1
  assert sent == ["https://fcm.googleapis.com/fcm/send/b-fine"]


async def test_password_change_keeps_this_devices_alerts(fake, tmp_path):
  _, url, _ = fake
  async with _app(url, tmp_path) as (app, client):
    keys = {"p256dh": (await client.get("/api/push/key")).json()["key"], "auth": b64(b"0123456789abcdef")}
    phone, other = "https://web.push.apple.com/phone", "https://web.push.apple.com/other"
    for endpoint in (phone, other):
      assert (await client.post("/api/push/subscribe", json={"endpoint": endpoint, "keys": keys})).json()["ok"]
    # keys no phone could have: refused, not saved to fail at every alert
    broken = {"endpoint": phone, "keys": {**keys, "p256dh": "AAAA"}}
    assert (await client.post("/api/push/subscribe", json=broken)).status_code == 400
    body = {"current": TEST_PW, "new": "another-password-456", "push": phone}
    assert (await client.post("/api/auth/password", json=body)).status_code == 200
    assert [row["endpoint"] for row in app.state.db.push_subs()] == [phone]


def test_alerts_near_their_limit_dont_come_and_go(tmp_path):
  # a value wobbling around its limit raised and resolved an alert at every check
  notifier = Notifier(Store(tmp_path), AlertSettings, lambda message: None)
  bot = SimpleNamespace(state={"connected": True, "ws_connected": True})
  for i in range(20):
    over = i % 2 == 0
    bot.state["profit"] = {"current_drawdown": 0.101 if over else 0.099}
    notifier.check({"Live": bot}, {"ram": 92.5 if over else 91.5, "disk": 90.2 if over else 89.8}, now=1e9 + i * 15)
  titles = [note["title"] for note in notifier.store.notes(100)]
  assert len(titles) == 3 and not any(title.startswith("Resolved") for title in titles), titles
  bot.state["profit"] = {"current_drawdown": 0}
  for i in range(20, 60):
    notifier.check({"Live": bot}, {"ram": 50, "disk": 50}, now=1e9 + i * 15)
  assert not notifier.active  # clear for good: resolved


def test_a_stopped_bot_isnt_called_stuck():
  # freqtrade's loop time stands still while it is stopped on purpose
  from nfiforge.health import checks

  state = {
    "connected": True,
    "ws_connected": True,
    "config": {"state": "stopped"},
    "health": {"last_process_ts": time.time() - 7200},
  }
  assert [key for key, *_ in conditions("Live", state, AlertSettings(), time.time())] == ["state"]
  assert not [check for check in checks(state, False, False, None) if check["key"] == "loop"]
  state["config"]["state"] = "running"
  assert "stuck" in [key for key, *_ in conditions("Live", state, AlertSettings(), time.time())]
  assert [check["level"] for check in checks(state, False, False, None) if check["key"] == "loop"] == ["bad"]


# =============================================================================
# STARTING UP
# =============================================================================
def test_settings_from_another_version_still_load(tmp_path):
  # a value this version doesn't know (back to an older one, a hand edit) stopped nfiforge from starting at all
  saved = {
    "timezone": "local",
    "fiat": "NOPE",
    "gauges": {"cpu": {"enabled": True, "style": "hologram", "warn": 50}},
    "alerts": {"liq_pct": "lots", "ram_pct": 80},
    "layouts": {"live": {"items": [], "hidden": ["x"]}},
  }
  (tmp_path / "settings.json").write_text(json.dumps(saved))
  settings = SettingsStore(tmp_path).settings
  assert settings.timezone == "local" and settings.layouts["live"]["hidden"] == ["x"]
  assert settings.gauges["cpu"].style is None and settings.gauges["cpu"].warn == 50
  assert settings.fiat == "AUD" and settings.alerts.liq_pct == 15 and settings.alerts.ram_pct == 80
  # half a file: starts on the defaults, the file is kept aside
  (tmp_path / "settings.json").write_text('{"timezone": "loc')
  assert SettingsStore(tmp_path).settings.timezone == "utc"
  assert (tmp_path / "settings.json.damaged").read_text() == '{"timezone": "loc'
  (tmp_path / "settings.json").write_text("null")  # json, but no settings
  assert SettingsStore(tmp_path).settings.timezone == "utc"


def test_missing_key_file_is_explained(tmp_path, monkeypatch, capsys, key_file):
  # bots added on the page, their key file gone: a page of traceback instead of the reason
  import sys

  from nfiforge import __main__, vault

  row = {"name": "Added", "url": "http://127.0.0.1:1", "username": "u", "password": vault.encrypt("p")}
  (tmp_path / "bots.json").write_text(json.dumps([row]))
  key_file.unlink()
  config = tmp_path / "config.yaml"
  config.write_text(f"port: 0\ndata_dir: {tmp_path}\nbots: []\n")
  monkeypatch.setattr(sys, "argv", ["nfiforge", "--config", str(config)])
  with pytest.raises(SystemExit) as stopped:
    __main__.main()
  assert stopped.value.code == 2
  shown = capsys.readouterr().err
  assert "cannot start" in shown and "key file" in shown and str(key_file) in shown
  # and the log keeps no line per request to every bot
  assert logging.getLogger("httpx").getEffectiveLevel() == logging.WARNING


def test_service_install_restarts_a_running_one(tmp_path, monkeypatch):
  # `enable --now` leaves a running service on its old config
  from nfiforge import setup

  folder = tmp_path / "my config 100%"
  folder.mkdir()
  config = folder / "config.yaml"
  config.write_text("bots: []\n")
  calls = []
  monkeypatch.setattr(setup, "UNIT", tmp_path / "nfiforge.service")
  monkeypatch.setattr(setup.shutil, "which", lambda name: f"/usr/bin/{name}")
  monkeypatch.setattr(setup, "_systemctl", lambda *args: calls.append(args) or True)
  monkeypatch.setattr(setup.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout="Linger=yes"))
  setup.service("install", str(config))
  assert ("restart", "nfiforge") in calls and any(call[0] == "enable" for call in calls)
  line = next(line for line in setup.UNIT.read_text().splitlines() if line.startswith("ExecStart="))
  assert f'--config "{str(config).replace("%", "%%")}"' in line


def test_a_crash_between_schema_steps_can_go_on(tmp_path, monkeypatch):
  # the column was added, its step not counted: the next start failed on "duplicate column name", for good
  step = next(i for i, sql in enumerate(Store.MIGRATIONS, 1) if "ADD COLUMN access" in sql)

  class Crash(sqlite3.Connection):
    def execute(self, sql, *args):
      if sql == f"PRAGMA user_version = {step}":
        raise KeyboardInterrupt
      return super().execute(sql, *args)

  monkeypatch.setattr(Store, "_connect", lambda self: sqlite3.connect(self.path, timeout=5, factory=Crash))
  with pytest.raises(KeyboardInterrupt):
    Store(tmp_path)
  monkeypatch.undo()
  assert Store(tmp_path).schema_version() == len(Store.MIGRATIONS)


# =============================================================================
# SMALLER
# =============================================================================
async def test_sign_in_limit_holds_for_guesses_sent_at_once(fake, tmp_path):
  # a miss counted only after the slow password check: any number sent together got through
  _, url, _ = fake
  async with _app(url, tmp_path) as (_, client):
    guesses = [client.post("/api/auth/login", json={"username": "t-admin", "password": f"no-{n}"}) for n in range(12)]
    codes = [response.status_code for response in await asyncio.gather(*guesses)]
    assert codes.count(401) <= 5 and codes.count(429) >= 7, codes


async def test_release_check_keeps_the_last_answer(monkeypatch):
  # one failed look hid the update button for 6 hours; an odd answer broke the health checks
  from nfiforge import updates

  def down(url, timeout):
    raise httpx.ConnectError("no route")

  def answer(code, **parts):
    return lambda url, timeout: httpx.Response(code, request=httpx.Request("GET", url), **parts)

  no_release = answer(302, headers={"location": "https://github.com/c/d/releases"})
  for get in (down, answer(429), no_release, answer(200, text="<html>")):
    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(updates, "_cache", {"a/b": (time.time() - 7 * 3600, {"tag_name": "v9.9.9"})})
    assert (await updates.latest_release("a/b")).get("tag_name") == "v9.9.9"
    assert await updates.latest_release("c/d") == {}


def _github(monkeypatch, wheel=200):
  # github with its api limit used up: the release page and the downloads still answer
  asked = []

  def answer(method, url):
    asked.append(url)
    code = 403 if httpx.URL(url).host == "api.github.com" else 302 if url.endswith("/latest") else wheel
    headers = {"location": url.replace("latest", "tag/v99.1.0")} if code == 302 else {}
    return httpx.Response(code, headers=headers, content=b"the wheel", request=httpx.Request(method, url))

  @contextmanager
  def stream(method, url, **_):
    yield answer(method, url)

  monkeypatch.setattr(httpx, "get", lambda url, **_: answer("GET", url))
  monkeypatch.setattr(httpx, "stream", stream)
  return asked


async def test_update_works_with_the_api_limit_used_up(monkeypatch, capsys):
  # 403 rate limit exceeded: other programs on the same connection had made the hour's 60 calls, and the button failed
  from nfiforge import setup, updates

  asked, installed, after = _github(monkeypatch), [], []

  def run(command, **_):
    installed.append((command[:3], Path(command[3]).name, Path(command[3]).read_bytes()))
    return SimpleNamespace(returncode=0)

  monkeypatch.setattr(setup.Path, "exists", lambda self: False)
  monkeypatch.setattr(setup.shutil, "which", lambda name: name)
  monkeypatch.setattr(setup.subprocess, "run", run)
  monkeypatch.setattr(setup, "sync_btcgate", lambda pipx: after.append("btcgate"))
  monkeypatch.setattr(setup, "restart", lambda: after.append("restart"))
  setup.update()
  assert installed == [(["pipx", "install", "--force"], "nfiforge-99.1.0-py3-none-any.whl", b"the wheel")]
  assert after == ["btcgate", "restart"] and "installed 99.1.0" in capsys.readouterr().out
  assert asked[-1].endswith("/releases/download/v99.1.0/nfiforge-99.1.0-py3-none-any.whl")

  _github(monkeypatch, wheel=404)  # the release is out, its file isn't yet
  with pytest.raises(SystemExit, match="no .whl yet"):
    setup.update()
  assert len(installed) == 1

  monkeypatch.setattr(updates, "_cache", {})
  found = await updates.check()
  assert found["newer"] and found["latest"] == "99.1.0" and found["url"].endswith("/NFIForge/releases/tag/v99.1.0")


async def test_a_crashed_change_is_in_the_audit_log(fake, tmp_path, monkeypatch):
  _, url, _ = fake
  async with _app(url, tmp_path, raise_app_exceptions=False) as (app, client):

    def save(settings):
      raise OSError("No space left on device")

    monkeypatch.setattr(app.state.settings, "save", save)
    assert (await client.put("/api/settings", json={})).status_code == 500
    rows = [row for row in app.state.db.audit() if row["action"] == "change settings"]
    assert [row["status"] for row in rows] == [500]


# =============================================================================
# WORKERS
# =============================================================================
def test_btcgate_files_hold_no_infinity(tmp_path):
  # one infinite value in a worker's file and the page it feeds answered HTTP 500
  pytest.importorskip("btcgate")
  from nfiforge.btcgate.worker import write_json

  write_json(tmp_path / "x.json", {"a": float("inf"), "b": [float("nan"), 1.5], "c": {"d": -float("inf")}, "e": "NaN"})
  assert json.loads((tmp_path / "x.json").read_text()) == {"a": None, "b": [None, 1.5], "c": {"d": None}, "e": "NaN"}


def test_btcgate_recovery_post_isnt_retried_at_once(tmp_path):
  # a failing daily recovery list was asked for every 5 s until midnight utc
  pytest.importorskip("btcgate")
  from nfiforge.btcgate.worker import Worker

  tries = []

  def fail():
    tries.append(1)
    raise RuntimeError("binance said no")

  worker = Worker(tmp_path)
  worker.engine = SimpleNamespace(btcgate_recovery_rows=fail)
  worker.tickers, worker.recovery_hour, worker.scan_t = {"BTC/USDT:USDT": {}}, 0, time.time()
  for _ in range(3):
    worker.scan_tick()
    end = time.time() + 5
    while worker.scan_busy and time.time() < end:
      time.sleep(0.01)
  assert len(tries) == 1


def test_btcgate_damaged_candle_file_is_fetched_again(tmp_path):
  pytest.importorskip("btcgate")
  from nfiforge.btcgate.worker import Candles, Weight

  class Exchange:
    def fetch_ohlcv(self, pair, timeframe, since, limit):
      return [[since + i * 300_000, 1, 1, 1, 1, 1] for i in range(limit)]

  candles = Candles(Exchange(), Weight(100_000), tmp_path)
  candles._file("BTC/USDT:USDT", "5m").write_bytes(b"\x80\x04 half a file")
  candles.update("BTC/USDT:USDT", "5m", int(time.time() * 1000))
  assert len(candles.get("BTC/USDT:USDT", "5m"))


def test_btcgate_first_save_keeps_the_first_settings(tmp_path):
  # saved on the page before the worker ever ran: it then watched the 150-coin list instead of the bots' coins
  from nfiforge.btcgate.settings import Change, save, view

  save(tmp_path, Change(push=["lock"]))
  assert view(tmp_path)["coins"] == "bots" and view(tmp_path)["push"] == ["lock"]
  save(tmp_path, Change(coins="full"))
  save(tmp_path, Change(push=[]))
  assert view(tmp_path)["coins"] == "full"


async def test_order_flow_fill_crosses_quiet_hours():
  # binance answers one hour from since=: an hour without trades read as "caught up", the rest never came
  from nfiforge.orderflow import sources

  hour, start = 3_600_000, 1_790_000_000_000

  class Binance:
    id = "binance"

    async def fetch_trades(self, symbol, since=None, limit=1000, params=None):
      return [trade for trade in trades if since <= trade["timestamp"] <= since + hour][:limit]

  at = [start + 60_000, start + hour // 2, start + 5 * hour, start + 5 * hour + 1, start + 9 * hour]
  trades = [{"id": str(i), "timestamp": ts, "price": 1.0, "amount": 1.0, "side": "buy"} for i, ts in enumerate(at)]
  first, last, out = await sources.rest_trades(Binance(), "X", start, start + 10 * hour, 1.0)
  assert (first, last) == (start, start + 10 * hour) and [trade[0] for trade in out] == at


async def test_order_flow_asks_again_for_a_missing_book_file(tmp_path, monkeypatch):
  # binance publishes a day's file late: once missing, it was never asked for again
  from nfiforge.orderflow.worker import RETRY_MISSING, Pair, Worker

  worker, asked = Worker(tmp_path), []
  pair = Pair(worker, "binance", "swap", "BTC/USDT:USDT")
  pair.live_start = int(time.time() * 1000)
  worker.settings["book_history_days"] = 1

  async def book_file(url, use):
    asked.append(url)
    pair.missing[url] = time.time()
    return False

  monkeypatch.setattr(pair, "_book_file", book_file)
  try:
    await pair._fill_book({"id": "BTCUSDT"}, {"id": 1}, 1.0)
    first = len(asked)
    await pair._fill_book({"id": "BTCUSDT"}, {"id": 1}, 1.0)
    assert first and len(asked) == first
    pair.missing = {url: time.time() - RETRY_MISSING - 1 for url in pair.missing}
    await pair._fill_book({"id": "BTCUSDT"}, {"id": 1}, 1.0)
    assert len(asked) == 2 * first
  finally:
    await worker.http.aclose()

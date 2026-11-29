import time

import httpx
from fake_freqtrade import PASSWORD, USER
from nfiforge.config import AppConfig
from nfiforge.store import Store
from test_phase0 import TEST_PW, _signin


def _cfg(url: str, tmp_path) -> AppConfig:
  bot = {"name": "Fake", "url": url, "username": USER, "password": PASSWORD}
  config = AppConfig.model_validate({"bots": [bot], "update_check": False})
  config.data_dir = str(tmp_path)
  return config


def test_repeats_fold_into_one_row(tmp_path):
  db = Store(tmp_path)
  for _ in range(3):
    db.add_audit("ann", "1.2.3.4", "change settings")
  db.add_audit("ann", "1.2.3.4", "add bot", "B")
  rows = db.audit()
  assert [(row["action"], row["count"]) for row in rows] == [("add bot", 1), ("change settings", 3)]
  assert db.audit(before=rows[0]["ts"]) == rows[1:]


async def test_changes_are_logged_without_secrets(fake, tmp_path):
  _, url, _ = fake
  from nfiforge.app import create_app

  app = create_app(_cfg(url, tmp_path))
  db = app.state.db
  transport = httpx.ASGITransport(app=app)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=transport, base_url="http://t") as viewer,
  ):
    bad = await admin.post("/api/auth/login", json={"username": "t-admin", "password": "nope-nope-nope"})
    assert bad.status_code == 401
    await _signin(app, admin)
    await _signin(app, viewer, role="viewer")
    response = await admin.post("/api/users", json={"username": "bob", "password": "bob-password-1", "role": "viewer"})
    bob = response.json()["id"]
    await admin.put(f"/api/users/{bob}", json={"role": "admin", "password": "another-pass-2"})
    await admin.delete(f"/api/users/{bob}")
    await admin.post("/api/notifications/read", json={})  # noise: not logged
    assert (await viewer.get("/api/audit")).status_code == 403  # admins only
    rows = (await admin.get("/api/audit")).json()

  seen = [(row["user"], row["action"], row["target"], row["status"]) for row in reversed(rows)]
  assert seen == [
    ("t-admin", "sign in", "", 401),
    ("t-admin", "sign in", "", 200),
    ("t-viewer", "sign in", "", 200),
    ("t-admin", "add user", "bob (viewer)", 200),
    ("t-admin", "edit user", "bob: role, password", 200),
    ("t-admin", "remove user", "bob", 200),
  ]
  text = str(db.audit())
  assert TEST_PW not in text and "bob-password-1" not in text and "another-pass-2" not in text
  assert all(row["ts"] <= time.time() and row["ip"] for row in rows)

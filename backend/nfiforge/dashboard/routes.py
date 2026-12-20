"""Optional public dashboard. All results come from the existing connectors."""

from __future__ import annotations

import asyncio
import errno
import fcntl
import json
import logging
import math
import os
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from nfiforge.auth import RateLimit, digest, new_secret
from nfiforge.config import BotConfig
from nfiforge.dashboard import statistics as public

log = logging.getLogger(__name__)


class Publication:
  def __init__(self, db, bots):
    self.db = db
    self.bots = bots
    self.settings = db.dashboard()
    self.restarting: set[str] = set()
    self.snapshot = b""
    self.refreshed = self.retry_at = self.expires = 0.0
    self.revision = new_secret()[0]

  @contextmanager
  def worker_lock(self, data_dir):
    if os.environ.get("WEB_CONCURRENCY", "1") != "1":
      raise RuntimeError("The public dashboard requires a single API worker. Set WEB_CONCURRENCY=1.")
    # Keep the inode in place. Closing the descriptor releases the lock even after a crash.
    with (Path(data_dir) / ".nfiforge.lock").open("a") as lock:
      try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
      except BlockingIOError as exc:
        raise RuntimeError("Another NFIForge worker already owns this data directory.") from exc
      except OSError as exc:
        if exc.errno not in (errno.ENOLCK, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS):
          raise
        log.warning("Dashboard lock unavailable (%s). Continuing without a lock. Run only one API worker.", exc)
      self.check()
      yield

  @contextmanager
  def editing(self, old: BotConfig, new: BotConfig):
    if not any(item["bot"] == old.name for item in self.settings["bots"]):
      yield
      return
    if public.identity(old, {}) != public.identity(new, {}):
      self.suspend(old.name, "connection changed")
    if old.name != new.name:
      items = [item | {"bot": new.name} if item["bot"] == old.name else item for item in self.settings["bots"]]
      bindings = dict(self.settings.get("bindings", {}))
      if old.name in bindings:
        bindings[new.name] = bindings.pop(old.name)
      self.save(self.settings | {"bots": items, "bindings": bindings})
    else:
      # Invalidate any in-flight calculation while the replacement verifies its reported identity.
      self.invalidate(self.settings.copy())
    self.restarting.add(new.name)
    try:
      yield
    finally:
      self.restarting.discard(new.name)
      self.check()

  def remove(self, name: str) -> None:
    if any(item["bot"] == name for item in self.settings["bots"]):
      remaining = [item for item in self.settings["bots"] if item["bot"] != name]
      published = self.settings["enabled"]
      bindings = dict(self.settings.get("bindings", {}))
      bindings.pop(name, None)
      self.save({**self.settings, "bots": remaining, "bindings": bindings, "enabled": published and bool(remaining)})
      if published:
        self.db.add_audit("system", "-", "remove bot from dashboard", name)
        self.check()

  def save(self, settings: dict) -> None:
    self.db.save_dashboard(settings)
    self.invalidate(settings)

  def invalidate(self, settings: dict) -> None:
    self.settings, self.snapshot, self.retry_at = settings, b"", 0.0
    self.revision = new_secret()[0]

  def suspend(self, name: str, reason: str) -> None:
    if self.settings["enabled"] and any(item["bot"] == name for item in self.settings["bots"]):
      self.save({**self.settings, "enabled": False, "suspended": True, "reason": f"{name}: {reason}"})
      self.db.add_audit("system", "-", "suspend dashboard", f"{name}: {reason}")

  def check(self) -> bool:
    if not self.settings["enabled"]:
      return False
    if len(self.settings["bots"]) == 1 and set(self.settings.get("sections", [])) == {"compare"}:
      self.suspend(self.settings["bots"][0]["bot"], "comparison requires two bots")
      return False
    ready = False
    for item in self.settings["bots"]:
      name = item["bot"]
      if name in self.restarting:
        continue
      connector = self.bots.get(name)
      binding = self.settings.get("bindings", {}).get(name)
      if not connector or not binding or not self.settings.get("sections"):
        self.suspend(name, "missing bot or permissions")
        return False
      state = connector.state
      info = state.get("config")
      if state.get("fresh_db") or (
        info is not None and (type(info.get("dry_run")) is not bool or binding != public.identity(connector.bot, info))
      ):
        self.suspend(name, "database changed" if state.get("fresh_db") else "connection or trading mode changed")
        return False
      if info and state["updated"].get("trades"):
        ready = True
    return ready


def router(live: Publication, no_store: dict) -> APIRouter:
  api = APIRouter()
  refresh_task = None

  def admin_settings():
    return JSONResponse({k: v for k, v in live.settings.items() if k != "bindings"}, headers=no_store)

  @api.get("/api/manage/live")
  async def dashboard_settings():
    return admin_settings()

  @api.post("/api/manage/live")
  async def dashboard_publish(body: public.Dashboard, request: Request, preview: bool = False):
    request.state.audit_action = (
      "preview dashboard" if preview else ("update dashboard" if live.settings["enabled"] else "publish dashboard")
    )
    request.state.audit_target = (
      f"{len(body.bots)} bots, {len(body.sections)} sections, delay {body.delay_minutes}m, "
      f"daily outcomes {body.daily_outcomes}, daily hours {body.daily_hours}"
    )
    names = {item.name.casefold() for item in body.bots}
    selected = {item.bot for item in body.bots}
    if len(names) != len(body.bots) or len(selected) != len(body.bots) or not selected.issubset(live.bots):
      raise HTTPException(422, "Choose existing bots with distinct public names")
    if len(selected) == 1 and set(body.sections) == {"compare"}:
      raise HTTPException(422, "Choose two bots to show only the comparison")
    bindings = {}
    for name in selected:
      connector = live.bots[name]
      state = connector.state
      info = state.get("config") or {}
      if state.get("fresh_db") or not state["updated"].get("trades") or type(info.get("dry_run")) is not bool:
        raise HTTPException(
          409, "Wait for bot history and trading mode, and resolve any database changes before publishing."
        )
      bindings[name] = public.identity(connector.bot, info)
    settings = body.model_dump() | {"enabled": True, "bindings": bindings}
    stamp = digest(live.revision + json.dumps(settings, sort_keys=True))
    if preview:
      data = public.sources(live.bots, settings)
      view = await asyncio.to_thread(public.dashboard_view, data, settings)
      return JSONResponse(view, headers={**no_store, "X-Dashboard-Preview": stamp})
    if request.headers.get("x-dashboard-preview") != stamp:
      raise HTTPException(409, "Preview the current bot connections and permissions before publishing.")
    live.save(settings)
    return admin_settings()

  @api.delete("/api/manage/live")
  async def dashboard_unpublish(request: Request):
    request.state.audit_target = f"{len(live.settings['bots'])} bots"
    live.save({**live.settings, "enabled": False, "suspended": False, "reason": ""})
    return admin_settings()

  # A bridge or proxy can present many viewers as one client of the cached snapshot.
  live_limit = RateLimit(limit=600, window=60)

  async def rebuild(settings):
    try:
      data = public.sources(live.bots, settings)

      def build():
        view = public.dashboard_view(data, settings)
        # A recent HTTP response must never extend the lifetime of old trade data.
        oldest = min((row["updated"] for row in view["bots"] if "ranges" in row), default=view["generated"])
        return JSONResponse(view).body, oldest + public.MAX_AGE

      body, deadline = await asyncio.to_thread(build)
    except Exception:
      log.exception("Public dashboard refresh failed")
      if settings is live.settings:
        live.retry_at = time.monotonic() + 15
      return
    # A revoked or replaced publication must never be restored by an in-flight refresh.
    if settings is live.settings and live.check():
      live.snapshot, live.refreshed, live.expires = body, time.monotonic(), deadline
      live.retry_at = 0.0

  @api.get("/api/live")
  async def live_page(request: Request):
    nonlocal refresh_task
    who = request.client.host if request.client else "?"
    if wait := live_limit.blocked(who):
      return Response(status_code=429, headers={**no_store, "Retry-After": str(math.ceil(wait))})
    live_limit.fail(who)
    if not live.check():
      return Response(status_code=404 if not live.settings["enabled"] else 503, headers=no_store)
    now = time.monotonic()
    if (not live.snapshot or now - live.refreshed >= 60 or time.time() >= live.expires) and now >= live.retry_at:
      if refresh_task is None or refresh_task.done():
        refresh_task = asyncio.create_task(rebuild(live.settings))
      await asyncio.shield(refresh_task)
    if not live.settings["enabled"]:
      return Response(status_code=404, headers=no_store)
    if not live.snapshot or time.monotonic() - live.refreshed >= public.MAX_AGE or time.time() >= live.expires:
      return Response(status_code=503, headers=no_store)
    headers = {**no_store, "X-Live-Time": str(time.time())}
    if live.retry_at:
      headers["X-Live-Stale"] = "1"
    return Response(live.snapshot, media_type="application/json", headers=headers)

  return api

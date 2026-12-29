# newer release check: github's public releases api, at most every 6 hours, quiet on any failure (private repo, offline)

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

from nfiforge import REPO, __version__

_cache: dict[str, tuple[float, dict]] = {}
JOB = "nfiforge-update"  # the web button's update runs as this systemd user unit, apart from the service it restarts


def _ver(version: str) -> tuple[int, ...]:
  try:
    return tuple(int(part) for part in version.lstrip("v").split("-")[0].split("."))
  except ValueError:
    return (0,)


async def latest_release(repo: str) -> dict:
  # a repo's latest github release, asked for every 6 hours; a failed look keeps the last answer, {} when there's none
  # yet (asked again after half an hour)
  fetched_at, data = _cache.get(repo, (0.0, {}))
  if time.time() - fetched_at > (6 * 3600 if data else 1800):
    try:
      async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(
          f"https://api.github.com/repos/{repo}/releases/latest", headers={"Accept": "application/vnd.github+json"}
        )
      if response.status_code == 200:
        data = response.json()
    except (httpx.HTTPError, ValueError):  # ValueError: a page that isn't json
      pass
    _cache[repo] = (time.time(), data)
  return data


def newer(latest: str, current: str) -> bool:
  return _ver(latest) > _ver(current)


async def check(enabled: bool = True) -> dict:
  # docker installs update with the installer, pipx ones by installing the release's wheel
  how = "./install.sh --update" if Path("/.dockerenv").exists() else "nfiforge update"
  out = {"current": __version__, "latest": None, "newer": False, "url": None, "how": how, "button": blocker() is None}
  if not enabled:
    return out
  release = await latest_release(REPO)
  if release.get("tag_name"):
    out.update(latest=release["tag_name"].lstrip("v"), url=release.get("html_url"))
    out["newer"] = newer(out["latest"], __version__)
  return out


def blocker() -> str | None:
  # why the web button can't update this install, None when it can: pipx installs run as the systemd user service
  if Path("/.dockerenv").exists():
    return "docker install: run ./install.sh --update"
  if not os.environ.get("INVOCATION_ID") or not shutil.which("systemd-run"):
    return "not running as the nfiforge service: run nfiforge update"
  if not shutil.which("pipx"):
    return "pipx not found: run nfiforge update"
  return None


def start() -> str | None:
  # `nfiforge update` in its own unit, so it lives through the service restart; one at a time (the unit name is the
  # lock); the error when it didn't start
  found = subprocess.run(
    [
      "systemd-run",
      "--user",
      "--collect",
      "--quiet",
      f"--unit={JOB}",
      sys.executable,
      "-u",
      "-m",
      "nfiforge",
      "update",
    ],
    capture_output=True,
    text=True,
    timeout=15,
    check=False,
  )
  if found.returncode:
    return "an update is already running" if "already" in found.stderr else found.stderr.strip() or "didn't start"
  return None


def job(since: float) -> dict:
  # the update unit: still running, and its output since it started (the journal keeps it after the unit is gone)
  since = since if 0 < since < 1e11 else 0  # seconds; junk (nan, inf) reads from the start
  state = subprocess.run(["systemctl", "--user", "is-active", JOB], capture_output=True, text=True, check=False)
  log = subprocess.run(
    ["journalctl", "--user", "-u", JOB, f"--since=@{int(since)}", "-n", "30", "-o", "cat", "--no-pager"],
    capture_output=True,
    text=True,
    check=False,
  )
  return {"running": state.stdout.strip() in ("active", "activating"), "log": log.stdout.splitlines()}

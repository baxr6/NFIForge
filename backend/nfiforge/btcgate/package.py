# the btcgate package nfiforge is pinned to against the one installed. pipx keeps an injected
# package through `pipx install --force`, so `nfiforge update` asks this module (run from the new install) whether to
# inject the new pin: `python -m nfiforge.btcgate.package` prints the spec when it's needed, nothing when not

from __future__ import annotations

import importlib.metadata
import json

# the one place the pin lives: pypi refuses git urls in package metadata, so it isn't an extra (BTCGate 2.40.4)
PIN = "btcgate @ git+https://github.com/baxr6/BTCGate.git@892e7e0bb9b132308b3f256cd8f954fa316f37b2"


def pinned() -> str:
  return PIN


def installed_commit() -> str | None:
  # the commit an install from git recorded; None when btcgate is missing or wasn't installed from git
  try:
    direct = json.loads(importlib.metadata.distribution("btcgate").read_text("direct_url.json") or "{}")
  except (importlib.metadata.PackageNotFoundError, ValueError):
    return None
  return direct.get("vcs_info", {}).get("commit_id")


def install_command() -> str:
  return f"pipx inject --force nfiforge TA-Lib '{pinned()}'"


def stale() -> bool:
  # true only when both commits are known and differ (a local or editable btcgate is left alone)
  spec, commit = pinned(), installed_commit()
  return bool(spec and commit) and not spec.endswith(f"@{commit}")


if __name__ == "__main__":
  if stale():
    print(pinned())

# bots added from the web ui: data_dir/bots.json, owner-only, passwords encrypted (vault.py) when a key is at hand.
# bots from config.yaml are never written here and can't be edited from the ui

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from nfiforge import vault
from nfiforge.config import BotConfig, explained


class UiBots:
  def __init__(self, data_dir: str | Path) -> None:
    self.path = Path(data_dir) / "bots.json"

  def load(self) -> list[BotConfig]:
    if not self.path.exists():
      return []
    try:
      raw = json.loads(self.path.read_text())
      bots = [BotConfig.model_validate(bot) for bot in raw]
    except ValueError as e:  # its key file gone or another install's, or a damaged file
      raise explained(self.path, e) from e
    # a file from before encryption: rewrite it encrypted once
    if any(not vault.encrypted(bot.get("password")) for bot in raw) and vault.can_encrypt():
      self.save(bots)
    return bots

  def save(self, bots: list[BotConfig]) -> None:
    self.path.parent.mkdir(parents=True, exist_ok=True)
    # temp file + rename: a crash mid-write never leaves a half file; 0600 from the start
    fd, tmp_path = tempfile.mkstemp(dir=self.path.parent, prefix=".bots.")
    rows = [
      bot.model_dump(
        include={"name", "url", "username", "password", "trading", "radar", "container", "starting_balance"}
      )
      for bot in bots
    ]
    if vault.can_encrypt():
      for row in rows:
        row["password"] = vault.encrypt(row["password"])
    with os.fdopen(fd, "w") as f:
      json.dump(rows, f, indent=2)
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, self.path)

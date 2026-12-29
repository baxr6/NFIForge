# user settings: one json file in data_dir, same on every device that opens the dashboard

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from nfiforge.fx import CURRENCIES

log = logging.getLogger(__name__)


class GaugeSetting(BaseModel):
  enabled: bool = True
  style: Literal["analog", "segment", "trend", "ring"] | None = None  # None = the gauge's own default look
  warn: float | None = None
  danger: float | None = None


# every gauge the ui knows; new ids get these defaults the first time they appear
GAUGE_DEFAULTS: dict[str, GaugeSetting] = {
  "cpu": GaugeSetting(warn=70, danger=90),
  "ram": GaugeSetting(warn=75, danger=90),
  "load": GaugeSetting(warn=1.0, danger=1.5),
  "disk": GaugeSetting(warn=80, danger=92),
  "swap": GaugeSetting(enabled=False, warn=30, danger=60),
  "temp": GaugeSetting(enabled=False, warn=75, danger=88),
  "exchange_ms": GaugeSetting(warn=200, danger=350),
  "loop_s": GaugeSetting(warn=10, danger=20),
  "btc_rsi": GaugeSetting(),
  "stake_used": GaugeSetting(),
  "slots_used": GaugeSetting(),
  "drawdown": GaugeSetting(warn=10, danger=20),
  "liq_distance": GaugeSetting(warn=20, danger=10),
}


class AlertSettings(BaseModel):
  api_down_s: float = 60  # bot api unreachable this long
  stuck_min: float = 10  # no bot loop for this long
  liq_pct: float = 15  # an open trade this close to liquidation (% of price)
  drawdown_pct: float = 10  # freqtrade's current drawdown above this
  disk_pct: float = 90  # host disk fuller than this
  ram_pct: float = 92  # host ram fuller than this
  container_mem_pct: float = 90  # a container this close to its memory limit
  trade_events: bool = True  # also keep fills, cancels, protections, warnings from the bot
  browser: bool = False  # desktop pop-ups while a tab is open (each browser asks once)


class Settings(BaseModel):
  timezone: str = "utc"  # "utc" or "local"
  day_boundary: str = "utc"  # Today panel starts at "utc" (freqtrade's day) or "local" midnight
  fiat: str | None = "AUD"  # also show USDT money in this currency; None = off
  gauges: dict[str, GaugeSetting] = Field(
    default_factory=lambda: {key: gauge.model_copy() for key, gauge in GAUGE_DEFAULTS.items()}
  )
  alerts: AlertSettings = Field(default_factory=AlertSettings)
  colorblind: bool = False  # up / down in blue / orange instead of green / red
  # a theme id (themes.py); one that's gone shows the built-in look
  theme: str = Field("nfiforge-dark", pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
  mode: Literal["dark", "light", "system"] = "dark"  # system follows the device; a one-mode theme ignores it
  # order flow worker options changed on the settings page, over config.yaml's (keys of OrderflowConfig, not enabled)
  orderflow: dict[str, Any] = Field(default_factory=dict)
  # per page panel layout from the ui: {"items": [{"i", "x", "y", "w", "h"}], "hidden": [ids]}; empty = ui default
  layouts: dict[str, dict[str, Any]] = Field(default_factory=dict)

  @field_validator("day_boundary")
  @classmethod
  def _day_boundary(cls, value: str) -> str:
    # older settings saved "freqtrade": freqtrade's day is utc midnight
    if value == "freqtrade":
      return "utc"
    if value not in ("utc", "local"):
      raise ValueError('expected "utc" or "local"')
    return value

  @field_validator("fiat")
  @classmethod
  def _display_currency(cls, value: str | None) -> str | None:
    if value is None:
      return None
    code = value.upper()
    if code not in CURRENCIES:
      raise ValueError("expected an ISO 4217 display currency")
    return code


class SettingsStore:
  def __init__(self, data_dir: str | Path) -> None:
    self.path = Path(data_dir) / "settings.json"
    self.settings = self._load()

  def _read(self) -> Settings:
    if not self.path.exists():
      return Settings()
    try:
      saved = json.loads(self.path.read_text())
      while True:
        try:
          return Settings.model_validate(saved)
        except ValidationError as e:
          # a value this version doesn't know (back to an older one, a hand edit): that one starts on its default
          *parents, key = e.errors()[0]["loc"]
          part = saved
          for parent in parents:
            part = part[parent]
          del part[key]
          log.warning("settings.json: %s not valid, using the default", ".".join(str(name) for name in (*parents, key)))
    except (ValueError, KeyError, IndexError, TypeError):  # not json, or nothing in it to leave out
      pass
    aside = self.path.with_name("settings.json.damaged")
    log.error("settings.json can't be read: starting on the defaults, the file is kept as %s", aside)
    os.replace(self.path, aside)
    return Settings()

  def _load(self) -> Settings:
    settings = self._read()
    for key, gauge in GAUGE_DEFAULTS.items():
      settings.gauges.setdefault(key, gauge.model_copy())
    return settings

  def save(self, settings: Settings) -> Settings:
    for key, gauge in GAUGE_DEFAULTS.items():
      settings.gauges.setdefault(key, gauge.model_copy())
    self.path.parent.mkdir(parents=True, exist_ok=True)
    # temp file + rename so a crash mid-write never leaves a half file
    fd, tmp_path = tempfile.mkstemp(dir=self.path.parent, prefix=".settings.")
    with os.fdopen(fd, "w") as f:
      f.write(settings.model_dump_json(indent=2))
    os.replace(tmp_path, self.path)
    self.settings = settings
    return settings

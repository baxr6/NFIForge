"""Public, aggregate-only statistics from the existing connector history."""

from __future__ import annotations

import json
import logging
import math
import time
from collections import defaultdict
from itertools import groupby
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from nfiforge.auth import digest
from nfiforge.share import DAYS, _day, _num, _pct

DAY = 86400000
MAX_AGE = 180
Section = Literal["cards", "equity", "drawdown", "calendar", "months", "trading", "risk", "compare", "direction"]
DEFAULT = ["cards", "equity", "drawdown", "calendar", "months", "trading", "risk", "compare"]


class PublicBot(BaseModel):
  model_config = ConfigDict(str_strip_whitespace=True)
  bot: str
  name: str = Field(min_length=1, max_length=60)
  description: str = Field(default="", max_length=240)


class Dashboard(BaseModel):
  model_config = ConfigDict(str_strip_whitespace=True)
  title: str = Field(min_length=1, max_length=80)
  bots: list[PublicBot] = Field(min_length=1)

  description: str = Field(default="", max_length=240)
  public_url: str = ""
  theme: Literal["system", "light", "dark"] = "system"
  sections: list[Section] = Field(min_length=1, max_length=9)
  daily_outcomes: bool = False
  daily_hours: bool = False
  delay_minutes: int = Field(default=0, ge=0, le=1440, strict=True)

  @field_validator("public_url")
  @classmethod
  def validate_public_url(cls, value: str) -> str:
    if not value:
      return ""
    url = HttpUrl(value)
    if (
      url.username
      or url.password
      or url.query
      or url.fragment
      or url.path not in ("/live", "/live/")
      or (url.scheme != "https" and url.host not in ("localhost", "127.0.0.1", "[::1]"))
    ):
      raise ValueError("Use an HTTPS dashboard URL ending in /live")
    return str(url).rstrip("/")


def identity(bot, config: dict) -> str:
  # Never persist credentials or the connection URL in public dashboard settings.
  return digest(
    json.dumps(
      [
        bot.url,
        bot.username,
        bot.container,
        config.get("dry_run"),
        config.get("demo_trading"),
        config.get("trading_mode"),
        config.get("exchange"),
        config.get("bot_name"),
      ],
      sort_keys=True,
    )
  )


def sources(bots, settings):
  # Capture a consistent read before handing the aggregate work to a worker thread.
  result = {}
  for item in settings["bots"]:
    name = item["bot"]
    connector = bots.get(name)
    if connector is None:  # temporarily absent during a connector restart
      continue
    state = connector.state
    if not state.get("config") or not state["updated"].get("trades"):
      continue
    result[name] = (
      state["updated"].get("trades"),
      state["config"]["dry_run"],
      bool(state.get("connected")),
      _num((state.get("balance") or {}).get("starting_capital")),
      list(connector.history.values()),
    )
  return result


class Close(NamedTuple):
  time: int
  profit: float
  hours: float | None
  short: bool | None


def percent(value, base):
  return _pct(value * 100 / base) if base > 0 else None


def outcomes(trades):
  wins = losses = duration = timed = 0
  for trade in trades:
    wins += trade.profit > 0
    losses += trade.profit < 0
    if trade.hours is not None:
      duration += trade.hours
      timed += 1
  return {
    "trades": len(trades),
    "wins": wins,
    "losses": losses,
    "hours": round(duration / timed, 3) if timed >= 3 else None,
  }


def quality(trades, base):
  result = outcomes(trades)
  gains = sum(t.profit for t in trades if t.profit > 0)
  loss = -sum(t.profit for t in trades if t.profit < 0)
  return {
    **result,
    "won": percent(result["wins"], len(trades)),
    "profit_factor": round(gains / loss, 2) if loss else None,
    "return": percent(gains - loss, base),
  }


def streak(values, positive):
  longest = current = 0
  for v in values:
    current = current + 1 if (v > 0 if positive else v < 0) else 0
    longest = max(current, longest)
  return longest


def period(trades, base, start, now, sections):
  result = {}
  if not sections.difference({"calendar", "months"}):
    return result
  totals = quality(trades, base)
  if "trading" in sections:
    gains = sum(t.profit for t in trades if t.profit > 0)
    loss = sum(t.profit for t in trades if t.profit < 0)
    avg_win = gains / totals["wins"] if totals["wins"] else 0
    avg_loss = loss / totals["losses"] if totals["losses"] else 0
    result["trading"] = {
      **totals,
      "avgWin": percent(avg_win, base) if avg_win else None,
      "avgLoss": percent(avg_loss, base) if avg_loss else None,
      "ratio": round(-avg_loss / avg_win, 2) if avg_win and avg_loss else None,
      "expectancy": percent((gains + loss) / len(trades), base) if trades else None,
      "winRun": streak((t.profit for t in trades), True),
      "lossRun": streak((t.profit for t in trades), False),
    }
  if "direction" in sections:
    result["direction"] = {
      name: quality(group, base)
      for short, name in [(False, "Long"), (True, "Short")]
      if len(group := [t for t in trades if t.short is short]) >= 3
    }

  # Analytics nets closes in the same second before testing a peak. Sample only after measuring risk.
  equity = peak = base
  peak_at = trades[0].time // 1000 * 1000 if trades else start
  deepest = recovered = current = 0
  daily = {}
  for second, group in groupby(trades, key=lambda t: t.time // 1000):
    at = second * 1000
    day = at // DAY * DAY
    previous = equity
    equity += sum(t.profit for t in group)
    if equity >= peak:
      if previous < peak:
        recovered = max(recovered, at - peak_at)
      peak, peak_at = equity, at
    current = percent(equity - peak, peak)
    deepest = min(deepest, current)
    opening = daily[day][0] if day in daily else previous
    daily[day] = (opening, equity, current)

  if "risk" in sections:
    under = max(0, now - peak_at) if equity < peak else 0
    days = [percent(end - opening, opening) for opening, end, _ in daily.values() if opening > 0]
    result["risk"] = {
      "current": current,
      "deepest": deepest,
      "under": under // 1000,
      "longest": max(recovered, under) // 1000,
      "recovery": recovered // 1000 if recovered else None,
      "best": max(days, default=None),
      "worst": min(days, default=None),
      "profitable": percent(sum(d > 0 for d in days), len(days)),
      "frequency": round(len(trades) / len(daily), 2) if daily else None,
    }
  if "compare" in sections:
    result["compare"] = {key: totals[key] for key in ("return", "won", "profit_factor", "trades")} | {
      "deepest": deepest
    }
  if "cards" in sections:
    result["cards"] = {key: totals[key] for key in ("return", "won", "profit_factor", "hours", "wins", "trades")} | {
      "deepest": deepest
    }
  if "equity" in sections or "drawdown" in sections:
    points = [(start, base, 0)] + [(min(day + DAY - 1, now), end, dd) for day, (_, end, dd) in daily.items()]
    if points[-1][0] < now:
      points.append((now, equity, current))
    if len(points) > 366:
      points = points[: -1 : len(points) // 365 + 1] + [points[-1]]
    result["times"] = [t for t, _, _ in points]
    if "equity" in sections:
      result["equity"] = [percent(end, base) for _, end, _ in points]
    if "drawdown" in sections:
      result["drawdown"] = [dd for _, _, dd in points]
  return result


def performance(history, cap, now, sections, *, daily_outcomes=False, daily_hours=False):
  today = now // DAY * DAY
  trades = []
  first = now
  for trade in history:
    close = trade.get("close_timestamp")
    if not close or close > now or trade.get("is_open"):
      continue
    opened = trade.get("open_timestamp")
    valid = opened and 0 < opened <= close
    profit = float(trade.get("close_profit_abs") or 0)
    if not math.isfinite(profit):
      raise ValueError("Invalid realised profit")
    first = min(first, opened if valid else close)
    trades.append(
      Close(
        int(close),
        profit,
        (close - opened) / 3600000 if valid else None,
        trade.get("is_short"),
      )
    )
  trades.sort(key=lambda t: t.time)
  first = int(first) // DAY * DAY
  row = {"since": _day(first) if trades else None, "ranges": {}}
  for length in (7, 30, 90, 365, 0):
    start = max(first, today - (length - 1) * DAY) if length else first
    i = next((i for i, t in enumerate(trades) if t.time >= start), len(trades))
    base = cap + sum(t.profit for t in trades[:i])
    if base > 0:
      row["ranges"][str(length)] = period(trades[i:], base, start, now, sections)

  daily = []
  months = defaultdict(float)
  years = defaultdict(float)
  balance = cap
  cutoff = max(first, today - (DAYS - 1) * DAY)
  for day, group in groupby(trades, key=lambda t: t.time // DAY * DAY):
    closed = list(group)
    profit = sum(t.profit for t in closed)
    date = _day(day)
    months[date[:7]] += profit
    years[date[:4]] += profit
    if day >= cutoff and "calendar" in sections:
      entry = {"day": date, "pct": percent(profit, balance), "trades": len(closed)}
      if len(closed) >= 3 and (daily_outcomes or daily_hours):
        details = outcomes(closed)
        if daily_outcomes:
          entry.update(wins=details["wins"], losses=details["losses"])
        if daily_hours:
          entry["hours"] = details["hours"]
      daily.append(entry)
    balance += profit

  def returns(groups):
    opening = cap
    values = {}
    for key, profit in groups.items():
      values[key] = percent(profit, opening)
      opening += profit
    return values

  monthly = returns(months)
  annual = returns(years)
  if "calendar" in sections:
    row.update(first=_day(cutoff), daily=daily)
    if "months" not in sections:
      row["calendarTotals"] = {k: v for k, v in monthly.items() if k >= _day(cutoff)[:7]}
  if "months" in sections:
    row.update(months=monthly, years=annual)
  if "cards" in sections:
    profit = sum(t.profit for t in trades if t.time >= today)
    row["recent"] = {
      "today": percent(profit, balance - profit),
      "month": monthly.get(_day(today)[:7], 0),
      "year": annual.get(_day(today)[:4], 0),
    }
  return row


def dashboard_view(data: dict, config: dict) -> dict:
  delay = config.get("delay_minutes", 0)
  generated = time.time()
  now = int((generated - 60 * delay) * 1000)
  sections = set(config["sections"])
  rows = []
  if len(config["bots"]) < 2:
    sections.discard("compare")
  for item in config["bots"]:
    if item["bot"] not in data:
      rows.append(
        {
          "name": item["name"],
          "description": item["description"],
          "mode": "Waiting for sync",
          "connected": False,
          "updated": None,
        }
      )
      continue
    updated, dry, connected, cap, history = data[item["bot"]]
    row = {
      "name": item["name"],
      "description": item["description"],
      "mode": "Paper trading" if dry else "Live trading",
      "connected": connected,
      "updated": updated,
    }
    if updated and 0 <= generated - updated < MAX_AGE and cap > 0:
      try:
        metrics = performance(
          history,
          cap,
          now,
          sections,
          daily_outcomes=config.get("daily_outcomes", False),
          daily_hours=config.get("daily_hours", False),
        )
        row.update(metrics)
      except Exception:
        logging.getLogger(__name__).exception("Dashboard calculation failed for %s", item["bot"])
        row["unavailable"] = True
    rows.append(row)
  return {
    "title": config["title"],
    "description": config.get("description", ""),
    "theme": config.get("theme", "system"),
    "bots": rows,
    "today": _day(now),
    "delay": delay,
    "generated": generated,
    "maxAge": MAX_AGE,
  }

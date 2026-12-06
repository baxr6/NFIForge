# ===========================================================================
# FIAT: what a usdt amount is worth in a real currency, from a real usdt market (usdt isn't exactly 1 usd).
# display only; the bots keep trading in usdt. public prices, no keys
# ===========================================================================
from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import UTC, date, datetime

import httpx

log = logging.getLogger(__name__)

# Active currencies with minor units from SIX ISO 4217 List One (2026-09-17), excluding fund codes.
# https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml
# fmt: off
CURRENCIES = {
  "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD", "BDT", "BHD", "BIF", "BMD", "BND",
  "BOB", "BRL", "BSD", "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHF", "CLP", "CNY", "COP", "CRC", "CUP", "CVE",
  "CZK", "DJF", "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS", "GIP", "GMD",
  "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF", "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY",
  "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD",
  "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MYR", "MZN", "NAD", "NGN", "NIO",
  "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF",
  "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL", "THB",
  "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "UYU", "UZS",
  # "VED",  # Enable when Frankfurter provides a USD/VED quote.
  "VES", "VND",
  "VUV", "WST", "XAF", "XCD", "XOF", "XPF", "YER", "ZAR", "ZMW",
  # "SLE", "XCG", "ZWG",  # Omitted from the display picker.
}
# fmt: on
DIRECT = ("AUD", "USD", "EUR", "GBP", "CAD", "CHF", "JPY")
FRESH_S = 60  # ask again after this
STALE_S = 300  # older than this and no rate is shown
REFERENCE_REFRESH_S = 3600
REFERENCE_MAX_DAYS = 7  # reference rates can carry over weekends and holidays


async def _kraken(client: httpx.AsyncClient, currency: str) -> float:
  response = (await client.get("https://api.kraken.com/0/public/Ticker", params={"pair": f"USDT{currency}"})).json()
  if response.get("error"):
    raise ValueError(response["error"])
  ticker = next(iter(response["result"].values()))
  return (float(ticker["a"][0]) + float(ticker["b"][0])) / 2


async def _btcmarkets(client: httpx.AsyncClient, currency: str) -> float:
  response = (await client.get(f"https://api.btcmarkets.net/v3/markets/USDT-{currency}/ticker")).json()
  return (float(response["bestBid"]) + float(response["bestAsk"])) / 2


# kraken first; btc markets (australian) as a fallback for aud
SOURCES = {currency: [("kraken", _kraken)] for currency in DIRECT}
SOURCES["AUD"].append(("btcmarkets", _btcmarkets))


class Fx:
  def __init__(self) -> None:
    self._rates: dict[str, dict] = {}
    self._references: dict[str, tuple[float, date, float]] = {}
    self._lock = asyncio.Lock()

  async def rate(self, currency: str) -> dict | None:
    currency = currency.upper()
    if currency not in CURRENCIES:
      raise ValueError(f"unknown display currency {currency}")
    async with self._lock:
      have = self._rates.get(currency)
      if have and time.time() - have["ts"] <= FRESH_S:
        return have
      async with httpx.AsyncClient(timeout=5) as client:
        return await self._rate(client, currency)

  async def _rate(self, client: httpx.AsyncClient, currency: str) -> dict | None:
    have = self._rates.get(currency)
    if have is None or time.time() - have["ts"] > FRESH_S:
      if currency in SOURCES:
        for name, fetch in SOURCES[currency]:
          try:
            rate = await fetch(client, currency)
          except Exception as e:
            log.warning("usdt/%s from %s failed: %s", currency, name, type(e).__name__)
            continue
          if math.isfinite(rate) and rate > 0:
            have = self._rates[currency] = {"currency": currency, "rate": rate, "ts": time.time(), "source": name}
            break
      elif (usd := await self._rate(client, "USD")) and (reference := await self._reference(client, currency)):
        _, as_of, usd_to_fiat = reference
        rate = usd["rate"] * usd_to_fiat
        if math.isfinite(rate) and rate > 0:
          have = self._rates[currency] = {
            "currency": currency,
            "rate": rate,
            "ts": usd["ts"],
            "source": f"{usd['source']} + Frankfurter",
            "reference_date": as_of.isoformat(),
          }
    return have if have and time.time() - have["ts"] <= STALE_S else None

  async def _reference(self, client: httpx.AsyncClient, currency: str) -> tuple[float, date, float] | None:
    now = time.time()
    today = datetime.fromtimestamp(now, UTC).date()
    have = self._references.get(currency)
    if have is None or now - have[0] > REFERENCE_REFRESH_S:
      try:
        response = await client.get(f"https://api.frankfurter.dev/v2/rate/USD/{currency}")
        row = response.raise_for_status().json()
        as_of, rate = date.fromisoformat(row["date"]), float(row["rate"])
        if (
          row["base"] == "USD"
          and row["quote"] == currency
          and math.isfinite(rate)
          and rate > 0
          and -1 <= (today - as_of).days <= REFERENCE_MAX_DAYS
        ):
          have = self._references[currency] = (now, as_of, rate)
      except (httpx.HTTPError, ValueError, TypeError, KeyError) as e:
        log.warning("usd/%s reference rate failed: %s", currency, type(e).__name__)
    return have if have and -1 <= (today - have[1]).days <= REFERENCE_MAX_DAYS else None

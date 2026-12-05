import json

import httpx
import pytest
from nfiforge import fx
from nfiforge.fx import Fx
from nfiforge.settings import SettingsStore


@pytest.mark.parametrize("code", ["SLE", "XCG", "ZWG"])
def test_saved_omitted_currency_loads_as_off(tmp_path, code):
  (tmp_path / "settings.json").write_text(json.dumps({"fiat": code, "timezone": "local"}))
  settings = SettingsStore(tmp_path).settings
  assert settings.fiat is None and settings.timezone == "local"


async def test_rate_mid_fallback_and_stale(monkeypatch):
  now = [1000.0]
  monkeypatch.setattr(fx.time, "time", lambda: now[0])
  calls = []
  kraken_up = [True]

  async def get(self, url, params=None):
    calls.append(url)
    request = httpx.Request("GET", url)
    if "kraken" in url:
      if not kraken_up[0]:
        raise httpx.ConnectError("down", request=request)
      return httpx.Response(
        200, json={"error": [], "result": {"USDTAUD": {"a": ["1.4320"], "b": ["1.4310"]}}}, request=request
      )
    return httpx.Response(200, json={"bestBid": "1.4300", "bestAsk": "1.4340"}, request=request)

  monkeypatch.setattr(httpx.AsyncClient, "get", get)
  rates = Fx()
  rate = await rates.rate("aud")
  assert rate["rate"] == pytest.approx(1.4315) and rate["source"] == "kraken"
  # cached inside a minute
  now[0] += 30
  await rates.rate("AUD")
  assert len(calls) == 1
  # kraken down: btc markets for aud
  kraken_up[0] = False
  now[0] += 60
  rate = await rates.rate("AUD")
  assert rate["rate"] == pytest.approx(1.432) and rate["source"] == "btcmarkets"
  # eur has no fallback: last rate shown up to 5 minutes, then none
  kraken_up[0] = True
  monkeypatch.setattr(httpx.AsyncClient, "get", get)
  assert (await rates.rate("EUR"))["source"] == "kraken"
  kraken_up[0] = False
  now[0] += 120
  assert (await rates.rate("EUR")) is not None
  now[0] += 200
  assert (await rates.rate("EUR")) is None
  with pytest.raises(ValueError):
    await rates.rate("XXX")


async def test_reference_conversion_reuses_rates_and_expires(monkeypatch):
  now = [1_796_428_800.0]  # 2026-12-05 UTC
  calls = []
  market_up = [True]
  monkeypatch.setattr(fx.time, "time", lambda: now[0])

  async def get(self, url, params=None):
    calls.append(url)
    request = httpx.Request("GET", url)
    if params == {"pair": "USDTUSD"}:
      if not market_up[0]:
        raise httpx.ConnectError("down", request=request)
      return httpx.Response(200, json={"result": {"USDTUSD": {"a": ["0.99"], "b": ["0.97"]}}}, request=request)
    currency = url.rsplit("/", 1)[-1]
    return httpx.Response(
      200, json={"base": "USD", "quote": currency, "date": "2026-12-05", "rate": 0.3845}, request=request,
    )

  monkeypatch.setattr(httpx.AsyncClient, "get", get)
  rates = Fx()
  omr = await rates.rate("omr")
  assert omr["rate"] == pytest.approx(0.98 * 0.3845)
  assert omr["reference_date"] == "2026-12-05" and omr["source"] == "kraken + Frankfurter"
  assert await rates.rate("OMR") == omr and len(calls) == 2
  assert (await rates.rate("INR"))["currency"] == "INR" and len(calls) == 3  # reuse USDT/USD
  with pytest.raises(ValueError):
    await rates.rate("VED")
  assert len(calls) == 3

  now[0] += fx.FRESH_S + 1
  assert (await rates.rate("OMR"))["rate"] == omr["rate"] and len(calls) == 4  # reuse the reference
  market_up[0] = False
  now[0] += fx.STALE_S + 1
  assert await rates.rate("OMR") is None

  market_up[0] = True
  now[0] += 8 * 86400
  assert await rates.rate("OMR") is None  # a new market price can't refresh an old reference date

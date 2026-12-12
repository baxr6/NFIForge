# orjson stays blocked: ccxt falls back to the stdlib json, in the app and in the worker process

import subprocess
import sys

CHECK = """
import nfiforge
import ccxt, ccxt.async_support, ccxt.pro, fastapi.responses
import sys
for name in ("ccxt.base.exchange", "ccxt.async_support.base.ws.client"):
  assert sys.modules[name].json_parser.__name__ == "json", name
assert sys.modules["orjson"] is None
"""


def test_ccxt_uses_stdlib_json():
  # a fresh interpreter: other tests may have imported ccxt already
  result = subprocess.run([sys.executable, "-c", CHECK], capture_output=True, text=True, timeout=120)
  assert result.returncode == 0, result.stderr

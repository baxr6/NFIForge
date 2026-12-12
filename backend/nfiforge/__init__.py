# nfiforge: real-time dashboard for freqtrade bots

import sys

__version__ = "1.3.6"
REPO = "baxr6/NFIForge"

# ccxt installs orjson, which has unpatched memory bugs (PYSEC-2026-4403..4406); blocked here, ccxt uses the stdlib json
sys.modules["orjson"] = None

import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

sys.path.insert(0, str(Path(__file__).parent))

from fake_freqtrade import make_fake  # noqa: E402  (needs the path above)


def _free_port() -> int:
  sock = socket.socket()
  sock.bind(("127.0.0.1", 0))
  port = sock.getsockname()[1]
  sock.close()
  return port


@pytest.fixture(autouse=True)
def key_file(tmp_path, monkeypatch):
  # every test gets its own bot-password key, never the real ~/.config/nfiforge/secret.key
  path = tmp_path / "secret.key"
  monkeypatch.setenv("NFIFORGE_KEY_FILE", str(path))
  return path


@pytest.fixture
def fake():
  app = make_fake()
  port = _free_port()
  server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
  thread = threading.Thread(target=server.run, daemon=True)
  thread.start()
  while not server.started:
    time.sleep(0.02)
  yield app, f"http://127.0.0.1:{port}", server
  server.should_exit = True
  thread.join(5)

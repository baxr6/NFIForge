import io
import json
import os
import stat
import sys

import pytest
from nfiforge import vault
from nfiforge.__main__ import main
from nfiforge.config import BotConfig, encrypt_inline_passwords, load_config
from nfiforge.uibots import UiBots


def test_round_trip_and_key_file(key_file):
  sealed = vault.encrypt("s3cret pass")
  assert sealed.startswith("enc:") and "s3cret" not in sealed
  assert vault.encrypt("s3cret pass") != sealed  # a fresh nonce each time
  assert vault.decrypt(sealed) == "s3cret pass"
  assert vault.decrypt("plain") == "plain"
  assert stat.S_IMODE(key_file.stat().st_mode) == 0o600


def test_missing_or_wrong_key_says_so(key_file):
  sealed = vault.encrypt("pw")
  key_file.unlink()
  with pytest.raises(vault.VaultError, match="missing"):
    vault.decrypt(sealed)
  vault.encrypt("other key now")
  with pytest.raises(vault.VaultError, match="doesn't match"):
    vault.decrypt(sealed)


def test_bot_config_decrypts_password_and_env(monkeypatch):
  sealed = vault.encrypt("pw1")
  assert BotConfig(name="a", url="http://x", username="u", password=sealed).password == "pw1"
  monkeypatch.setenv("NFIFORGE_PW_1", sealed)
  assert BotConfig(name="a", url="http://x", username="u", password_env="NFIFORGE_PW_1").password == "pw1"


def test_ui_bots_saved_encrypted_and_old_files_migrated(tmp_path):
  (tmp_path / "bots.json").write_text(json.dumps([{"name": "a", "url": "http://x", "username": "u", "password": "pw"}]))
  store = UiBots(tmp_path)
  assert [bot.password for bot in store.load()] == ["pw"]
  saved = json.loads((tmp_path / "bots.json").read_text())
  assert vault.encrypted(saved[0]["password"])
  assert [bot.password for bot in store.load()] == ["pw"]


def test_config_yaml_plain_passwords_encrypted_in_place(tmp_path):
  path = tmp_path / "config.yaml"
  path.write_text(
    "# my notes\nport: 8880\nbots:\n  - name: Live\n    url: http://x\n    username: u\n    password: 'p: w'\n"
    "  - name: Env\n    url: http://y\n    username: u\n    password_env: PW_ENV  # kept\n"
  )
  os.chmod(path, 0o600)
  os.environ["PW_ENV"] = "e"
  try:
    assert encrypt_inline_passwords(path) == 1
    text = path.read_text()
    assert "# my notes" in text and "p: w" not in text and "password_env: PW_ENV  # kept" in text
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert load_config(path).bots[0].password == "p: w"
    assert encrypt_inline_passwords(path) == 0  # nothing plain left
  finally:
    del os.environ["PW_ENV"]


def test_read_only_config_left_alone(tmp_path):
  path = tmp_path / "config.yaml"
  path.write_text("bots:\n  - name: a\n    url: http://x\n    username: u\n    password: pw\n")
  os.chmod(path, 0o400)
  assert encrypt_inline_passwords(path) == 0
  assert "password: pw" in path.read_text()


def test_cli_decrypt_round_trip(monkeypatch, capsys):
  sealed = vault.encrypt("pw two")
  monkeypatch.setattr(sys, "argv", ["nfiforge", "decrypt"])
  monkeypatch.setattr(sys, "stdin", io.StringIO(sealed + "\n"))
  main()
  assert capsys.readouterr().out.strip() == "pw two"


def test_ui_bots_keep_container(tmp_path):
  store = UiBots(tmp_path)
  store.save([BotConfig(name="a", url="http://x", username="u", password="pw", container="freqtrade_x")])
  assert [bot.container for bot in store.load()] == ["freqtrade_x"]

# bot api passwords at rest: "enc:" + base64url(nonce + aes-gcm ciphertext). the key is an owner-only file outside
# the data folder, so a backup or copy of config.yaml / .env / bots.json holds no usable password without it.
# plain passwords still load (older installs); they are encrypted where nfiforge can rewrite the file

from __future__ import annotations

import base64
import os
import stat
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PREFIX = "enc:"


class VaultError(ValueError):
  pass


def key_path() -> Path:
  # docker mounts it and sets NFIFORGE_KEY_FILE; pipx keeps it next to config.yaml
  default = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nfiforge" / "secret.key"
  return Path(os.environ.get("NFIFORGE_KEY_FILE") or default)


def _b64decode(text: str) -> bytes:
  return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _key(create: bool = False, *, private: bool = False) -> bytes | None:
  if private and os.name != "posix":
    raise VaultError("cannot verify owner-only key permissions")
  path = key_path()
  try:
    with path.open() as source:
      if private:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.geteuid():
          raise VaultError("share recovery requires an owner-only vault key")
      key = _b64decode(source.read().strip())
  except FileNotFoundError:
    if not create:
      return None
    key = AESGCM.generate_key(bit_length=256)
    try:
      path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
      fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
      return None  # read-only place (a docker install without the key mounted): stays plain
    with os.fdopen(fd, "w") as f:
      f.write(base64.urlsafe_b64encode(key).decode().rstrip("=") + "\n")
    return key
  except (OSError, ValueError) as e:
    raise VaultError(f"can't read the key file {path}: {e}") from e
  if len(key) != 32:
    raise VaultError(f"{path} is not a valid key (expected 32 bytes)")
  return key


def encrypted(value: str | None) -> bool:
  return bool(value) and value.startswith(PREFIX)


def can_encrypt() -> bool:
  return _key(create=True) is not None


def encrypt(plain: str, *, private: bool = False) -> str:
  key = _key(create=True, private=private)
  if key is None:
    raise VaultError(f"no key file at {key_path()} and it can't be made there")
  nonce = os.urandom(12)
  sealed = nonce + AESGCM(key).encrypt(nonce, plain.encode(), None)
  return PREFIX + base64.urlsafe_b64encode(sealed).decode().rstrip("=")


def decrypt(value: str, *, private: bool = False) -> str:
  # plain values pass through unchanged
  if not encrypted(value):
    return value
  key = _key(private=private)
  if key is None:
    raise VaultError(f"the password is encrypted but the key file {key_path()} is missing")
  try:
    sealed = _b64decode(value[len(PREFIX) :])
    return AESGCM(key).decrypt(sealed[:12], sealed[12:], None).decode()
  except (InvalidTag, ValueError) as e:
    raise VaultError(f"the password doesn't match the key file {key_path()} (another install's key?)") from e

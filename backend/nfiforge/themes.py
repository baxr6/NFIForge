# themes: hex colours for the ui's css variables plus optional logo / background / tab icon images, never css,
# script or urls. built-ins live here; admins add their own in data_dir/themes/: <id>.json (colours only) or a
# <id>/ folder of theme.json and the images (the settings page's import writes folders, a .json or a .zip)

from __future__ import annotations

import base64
import binascii
import io
import json
import re
import shutil
import zipfile
import zlib
from pathlib import Path
from typing import Any

FORMAT = 1  # the "nfiforgeTheme" number this release reads; bump only when old files would mean something else
MAX_BYTES = 32 * 1024
BUILTIN_PREFIX = "nfiforge-"
# used with fullmatch: "$" would let a line break through at the end
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
HEX_ALPHA = re.compile(r"#[0-9a-fA-F]{8}")
MODES = ("dark", "light")
TEXT = {"name": 40, "author": 60, "license": 40, "description": 200}
IMAGE_SLOTS = ("logo", "background", "background-dark", "icon")  # background-dark: the dark look's own, if given
IMAGE_BYTES = 1024 * 1024
# an import: base64 (4 / 3 bigger) of a zip of every picture at full size and theme.json, plus room for the zip itself
UPLOAD_BYTES = (len(IMAGE_SLOTS) * IMAGE_BYTES + MAX_BYTES) * 4 // 3 + 64 * 1024
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")

# a theme must give these for each mode it has; the rest are worked out from them when left out
BASE = ("void", "panel", "text", "green", "red", "amber", "brand-a", "brand-b")
# token: (colour it starts from, colour it moves towards, how far): a mix of two of the theme's own colours
MIXED = {
  "panel-raised": ("panel", "text", 0.03),
  "panel-hover": ("panel", "text", 0.06),
  "line": ("panel", "text", 0.1),
  "line-bright": ("panel", "text", 0.2),
  "text-dim": ("text", "panel", 0.42),
  "text-faint": ("text", "panel", 0.7),
  "green-dim": ("panel", "green", 0.2),
  "amber-dim": ("panel", "amber", 0.2),
  "red-dim": ("panel", "red", 0.2),
  # gauges: face (centre) fading to edge, metal rim, ticks and labels, needle; amount 0 copies the colour
  "gauge-face": ("panel", "text", 0.03),
  "gauge-edge": ("void", "void", 0),
  "gauge-rim": ("text", "brand-b", 0.25),
  "gauge-ink": ("text", "text", 0),
  "gauge-needle": ("red", "red", 0),
}
# token: (colour, opacity): the colour see-through, for glows
GLOWS = {
  "green-glow": ("green", 0.2),
  "amber-glow": ("amber", 0.18),
  "red-glow": ("red", 0.18),
  "brand-glow": ("brand-a", 0.33),
}
TOKENS = (*BASE, *MIXED, *GLOWS)
UP_DOWN = ("green", "green-glow", "green-dim", "red", "red-glow", "red-dim")


class ThemeError(ValueError):
  pass


def _rgb(hex_colour: str) -> tuple[int, int, int]:
  return int(hex_colour[1:3], 16), int(hex_colour[3:5], 16), int(hex_colour[5:7], 16)


def _hex(rgb: tuple[float, float, float]) -> str:
  return "#" + "".join(f"{round(max(0, min(255, part))):02x}" for part in rgb)


def _mix(start: str, end: str, amount: float) -> str:
  return _hex(tuple(a + (b - a) * amount for a, b in zip(_rgb(start), _rgb(end), strict=True)))


def _luminance(hex_colour: str) -> float:
  # wcag 2.2 relative luminance
  parts = [part / 255 for part in _rgb(hex_colour)]
  linear = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
  high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
  return (high + 0.05) / (low + 0.05)


def _colour(token: str, value: Any) -> str:
  # the one rule that keeps a theme from being anything but colours: #rgb or #rrggbb (#rrggbbaa for glows)
  glow = token.endswith("-glow")
  if not isinstance(value, str) or not (HEX.fullmatch(value) or (glow and HEX_ALPHA.fullmatch(value))):
    raise ThemeError(f"{token}: expected a colour like #1a2b3c")
  value = value.lower()
  return "#" + "".join(c * 2 for c in value[1:]) if len(value) == 4 else value


def _tokens(where: str, given: Any, allowed: tuple[str, ...], warnings: list[str]) -> dict[str, str]:
  if not isinstance(given, dict):
    raise ThemeError(f"{where}: expected an object of colours")
  out = {}
  for token, value in given.items():
    if token not in allowed:
      warnings.append(f"{where}: unknown colour {token!r} skipped")
      continue
    out[token] = _colour(f"{where}.{token}", value)
  return out


def _fill(colours: dict[str, str]) -> dict[str, str]:
  # every token, the given ones as they are, the rest worked out from this mode's own colours
  full = dict(colours)
  for token, (start, end, amount) in MIXED.items():
    full.setdefault(token, _mix(full[start], full[end], amount))
  for token, (source, opacity) in GLOWS.items():
    full.setdefault(token, full[source] + f"{round(opacity * 255):02x}")
  return full


def _check(where: str, colours: dict[str, str], warnings: list[str], strict: bool) -> None:
  # wcag 2.2: text 4.5:1 on its backgrounds, profit / loss 3:1 on panels; failing those refuses the theme
  problems = []
  for background in ("void", "panel"):
    if (ratio := contrast(colours["text"], colours[background])) < 4.5:
      problems.append(f"text on {background} is {ratio:.1f}:1, needs 4.5:1")
  for token in ("green", "red"):
    if (ratio := contrast(colours[token], colours["panel"])) < 3:
      problems.append(f"{token} on panel is {ratio:.1f}:1, needs 3:1")
  if problems and strict:
    raise ThemeError(f"{where}: " + "; ".join(problems))
  warnings.extend(f"{where}: {problem}" for problem in problems)
  for token in ("amber", "text-dim", "brand-b"):
    if (ratio := contrast(colours[token], colours["panel"])) < 3:
      warnings.append(f"{where}: {token} on panel is {ratio:.1f}:1, hard to read below 3:1")
  # gauges take the theme too, zones included: their ink, names and warn / danger zones must read on the face
  if (ratio := contrast(colours["gauge-ink"], colours["gauge-face"])) < 4.5:
    warnings.append(f"{where}: gauge-ink on gauge-face is {ratio:.1f}:1, hard to read below 4.5:1")
  for token in ("text-dim", "amber", "red"):
    if (ratio := contrast(colours[token], colours["gauge-face"])) < 3:
      warnings.append(f"{where}: {token} on gauge-face is {ratio:.1f}:1, hard to see below 3:1")
  # colour-blind people tell up from down by lightness, not hue
  if contrast(colours["green"], colours["red"]) < 1.25:
    warnings.append(f"{where}: up and down differ mostly in hue; colour-blind safe colours help here")


def image_type(data: bytes) -> str | None:
  # what the bytes are, not what the name says: png, jpeg or webp only (no svg: it can hold script)
  if data.startswith(b"\x89PNG\r\n\x1a\n"):
    return "image/png"
  if data.startswith(b"\xff\xd8\xff"):
    return "image/jpeg"
  if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
    return "image/webp"
  return None


EXTENSION = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def parse(raw: Any, *, builtin: bool = False) -> dict:
  # a theme file as the ui uses it: every token for each mode, colour-blind up / down filled in, warnings listed
  if not isinstance(raw, dict):
    raise ThemeError("expected a json object")
  version = raw.get("nfiforgeTheme")
  if not isinstance(version, int) or isinstance(version, bool) or version < 1:
    raise ThemeError('missing "nfiforgeTheme": 1')
  if version > FORMAT:
    raise ThemeError(f"made for a newer NFIForge (theme format {version}, this one reads {FORMAT})")
  theme_id = raw.get("id")
  if not isinstance(theme_id, str) or not ID.fullmatch(theme_id):
    raise ThemeError("id: lowercase letters, digits and dashes, up to 40")
  if theme_id.startswith(BUILTIN_PREFIX) != builtin:
    raise ThemeError(f'id: "{BUILTIN_PREFIX}" is kept for the built-in themes')
  warnings: list[str] = []
  out: dict[str, Any] = {"id": theme_id, "builtin": builtin}
  for key, limit in TEXT.items():
    value = raw.get(key, "")
    # printable only: half of an emoji (a lone surrogate) can't be sent as json, which would break the whole list
    if not isinstance(value, str) or len(value) > limit or not value.isprintable():
      raise ThemeError(f"{key}: one line of text up to {limit} characters")
    out[key] = value.strip() or (theme_id if key == "name" else "")
  for key in raw.keys() - {"nfiforgeTheme", "id", "modes", "colorBlind", "radius", "backgroundShade", *TEXT}:
    warnings.append(f"unknown key {key!r} skipped")
  radius = raw.get("radius")
  if radius is not None and (not isinstance(radius, int) or isinstance(radius, bool) or not 0 <= radius <= 16):
    raise ThemeError("radius: whole pixels from 0 to 16")
  out["radius"] = radius
  # how much of the page colour lies over a background image, so text on it stays readable
  shade = raw.get("backgroundShade")
  if shade is not None and (not isinstance(shade, int | float) or isinstance(shade, bool) or not 0.5 <= shade <= 1):
    raise ThemeError("backgroundShade: a number from 0.5 to 1")
  out["backgroundShade"] = shade
  modes = raw.get("modes")
  if not isinstance(modes, dict) or not modes.keys() & set(MODES):
    raise ThemeError('modes: needs "dark", "light" or both')
  blind = raw.get("colorBlind")
  blind = {} if blind is None else blind
  if not isinstance(blind, dict):
    raise ThemeError("colorBlind: expected an object")
  out["modes"], out["colorBlind"] = {}, {}
  for key in modes.keys() - set(MODES):
    warnings.append(f"modes: unknown mode {key!r} skipped")
  for mode in MODES:
    if mode not in modes:
      continue
    given = _tokens(f"modes.{mode}", modes[mode], TOKENS, warnings)
    if missing := [token for token in BASE if token not in given]:
      raise ThemeError(f"modes.{mode}: missing {', '.join(missing)}")
    colours = _fill(given)
    found: list[str] = []
    _check(mode, colours, found, strict=True)
    # colour-blind up / down: the theme's own, else the built-in blue / orange for this mode; glows and dims
    # not given are worked out again from the new up / down
    own = _tokens(f"colorBlind.{mode}", blind.get(mode, {}), UP_DOWN, warnings)
    fallback = BUILTINS_RAW[f"{BUILTIN_PREFIX}{mode}"]["colorBlind"][mode]
    own = own or {"green": fallback["green"], "red": fallback["red"]}
    if missing := [token for token in ("green", "red") if token not in own]:
      raise ThemeError(f"colorBlind.{mode}: missing {', '.join(missing)}")
    swapped = _fill({token: value for token, value in colours.items() if token not in UP_DOWN} | own)
    # the colour-blind pass runs every check again: keep only what the new up / down change
    blind_found: list[str] = []
    _check(f"{mode} colour-blind", swapped, blind_found, strict=False)
    seen = {warning.split(": ", 1)[1] for warning in found}
    warnings += found + [warning for warning in blind_found if warning.split(": ", 1)[1] not in seen]
    out["modes"][mode] = colours
    out["colorBlind"][mode] = {token: swapped[token] for token in UP_DOWN}
  for key in blind.keys() - set(MODES):
    warnings.append(f"colorBlind: unknown mode {key!r} skipped")
  out["warnings"] = warnings
  out["images"] = {}
  return out


def export(theme: dict) -> dict:
  # a parsed theme back as a file someone else can import
  return {
    "nfiforgeTheme": FORMAT,
    "id": theme["id"],
    **{key: theme[key] for key in TEXT if theme[key]},
    "modes": theme["modes"],
    "colorBlind": theme["colorBlind"],
    **({"radius": theme["radius"]} if theme["radius"] is not None else {}),
    **({"backgroundShade": theme["backgroundShade"]} if theme["backgroundShade"] is not None else {}),
  }


def _unzip(text: Any) -> tuple[Any, dict[str, tuple[bytes, str]]]:
  # a theme folder sent as a zip: theme.json and the slot images, wherever they sit in it; anything else ignored
  try:
    archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(text, validate=True)))
  except (binascii.Error, TypeError, ValueError, NotImplementedError, zipfile.BadZipFile) as e:
    raise ThemeError("not a zip file") from e
  entries = [info for info in archive.infolist() if not info.is_dir()]
  if len(entries) > 20:
    raise ThemeError("zip: more than 20 files")
  found: dict[str, zipfile.ZipInfo] = {}
  for info in entries:
    name = info.filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name and not name.startswith(".") and "__macosx" not in info.filename.lower():
      found.setdefault(name, info)

  def read(name: str, limit: int) -> bytes:
    info = found[name]
    if info.file_size > limit:
      raise ThemeError(f"{name}: bigger than {limit // 1024} KB")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
      raise ThemeError(f"{name}: packed in a way NFIForge doesn't read, use a normal zip")
    try:
      with archive.open(info) as source:
        data = source.read(limit + 1)
    except (RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, OSError) as e:
      raise ThemeError(f"{name}: can't be read from the zip") from e
    if len(data) > limit:
      raise ThemeError(f"{name}: bigger than {limit // 1024} KB")
    return data

  if "theme.json" not in found:
    raise ThemeError("zip: no theme.json")
  packed = read("theme.json", MAX_BYTES)
  try:
    raw = json.loads(packed)
  except (ValueError, RecursionError) as e:
    raise ThemeError("theme.json: not valid json") from e
  images = {}
  for slot in IMAGE_SLOTS:
    names = sorted(name for name in found if Path(name).stem == slot and Path(name).suffix in IMAGE_SUFFIXES)
    if names:
      data = read(names[0], IMAGE_BYTES)
      if not (kind := image_type(data)):
        raise ThemeError(f"{names[0]}: not a PNG, JPG or WebP image")
      images[slot] = (data, kind)
  return raw, images


def _id_in(path: Path) -> str | None:
  # the id a theme file or folder gives, None when it can't be read
  file = path / "theme.json" if path.is_dir() else path
  try:
    raw = json.loads(file.read_bytes()) if file.stat().st_size <= MAX_BYTES else None
  except (OSError, ValueError, RecursionError):
    return None
  return raw["id"] if isinstance(raw, dict) and isinstance(raw.get("id"), str) else None


class Themes:
  def __init__(self, data_dir: str | Path) -> None:
    self.folder = Path(data_dir) / "themes"

  def _images(self, theme: dict, folder: Path) -> None:
    # a folder theme's images: one file per slot, checked to be a real image under the size cap
    for slot in IMAGE_SLOTS:
      # any case: Logo.PNG is the logo too
      named = (path for path in folder.iterdir() if path.stem.lower() == slot)
      files = sorted(path for path in named if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
      if not files:
        continue
      if len(files) > 1:
        theme["warnings"].append(f"{slot}: more than one file, using {files[0].name}")
      path = files[0]
      size = path.stat().st_size
      with path.open("rb") as source:
        head = source.read(12)
      if size > IMAGE_BYTES:
        theme["warnings"].append(f"{path.name}: bigger than {IMAGE_BYTES // 1024} KB, not used")
      elif not image_type(head):
        theme["warnings"].append(f"{path.name}: not a PNG, JPG or WebP image, not used")
      else:
        theme["images"][slot] = f"/api/themes/{theme['id']}/{slot}?v={int(path.stat().st_mtime)}"
        theme["imageFiles"][slot] = path.name

  def load(self) -> tuple[list[dict], list[dict]]:
    # built-ins, then the folder's <id>.json files and <id>/ folders by name; a broken one is skipped and listed
    themes, problems = list(BUILTINS), []
    taken = {theme["id"] for theme in themes}
    entries = sorted(self.folder.iterdir()) if self.folder.is_dir() else []
    for entry in entries:
      folder = entry.is_dir()
      path = entry / "theme.json" if folder else entry
      if entry.name.startswith(".") or (folder and not path.is_file()) or (not folder and entry.suffix != ".json"):
        continue
      label = f"{entry.name}/" if folder else entry.name
      try:
        if not label.isprintable():
          raise ThemeError("rename it: the name has characters that can't be shown")
        if path.stat().st_size > MAX_BYTES:
          raise ThemeError(f"bigger than {MAX_BYTES // 1024} KB")
        theme = parse(json.loads(path.read_bytes()))
        if theme["id"] in taken:
          raise ThemeError(f"id {theme['id']!r} is already used by another theme")
        theme |= {"file": label, "imageFiles": {}}
        if folder:
          self._images(theme, entry)
      except (OSError, ValueError, RecursionError) as e:  # every ThemeError is a ValueError
        problems.append({"file": label.encode("utf-8", "backslashreplace").decode(), "reason": str(e)})
        continue
      taken.add(theme["id"])
      themes.append(theme)
    return themes, problems

  def find(self, theme_id: str) -> dict | None:
    return next((theme for theme in self.load()[0] if theme["id"] == theme_id), None)

  def add(self, raw: Any) -> dict:
    # an imported theme (json, or {"zip": base64} for a folder with images): checked, then saved as the
    # folder <id>/; a theme of the same id that came from here is replaced, and the reply says so. a zip replaces
    # its pictures too, colours alone leave them as they are
    images: dict[str, tuple[bytes, str]] = {}
    zipped = isinstance(raw, dict) and raw.keys() == {"zip"}
    if zipped:
      raw, images = _unzip(raw["zip"])
    theme = parse(raw)
    theme_id = theme["id"]
    mine = (f"{theme_id}.json", f"{theme_id}/")
    if any(other["id"] == theme_id and other.get("file") not in mine for other in self.load()[0]):
      raise ThemeError(f"id {theme_id!r} is already used by another theme")
    # <id>/ and <id>.json are replaced only when they hold this same id; anything else there (another theme
    # put in by hand under this name, a file that can't be read) stays and the import is refused
    replaced = False
    for name in mine:
      path = self.folder / name.rstrip("/")
      if not path.exists():
        continue
      if (held := _id_in(path)) != theme_id:
        what = f"the theme {held!r}" if held else "something that isn't a theme file"
        raise ThemeError(f"themes/{name} holds {what}: rename or remove it first")
      replaced = True
    if replaced and not zipped:
      images = {slot: picture for slot in IMAGE_SLOTS if (picture := self.image(theme_id, slot))}
    self.folder.mkdir(parents=True, exist_ok=True)
    temp = self.folder / f".{theme_id}.new"
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir()
    (temp / "theme.json").write_text(json.dumps(export(theme), indent=2) + "\n", encoding="utf-8")
    for slot, (data, kind) in images.items():
      (temp / f"{slot}.{EXTENSION[kind]}").write_bytes(data)
    shutil.rmtree(self.folder / theme_id, ignore_errors=True)
    (self.folder / f"{theme_id}.json").unlink(missing_ok=True)
    temp.rename(self.folder / theme_id)
    return (self.find(theme_id) or theme) | {"replaced": replaced}

  def image(self, theme_id: str, slot: str) -> tuple[bytes, str] | None:
    theme = self.find(theme_id) if slot in IMAGE_SLOTS else None
    if not theme or slot not in theme.get("imageFiles", {}):
      return None
    data = (self.folder / theme["file"] / theme["imageFiles"][slot]).read_bytes()[: IMAGE_BYTES + 1]
    kind = image_type(data)
    return (data, kind) if kind and len(data) <= IMAGE_BYTES else None

  def download(self, theme_id: str) -> tuple[str, bytes] | None:
    # a theme as a zip of its folder, ready to edit and import; a built-in gets an id of its own
    theme = self.find(theme_id)
    if theme is None:
      return None
    data = export(theme)
    if theme["builtin"]:
      data["id"] = "my-" + theme_id.removeprefix(BUILTIN_PREFIX)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
      archive.writestr(f"{data['id']}/theme.json", json.dumps(data, indent=2) + "\n")
      for slot in theme.get("imageFiles", {}):
        if image := self.image(theme_id, slot):
          archive.writestr(f"{data['id']}/{slot}.{EXTENSION[image[1]]}", image[0])
    return f"{data['id']}.zip", buffer.getvalue()

  def remove(self, theme_id: str) -> bool:
    theme = self.find(theme_id)
    if theme is None or theme["builtin"]:
      return False
    path = self.folder / theme["file"].rstrip("/")
    if path.parent != self.folder:
      return False
    if path.is_dir():
      shutil.rmtree(path)
    else:
      path.unlink(missing_ok=True)
    return True


# nfiforge-dark is the look the ui has always had, every token given so nothing about it changes
BUILTINS_RAW: dict[str, dict] = {
  "nfiforge-dark": {
    "nfiforgeTheme": 1,
    "id": "nfiforge-dark",
    "name": "NFIForge Dark",
    "description": "The standard look",
    "modes": {
      "dark": {
        "void": "#0a0e13",
        "panel": "#12181f",
        "panel-raised": "#181f28",
        "panel-hover": "#1c2430",
        "line": "#242e3b",
        "line-bright": "#334155",
        "text": "#e4eaf1",
        "text-dim": "#8695a7",
        "text-faint": "#4e5a6b",
        "green": "#3ddc84",
        "green-glow": "#3ddc8433",
        "green-dim": "#1a3d2c",
        "amber": "#f0a83c",
        "amber-glow": "#f0a83c2e",
        "amber-dim": "#3f2f18",
        "red": "#f0566a",
        "red-glow": "#f0566a2e",
        "red-dim": "#3f1c24",
        "brand-a": "#8b5cf6",
        "brand-b": "#3ea1ff",
        "brand-glow": "#8b5cf655",
        "gauge-face": "#151b22",
        "gauge-edge": "#020304",
        "gauge-rim": "#fbfcfd",
        "gauge-ink": "#f2f4f7",
        "gauge-needle": "#f0566a",
      },
    },
    "colorBlind": {
      "dark": {
        "green": "#5ec8f0",
        "green-glow": "#5ec8f033",
        "green-dim": "#17394a",
        "red": "#f2703f",
        "red-glow": "#f2703f2e",
        "red-dim": "#40231a",
      },
    },
  },
  "nfiforge-light": {
    "nfiforgeTheme": 1,
    "id": "nfiforge-light",
    "name": "NFIForge Light",
    "description": "Light panels for bright rooms",
    "modes": {
      "light": {
        "void": "#eef1f5",
        "panel": "#ffffff",
        "panel-raised": "#f5f7fa",
        "panel-hover": "#edf1f6",
        "line": "#dde3ea",
        "line-bright": "#c3ccd7",
        "text": "#17202b",
        "text-dim": "#566476",
        "text-faint": "#8a96a6",
        "green": "#0f9150",
        "red": "#a3172b",
        "amber": "#9a5b00",
        "brand-a": "#6d3fd6",
        "brand-b": "#1667c4",
      },
    },
    "colorBlind": {"light": {"green": "#2a8bc9", "red": "#9c3d0c"}},
  },
  "nfiforge-contrast": {
    "nfiforgeTheme": 1,
    "id": "nfiforge-contrast",
    "name": "NFIForge High Contrast",
    "description": "Brighter text and borders, dark or light",
    "modes": {
      "dark": {
        "void": "#000000",
        "panel": "#0b0d10",
        "line": "#5b6573",
        "line-bright": "#8a95a3",
        "text": "#ffffff",
        "text-dim": "#c9d1db",
        "text-faint": "#9aa5b2",
        "green": "#4dffa0",
        "red": "#ff7a8a",
        "amber": "#ffc85a",
        "brand-a": "#b99bff",
        "brand-b": "#7cc4ff",
      },
      "light": {
        "void": "#ffffff",
        "panel": "#ffffff",
        "panel-raised": "#f3f5f8",
        "panel-hover": "#e9edf2",
        "line": "#6b7684",
        "line-bright": "#3d4652",
        "text": "#000000",
        "text-dim": "#2f3945",
        "text-faint": "#545f6c",
        "green": "#0b7a3e",
        "red": "#7a0012",
        "amber": "#6b3d00",
        "brand-a": "#4b1fb0",
        "brand-b": "#0047a3",
      },
    },
    "colorBlind": {
      "dark": {"green": "#7fd8ff", "red": "#ff9a5c"},
      "light": {"green": "#0f6fa8", "red": "#7f2a00"},
    },
  },
}
BUILTINS = [parse(raw, builtin=True) for raw in BUILTINS_RAW.values()]

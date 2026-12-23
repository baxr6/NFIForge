# colour themes: json files of hex colours for the ui's css variables, never css, script or urls.
# built-ins live here; admins add their own as data_dir/themes/*.json (a file or the settings page's import)

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

FORMAT = 1  # the "nfiforgeTheme" number this release reads; bump only when old files would mean something else
MAX_BYTES = 32 * 1024
BUILTIN_PREFIX = "nfiforge-"
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
HEX_ALPHA = re.compile(r"^#[0-9a-fA-F]{8}$")
MODES = ("dark", "light")
TEXT = {"name": 40, "author": 60, "license": 40, "description": 200}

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
  if not isinstance(value, str) or not (HEX.match(value) or (token.endswith("-glow") and HEX_ALPHA.match(value))):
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
  for token in ("amber", "text-dim"):
    if (ratio := contrast(colours[token], colours["panel"])) < 3:
      warnings.append(f"{where}: {token} on panel is {ratio:.1f}:1, hard to read below 3:1")
  # colour-blind people tell up from down by lightness, not hue
  if contrast(colours["green"], colours["red"]) < 1.25:
    warnings.append(f"{where}: up and down differ mostly in hue; colour-blind safe colours help here")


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
  if not isinstance(theme_id, str) or not ID.match(theme_id):
    raise ThemeError("id: lowercase letters, digits and dashes, up to 40")
  if theme_id.startswith(BUILTIN_PREFIX) != builtin:
    raise ThemeError(f'id: "{BUILTIN_PREFIX}" is kept for the built-in themes')
  warnings: list[str] = []
  out: dict[str, Any] = {"id": theme_id, "builtin": builtin}
  for key, limit in TEXT.items():
    value = raw.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
      raise ThemeError(f"{key}: text up to {limit} characters")
    out[key] = value.strip() or (theme_id if key == "name" else "")
  for key in raw.keys() - {"nfiforgeTheme", "id", "modes", "colorBlind", "radius", *TEXT}:
    warnings.append(f"unknown key {key!r} skipped")
  radius = raw.get("radius")
  if radius is not None and (not isinstance(radius, int) or isinstance(radius, bool) or not 0 <= radius <= 16):
    raise ThemeError("radius: whole pixels from 0 to 16")
  out["radius"] = radius
  modes = raw.get("modes")
  if not isinstance(modes, dict) or not modes.keys() & set(MODES):
    raise ThemeError('modes: needs "dark", "light" or both')
  blind = raw.get("colorBlind") or {}
  if not isinstance(blind, dict):
    raise ThemeError("colorBlind: expected an object")
  out["modes"], out["colorBlind"] = {}, {}
  for mode in MODES:
    if mode not in modes:
      continue
    given = _tokens(f"modes.{mode}", modes[mode], TOKENS, warnings)
    if missing := [token for token in BASE if token not in given]:
      raise ThemeError(f"modes.{mode}: missing {', '.join(missing)}")
    colours = _fill(given)
    _check(mode, colours, warnings, strict=True)
    # colour-blind up / down: the theme's own, else the built-in blue / orange for this mode; glows and dims
    # not given are worked out again from the new up / down
    own = _tokens(f"colorBlind.{mode}", blind.get(mode, {}), UP_DOWN, warnings)
    fallback = BUILTINS_RAW[f"{BUILTIN_PREFIX}{mode}"]["colorBlind"][mode]
    own = own or {"green": fallback["green"], "red": fallback["red"]}
    if missing := [token for token in ("green", "red") if token not in own]:
      raise ThemeError(f"colorBlind.{mode}: missing {', '.join(missing)}")
    swapped = _fill({token: colours[token] for token in BASE} | own)
    _check(f"{mode} colour-blind", swapped, warnings, strict=False)
    out["modes"][mode] = colours
    out["colorBlind"][mode] = {token: swapped[token] for token in UP_DOWN}
  for key in blind.keys() - set(MODES):
    warnings.append(f"colorBlind: unknown mode {key!r} skipped")
  out["warnings"] = warnings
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
  }


class Themes:
  def __init__(self, data_dir: str | Path) -> None:
    self.folder = Path(data_dir) / "themes"

  def load(self) -> tuple[list[dict], list[dict]]:
    # built-ins, then the folder's files by name; a broken file is skipped and listed with why
    themes, problems = list(BUILTINS), []
    taken = {theme["id"] for theme in themes}
    for path in sorted(self.folder.glob("*.json")) if self.folder.is_dir() else []:
      try:
        if path.stat().st_size > MAX_BYTES:
          raise ThemeError(f"bigger than {MAX_BYTES // 1024} KB")
        theme = parse(json.loads(path.read_text(encoding="utf-8")))
        if theme["id"] in taken:
          raise ThemeError(f"id {theme['id']!r} is already used by another theme")
      except (OSError, UnicodeDecodeError, json.JSONDecodeError, ThemeError) as e:
        problems.append({"file": path.name, "reason": str(e)})
        continue
      taken.add(theme["id"])
      themes.append(theme | {"file": path.name})
    return themes, problems

  def add(self, raw: Any) -> dict:
    # an imported theme: checked, then saved as <id>.json (a theme of the same id is replaced)
    theme = parse(raw)
    themes, _ = self.load()
    if any(other["id"] == theme["id"] and other.get("file") != f"{theme['id']}.json" for other in themes):
      raise ThemeError(f"id {theme['id']!r} is already used by another theme")
    self.folder.mkdir(parents=True, exist_ok=True)
    path = self.folder / f"{theme['id']}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(export(theme), indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
    return theme | {"file": path.name}

  def remove(self, theme_id: str) -> bool:
    themes, _ = self.load()
    theme = next((theme for theme in themes if theme["id"] == theme_id and not theme["builtin"]), None)
    if theme is None:
      return False
    (self.folder / theme["file"]).unlink(missing_ok=True)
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

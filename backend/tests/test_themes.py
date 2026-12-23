import json

import httpx
import pytest
from nfiforge import themes
from nfiforge.settings import Settings
from pydantic import ValidationError
from test_access import _cfg
from test_phase0 import _signin

DARK = {
  "void": "#0b0f14", "panel": "#121821", "text": "#e6edf3", "green": "#3fb950",
  "red": "#f85149", "amber": "#d29922", "brand-a": "#58a6ff", "brand-b": "#bc8cff",
}  # fmt: skip


def _theme(**over):
  return {"nfiforgeTheme": 1, "id": "solar-night", "name": "Solar Night", "modes": {"dark": dict(DARK)}, **over}


def test_builtins_are_complete_and_clean():
  ids = [theme["id"] for theme in themes.BUILTINS]
  assert ids == ["nfiforge-dark", "nfiforge-light", "nfiforge-contrast"]
  for theme in themes.BUILTINS:
    assert theme["warnings"] == [] and theme["builtin"]
    for mode, colours in theme["modes"].items():
      assert set(colours) == set(themes.TOKENS)
      assert set(theme["colorBlind"][mode]) == set(themes.UP_DOWN)
  # the dark built-in is exactly the look theme.css has always had
  css = (themes.Path(__file__).parents[2] / "frontend/src/styles/theme.css").read_text()
  for token, value in themes.BUILTINS[0]["modes"]["dark"].items():
    assert f"--{token}: {value};" in css, token


def test_parse_fills_derived_tokens():
  theme = themes.parse(_theme(modes={"dark": {**DARK, "text": "#E6EDF3"}, "light": None}) | {"modes": {"dark": DARK}})
  dark = theme["modes"]["dark"]
  assert set(dark) == set(themes.TOKENS) and dark["green-glow"] == "#3fb95033"
  assert dark["line"] == themes._mix("#121821", "#e6edf3", 0.1)
  # no colour-blind colours given: the built-in blue / orange, glows worked out from them
  assert theme["colorBlind"]["dark"]["green"] == "#5ec8f0" and theme["colorBlind"]["dark"]["green-glow"] == "#5ec8f033"
  short = themes.parse(_theme(modes={"dark": {**DARK, "panel": "#123"}}))
  assert short["modes"]["dark"]["panel"] == "#112233"


@pytest.mark.parametrize(
  "value",
  [
    "url(https://x.test/a.png)",
    "#fff; background: url(//x.test)",
    "var(--text)",
    "@import 'x'",
    "#\\66 ff",
    "red",
    "#12345",
    "#1234567",
    "#11223344",  # alpha only for glows
    "#ggg",
    12,
    None,
  ],
)
def test_only_hex_colours(value):
  with pytest.raises(themes.ThemeError, match="expected a colour"):
    themes.parse(_theme(modes={"dark": {**DARK, "panel": value}}))


def test_glow_may_have_alpha():
  theme = themes.parse(_theme(modes={"dark": {**DARK, "green-glow": "#3FB95040"}}))
  assert theme["modes"]["dark"]["green-glow"] == "#3fb95040"


@pytest.mark.parametrize(
  ("over", "message"),
  [
    ({"nfiforgeTheme": 2}, "newer NFIForge"),
    ({"nfiforgeTheme": "1"}, "nfiforgeTheme"),
    ({"nfiforgeTheme": True}, "nfiforgeTheme"),
    ({"id": "Solar Night"}, "id:"),
    ({"id": "../x"}, "id:"),
    ({"id": "nfiforge-dark"}, "kept for the built-in"),
    ({"name": "x" * 41}, "name:"),
    ({"description": ["x"]}, "description:"),
    ({"radius": 17}, "radius"),
    ({"radius": 2.5}, "radius"),
    ({"modes": {}}, "modes:"),
    ({"modes": {"dim": DARK}}, "modes:"),
    ({"modes": {"dark": {"void": "#000000"}}}, "missing panel"),
    ({"modes": {"dark": {**DARK, "text": "#202830"}}}, "text on panel"),
    ({"modes": {"dark": {**DARK, "red": "#301015"}}}, "red on panel"),
    ({"colorBlind": {"dark": {"green": "#5ec8f0"}}}, "missing red"),
  ],
)
def test_refused(over, message):
  with pytest.raises(themes.ThemeError, match=message):
    themes.parse(_theme(**over))


def test_warnings_not_refusals():
  theme = themes.parse(_theme(extra=1, modes={"dark": {**DARK, "shadow": "#000000"}}, colorBlind={"dim": {}}))
  text = " | ".join(theme["warnings"])
  assert "unknown key 'extra'" in text and "unknown colour 'shadow'" in text and "unknown mode 'dim'" in text
  # up and down with the same lightness: shown, not refused (colour-blind safe colours are the fix)
  same = themes.parse(_theme(modes={"dark": {**DARK, "green": "#3aa0ff", "red": "#ff5c7a"}}))
  assert any("differ mostly in hue" in warning for warning in same["warnings"])


def test_folder_add_remove_and_problems(tmp_path):
  store = themes.Themes(tmp_path)
  assert [t["id"] for t in store.load()[0]] == [t["id"] for t in themes.BUILTINS]
  added = store.add(_theme())
  assert added["file"] == "solar-night.json"
  saved = json.loads((tmp_path / "themes/solar-night.json").read_text())
  assert saved["nfiforgeTheme"] == 1 and set(saved["modes"]["dark"]) == set(themes.TOKENS)
  assert themes.parse(saved)["modes"] == added["modes"]  # an export imports back the same
  store.add(_theme(name="Solar Night 2"))  # same id from the same file: replaced
  (tmp_path / "themes/broken.json").write_text("{nope")
  (tmp_path / "themes/zcopy.json").write_text(json.dumps(_theme()))  # files load by name: solar-night.json first
  (tmp_path / "themes/big.json").write_text(" " * (themes.MAX_BYTES + 1))
  found, problems = store.load()
  assert [t["name"] for t in found if not t["builtin"]] == ["Solar Night 2"]
  reasons = {problem["file"]: problem["reason"] for problem in problems}
  assert set(reasons) == {"broken.json", "zcopy.json", "big.json"} and "already used" in reasons["zcopy.json"]
  # an import can't take an id another file already has; a dropped-in file of the same id is replaced only by name
  (tmp_path / "themes/zcopy.json").unlink()
  (tmp_path / "themes/mine.json").write_text(json.dumps(_theme(id="other")))
  with pytest.raises(themes.ThemeError, match="already used"):
    store.add(_theme(id="other"))
  assert not store.remove("nfiforge-dark") and not store.remove("nope")
  assert store.remove("solar-night") and not (tmp_path / "themes/solar-night.json").exists()


def test_settings_fields():
  assert Settings().theme == "nfiforge-dark" and Settings().mode == "dark"
  assert Settings(theme="solar-night", mode="system").mode == "system"
  for bad in ({"theme": "../x"}, {"theme": "A"}, {"mode": "dim"}):
    with pytest.raises(ValidationError):
      Settings(**bad)


async def test_theme_routes(tmp_path):
  from nfiforge.app import create_app

  cfg = _cfg("http://127.0.0.1:1", tmp_path)
  cfg.bots.clear()
  app = create_app(cfg)
  transport = httpx.ASGITransport(app=app)
  async with (
    app.router.lifespan_context(app),
    httpx.AsyncClient(transport=transport, base_url="http://t") as admin,
    httpx.AsyncClient(transport=transport, base_url="http://t") as viewer,
    httpx.AsyncClient(transport=transport, base_url="http://t") as nobody,
  ):
    await _signin(app, admin)
    await _signin(app, viewer, role="viewer")
    assert (await nobody.get("/api/themes")).status_code == 401
    assert (await viewer.post("/api/manage/themes", json=_theme())).status_code == 403
    listed = (await viewer.get("/api/themes")).json()
    assert [t["id"] for t in listed["themes"]] == [t["id"] for t in themes.BUILTINS] and listed["problems"] == []

    bad = await admin.post("/api/manage/themes", json=_theme(modes={"dark": {**DARK, "panel": "url(x)"}}))
    assert bad.status_code == 422 and "expected a colour" in bad.json()["detail"]
    junk = await admin.post("/api/manage/themes", content=b"{", headers={"content-type": "application/json"})
    assert junk.status_code == 422
    big = await admin.post(
      "/api/manage/themes", content=b" " * (themes.MAX_BYTES + 1), headers={"content-type": "application/json"}
    )
    assert big.status_code == 413
    ok = await admin.post("/api/manage/themes", json=_theme())
    assert ok.status_code == 200 and ok.json()["id"] == "solar-night"
    assert "solar-night" in [t["id"] for t in (await viewer.get("/api/themes")).json()["themes"]]

    assert (await viewer.delete("/api/manage/themes/solar-night")).status_code == 403
    assert (await admin.delete("/api/manage/themes/nfiforge-dark")).status_code == 404
    assert (await admin.delete("/api/manage/themes/solar-night")).status_code == 200
    actions = [(e["action"], e["target"]) for e in app.state.db.audit()]
    assert ("add theme", "solar-night") in actions and ("remove theme", "solar-night") in actions

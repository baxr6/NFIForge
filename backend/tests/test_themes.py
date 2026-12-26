import base64
import io
import json
import os
import zipfile
from pathlib import Path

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
  assert dark["gauge-ink"] == dark["text"] and dark["gauge-edge"] == dark["void"]
  assert dark["gauge-needle"] == dark["red"]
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
    "#123\n",  # a line break at the end isn't part of a colour
    "#112233\n",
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
    ({"id": "x\n"}, "id:"),
    ({"id": "nfiforge-dark"}, "kept for the built-in"),
    ({"name": "x" * 41}, "name:"),
    ({"description": ["x"]}, "description:"),
    ({"description": "two\nlines"}, "description:"),
    ({"name": "half an emoji \ud83d"}, "name:"),  # can't be sent as json: would break the whole list
    ({"radius": 17}, "radius"),
    ({"radius": 2.5}, "radius"),
    ({"backgroundShade": 0.3}, "backgroundShade"),
    ({"backgroundShade": True}, "backgroundShade"),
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


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 64
WEBP = b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def _zip(files: dict[str, bytes], prefix: str = "solar-night/") -> dict:
  buffer = io.BytesIO()
  with zipfile.ZipFile(buffer, "w") as archive:
    for name, data in files.items():
      archive.writestr(prefix + name, data)
  return {"zip": base64.b64encode(buffer.getvalue()).decode()}


def test_image_types():
  assert themes.image_type(PNG) == "image/png" and themes.image_type(JPG) == "image/jpeg"
  assert themes.image_type(WEBP) == "image/webp"
  assert themes.image_type(SVG) is None and themes.image_type(b"GIF89a") is None and themes.image_type(b"") is None


def test_folder_add_remove_and_problems(tmp_path):
  store = themes.Themes(tmp_path)
  assert [t["id"] for t in store.load()[0]] == [t["id"] for t in themes.BUILTINS]
  added = store.add(_theme())
  assert added["file"] == "solar-night/" and added["images"] == {}
  saved = json.loads((tmp_path / "themes/solar-night/theme.json").read_text())
  assert saved["nfiforgeTheme"] == 1 and set(saved["modes"]["dark"]) == set(themes.TOKENS)
  assert themes.parse(saved)["modes"] == added["modes"]  # an export imports back the same
  # a dropped-in <id>.json of the same id is replaced by an import, never left beside it
  (tmp_path / "themes/solar-night.json").write_text(json.dumps(_theme(name="Old")))
  store.add(_theme(name="Solar Night 2"))
  assert not (tmp_path / "themes/solar-night.json").exists()
  (tmp_path / "themes/broken.json").write_text("{nope")
  (tmp_path / "themes/zcopy.json").write_text(json.dumps(_theme()))  # entries load by name: solar-night/ first
  (tmp_path / "themes/big.json").write_text(" " * (themes.MAX_BYTES + 1))
  (tmp_path / "themes/notes.txt").write_text("ignored")
  (tmp_path / "themes/empty").mkdir()
  found, problems = store.load()
  assert [t["name"] for t in found if not t["builtin"]] == ["Solar Night 2"]
  reasons = {problem["file"]: problem["reason"] for problem in problems}
  assert set(reasons) == {"broken.json", "zcopy.json", "big.json"} and "already used" in reasons["zcopy.json"]
  (tmp_path / "themes/zcopy.json").unlink()
  (tmp_path / "themes/mine.json").write_text(json.dumps(_theme(id="other")))
  with pytest.raises(themes.ThemeError, match="already used"):
    store.add(_theme(id="other"))  # another file's id
  assert not store.remove("nfiforge-dark") and not store.remove("nope")
  assert store.remove("solar-night") and not (tmp_path / "themes/solar-night").exists()
  assert store.remove("other") and not (tmp_path / "themes/mine.json").exists()


def test_gauge_colours_that_are_hard_to_read_warn():
  # gauges take the theme, zones included: unreadable ones are flagged, not refused
  theme = themes.parse(_theme(modes={"dark": {**DARK, "gauge-face": "#f0f0f0", "gauge-ink": "#ffffff"}}))
  assert any("gauge-ink on gauge-face" in warning for warning in theme["warnings"])
  assert any("red on gauge-face" in warning for warning in theme["warnings"])
  links = themes.parse(_theme(modes={"dark": {**DARK, "brand-b": "#202a36"}}))
  assert any("brand-b on panel" in warning for warning in links["warnings"])


def test_example_theme_in_docs_imports_clean(tmp_path):
  # the example linked from Help stays valid as the rules change
  example = Path(__file__).parents[2] / "docs/themes/paper.zip"
  added = themes.Themes(tmp_path).add({"zip": base64.b64encode(example.read_bytes()).decode()})
  assert added["id"] == "paper" and added["warnings"] == []
  assert set(added["images"]) == set(themes.IMAGE_SLOTS)


def test_zip_import_with_images(tmp_path):
  store = themes.Themes(tmp_path)
  theme = json.dumps(_theme(backgroundShade=0.8)).encode()
  files = {
    "theme.json": theme,
    "logo.png": PNG,
    "Background.JPG": JPG,
    "background-dark.png": PNG,
    "icon.webp": WEBP,
    "x.exe": b"MZ",
  }
  added = store.add(_zip(files))
  assert set(added["images"]) == set(themes.IMAGE_SLOTS) and added["backgroundShade"] == 0.8
  assert added["images"]["logo"].startswith("/api/themes/solar-night/logo?v=")
  folder = tmp_path / "themes/solar-night"
  names = sorted(path.name for path in folder.iterdir())
  assert names == ["background-dark.png", "background.jpg", "icon.webp", "logo.png", "theme.json"]
  assert store.image("solar-night", "logo") == (PNG, "image/png") and store.image("solar-night", "theme") is None
  assert store.image("solar-night", "background-dark") == (PNG, "image/png")
  assert store.image("nfiforge-dark", "logo") is None and store.image("nope", "logo") is None
  # download: the folder as a zip that imports back the same
  name, data = store.download("solar-night")
  assert name == "solar-night.zip"
  again = themes.Themes(tmp_path / "again").add({"zip": base64.b64encode(data).decode()})
  assert again["modes"] == added["modes"] and set(again["images"]) == set(added["images"])
  name, data = store.download("nfiforge-light")
  assert name == "my-light.zip" and "my-light/theme.json" in zipfile.ZipFile(io.BytesIO(data)).namelist()
  # a dropped-in folder: a fake image is skipped with a warning, the rest of the theme still works
  (folder / "logo.png").write_bytes(SVG)
  (folder / "icon.png").write_bytes(PNG)
  theme = store.find("solar-night")
  assert set(theme["images"]) == {"background", "background-dark", "icon"}
  text = " | ".join(theme["warnings"])
  assert "logo.png: not a PNG" in text and "icon: more than one file" in text
  (folder / "background.jpg").write_bytes(JPG + b"\0" * themes.IMAGE_BYTES)
  assert "background" not in store.find("solar-night")["images"]


@pytest.mark.parametrize(
  ("upload", "message"),
  [
    ({"zip": "not base64!"}, "not a zip"),
    ({"zip": base64.b64encode(b"plain text").decode()}, "not a zip"),
    (_zip({"logo.png": PNG}), "no theme.json"),
    (_zip({"theme.json": b"{nope"}), "not valid json"),
    (_zip({"theme.json": json.dumps(_theme()).encode(), "logo.png": SVG}), "logo.png: not a PNG"),
    (_zip({"theme.json": json.dumps(_theme()).encode(), "logo.svg": SVG, "background.png": JPG[:2]}), "background.png"),
    (_zip({"theme.json": json.dumps(_theme()).encode(), "icon.png": PNG + b"\0" * themes.IMAGE_BYTES}), "bigger than"),
    (_zip({f"f{n}.txt": b"x" for n in range(21)}), "more than 20"),
  ],
)
def test_zip_refused(tmp_path, upload, message):
  with pytest.raises(themes.ThemeError, match=message):
    themes.Themes(tmp_path).add(upload)
  assert not any((tmp_path / "themes").glob("solar-night*"))


def test_zip_names_cant_escape(tmp_path):
  # names are reduced to their last part, so "../" in a zip can't write outside the theme's folder
  upload = _zip({"theme.json": json.dumps(_theme()).encode(), "../../../logo.png": PNG}, prefix="")
  themes.Themes(tmp_path / "data").add(upload)
  assert (tmp_path / "data/themes/solar-night/logo.png").exists() and not (tmp_path / "logo.png").exists()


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
      "/api/manage/themes", content=b" " * (themes.UPLOAD_BYTES + 1), headers={"content-type": "application/json"}
    )
    assert big.status_code == 413

    async def chunks():  # no length given: refused once the cap is passed, not read to the end
      for _ in range(themes.UPLOAD_BYTES // 65536 + 2):
        yield b" " * 65536

    streamed = await admin.post("/api/manage/themes", content=chunks(), headers={"content-type": "application/json"})
    assert streamed.status_code == 413
    ok = await admin.post("/api/manage/themes", json=_theme())
    assert ok.status_code == 200 and ok.json()["id"] == "solar-night" and ok.json()["replaced"] is False
    assert "solar-night" in [t["id"] for t in (await viewer.get("/api/themes")).json()["themes"]]

    upload = _zip({"theme.json": json.dumps(_theme()).encode(), "logo.png": PNG})
    with_logo = await admin.post("/api/manage/themes", json=upload)
    assert with_logo.status_code == 200 and with_logo.json()["replaced"] is True
    logo = await viewer.get(with_logo.json()["images"]["logo"])
    assert logo.status_code == 200 and logo.content == PNG and logo.headers["content-type"] == "image/png"
    assert logo.headers["x-content-type-options"] == "nosniff"
    assert (await nobody.get("/api/themes/solar-night/logo")).status_code == 401
    assert (await viewer.get("/api/themes/solar-night/background")).status_code == 404
    assert (await viewer.get("/api/manage/themes/solar-night/download")).status_code == 403
    download = await admin.get("/api/manage/themes/solar-night/download")
    assert download.headers["content-type"] == "application/zip"
    assert "solar-night.zip" in download.headers["content-disposition"]
    assert (await admin.get("/api/manage/themes/nope/download")).status_code == 404

    assert (await viewer.delete("/api/manage/themes/solar-night")).status_code == 403
    assert (await admin.delete("/api/manage/themes/nfiforge-dark")).status_code == 404
    assert (await admin.delete("/api/manage/themes/solar-night")).status_code == 200
    actions = [(e["action"], e["target"]) for e in app.state.db.audit()]
    assert ("add theme", "solar-night") in actions and ("remove theme", "solar-night") in actions
    assert ("add theme", "solar-night (zip)") in actions


def test_colour_blind_check_uses_the_themes_own_colours():
  # the theme's own gauge face, not one worked out from the base colours: the colour-blind red is lost on it
  blind = {"dark": {"green": "#5ec8f0", "red": "#f2703f"}}
  theme = themes.parse(_theme(modes={"dark": {**DARK, "gauge-face": "#e06030"}}, colorBlind=blind))
  assert any(warning.startswith("dark colour-blind: red on gauge-face") for warning in theme["warnings"])
  # a check that up / down don't change is listed once, not again for colour-blind
  dim = themes.parse(_theme(modes={"dark": {**DARK, "amber": "#3a3000"}}))
  assert len([warning for warning in dim["warnings"] if "amber on panel" in warning]) == 1


def test_nothing_skipped_silently():
  theme = themes.parse(_theme(modes={"dark": dict(DARK), "auto": dict(DARK)}))
  assert "modes: unknown mode 'auto' skipped" in theme["warnings"]
  with pytest.raises(themes.ThemeError, match="colorBlind: expected an object"):
    themes.parse(_theme(colorBlind=[]))
  assert themes.parse(_theme(colorBlind=None))["colorBlind"]["dark"]["green"] == "#5ec8f0"


def test_picture_names_in_any_case(tmp_path):
  store = themes.Themes(tmp_path)
  (store.folder / "solar-night").mkdir(parents=True)
  (store.folder / "solar-night" / "theme.json").write_text(json.dumps(_theme()))
  (store.folder / "solar-night" / "Logo.PNG").write_bytes(PNG)
  assert set(store.find("solar-night")["images"]) == {"logo"}
  assert store.image("solar-night", "logo") == (PNG, "image/png")


def test_import_never_overwrites_another_theme(tmp_path):
  store = themes.Themes(tmp_path)
  # a folder put in by hand under one name holding a theme with another id
  (store.folder / "solar-night").mkdir(parents=True)
  (store.folder / "solar-night" / "theme.json").write_text(json.dumps(_theme(id="hand-made")))
  with pytest.raises(themes.ThemeError, match="themes/solar-night/ holds the theme 'hand-made'"):
    store.add(_theme())
  assert store.find("hand-made") is not None
  # a file of that name that isn't a working theme stays too
  (store.folder / "other.json").write_text("{ half edited")
  with pytest.raises(themes.ThemeError, match="other.json holds something that isn't a theme file"):
    store.add(_theme(id="other"))
  assert (store.folder / "other.json").read_text() == "{ half edited"
  # the same theme again is replaced, and says so
  assert store.add(_theme(id="mine"))["replaced"] is False
  again = store.add(_theme(id="mine", name="Mine 2"))
  assert again["replaced"] is True and again["name"] == "Mine 2"


def test_biggest_theme_fits_the_upload_cap():
  # every picture at the size limit (pictures don't compress) plus theme.json, sent as base64 json
  images = {f"{slot}.png": PNG[:8] + os.urandom(themes.IMAGE_BYTES - 8) for slot in themes.IMAGE_SLOTS}
  upload = _zip({"theme.json": json.dumps(_theme()).encode(), **images})
  assert len(json.dumps(upload)) <= themes.UPLOAD_BYTES


def test_damaged_zips_are_refused(tmp_path):
  good = base64.b64decode(_zip({"theme.json": json.dumps(_theme()).encode()}, prefix="")["zip"])
  squeezed = io.BytesIO()
  with zipfile.ZipFile(squeezed, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("theme.json", json.dumps(_theme()))
  damaged = bytearray(squeezed.getvalue())
  damaged[40:60] = b"\xff" * 20  # the packed bytes, after the 30 byte header and the name
  newer = bytearray(good)
  newer[newer.find(b"PK\x01\x02") + 6] = 200  # needs a zip version nobody reads
  other = io.BytesIO()
  with zipfile.ZipFile(other, "w", zipfile.ZIP_LZMA) as archive:
    archive.writestr("theme.json", json.dumps(_theme()))
  for data, message in ((damaged, "can't be read"), (newer, "not a zip"), (other.getvalue(), "use a normal zip")):
    with pytest.raises(themes.ThemeError, match=message):
      themes.Themes(tmp_path).add({"zip": base64.b64encode(data).decode()})


def test_odd_files_never_break_the_list(tmp_path):
  # whatever is dropped in the folder, the other themes still load and the odd file is listed with a reason
  store = themes.Themes(tmp_path)
  store.folder.mkdir()
  odd = {
    "colour.json": json.dumps(_theme(id="a", modes={"dark": {**DARK, "panel": "#123\n"}})),
    "deep.json": "[" * 30000,
    "number.json": '{"nfiforgeTheme": 1, "id": "b", "radius": ' + "9" * 5000 + "}",
    "text.json": json.dumps(_theme(id="c", name="\ud83d")),
  }
  for name, text in odd.items():
    (store.folder / name).write_text(text)
  (store.folder / os.fsdecode(b"bad\xff.json")).write_text(json.dumps(_theme(id="d")))
  (store.folder / "bom.json").write_bytes(b"\xef\xbb\xbf" + json.dumps(_theme(id="notepad")).encode())  # notepad
  found, problems = store.load()
  assert [theme["id"] for theme in found if not theme["builtin"]] == ["notepad"]
  assert {problem["file"] for problem in problems} == {*odd, "bad\\udcff.json"}
  json.dumps([found, problems], ensure_ascii=False).encode()  # as the answer is sent


def test_colours_alone_keep_the_pictures(tmp_path):
  store = themes.Themes(tmp_path)
  store.add(_zip({"theme.json": json.dumps(_theme()).encode(), "logo.png": PNG, "background.jpg": JPG}))
  edited = store.add(_theme(name="Edited"))
  assert edited["name"] == "Edited" and edited["replaced"] and set(edited["images"]) == {"logo", "background"}
  assert store.image("solar-night", "logo") == (PNG, "image/png")
  # a zip is the whole theme: pictures not in it are gone
  assert set(store.add(_zip({"theme.json": json.dumps(_theme()).encode(), "logo.png": PNG}))["images"]) == {"logo"}

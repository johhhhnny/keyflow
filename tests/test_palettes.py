"""Palette resolution: one paint layer, named `palette`, with `theme` as the legacy alias."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from keyflow.cli import main as cli_main
from keyflow.palettes import PALETTES, get_palette
from keyflow.schema import parse_deck, validate_deck
from keyflow.styles import STYLES


def _deck(**extra: object) -> dict:
    deck = {
        "title": "Palette", "style": "slate_dark",
        "scenes": [{
            "id": "s", "title": "s", "layout": "canvas", "show_title": False,
            "objects": [{"id": "h", "kind": "textbox", "step": 1, "text": "标题", "font_size": 58,
                         "align": "left", "geometry": {"x": 0.06, "y": 0.1, "width": 0.6, "height": 0.12}}],
        }],
    }
    deck.update(extra)
    return deck


def test_every_style_names_a_real_palette() -> None:
    for style in STYLES.values():
        assert style.palette in PALETTES, f"{style.id} points at unknown palette '{style.palette}'"


def test_palette_accepts_a_preset_name() -> None:
    spec = parse_deck(_deck(palette="paper_light"))
    assert spec.palette_id == "paper_light"
    assert spec.palette_overrides is None


def test_palette_object_carries_preset_and_overrides() -> None:
    spec = parse_deck(_deck(palette={"preset": "midnight_indigo", "accent_fill_hex": "#123456"}))
    assert spec.palette_id == "midnight_indigo"
    assert spec.palette_overrides == {"accent_fill_hex": "#123456"}


def test_style_supplies_the_palette_when_the_deck_names_none() -> None:
    spec = parse_deck(_deck(style="mckinsey"))
    assert spec.palette_id == STYLES["mckinsey"].palette


def test_explicit_palette_wins_over_the_style_default() -> None:
    spec = parse_deck(_deck(style="mckinsey", palette="paper_light"))
    assert spec.palette_id == "paper_light"


def test_theme_is_a_deprecated_alias_that_still_resolves() -> None:
    raw = _deck(theme="paper_light")
    spec = parse_deck(raw)
    assert spec.palette_id == "paper_light"

    result = validate_deck(raw)
    assert result.valid is True
    assert any("'theme' is deprecated" in warning for warning in result.warnings)


def test_unknown_palette_is_an_error() -> None:
    result = validate_deck(_deck(palette="no_such_palette"))
    assert result.valid is False
    assert any("unknown palette 'no_such_palette'" in error for error in result.errors)


def test_scene_can_name_its_own_palette(tmp_path: Path) -> None:
    deck = _deck()
    deck["scenes"] = [
        {**deck["scenes"][0], "id": "a"},
        {**deck["scenes"][0], "id": "b", "palette": "paper_light"},
    ]
    spec = parse_deck(deck)
    assert spec.scenes[0].palette_id is None
    assert spec.scenes[1].palette_id == "paper_light"

    source = tmp_path / "deck.json"
    source.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out.keyx"
    assert cli_main(["compile", "-i", str(source), "-o", str(out)]) == 0

    with zipfile.ZipFile(out) as bundle:
        payload = json.loads(bundle.read("main.json"))
    backgrounds = [slide.get("background") for slide in payload["slides"]]
    assert backgrounds[0] != backgrounds[1], "the second scene should paint with its own palette"


def test_palette_name_reaches_the_compiler(tmp_path: Path) -> None:
    source = tmp_path / "deck.json"
    source.write_text(json.dumps(_deck(palette="paper_light"), ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out.keyx"
    assert cli_main(["compile", "-i", str(source), "-o", str(out)]) == 0

    # paper_light is a pale surface; slate_dark is not. The background preset must follow.
    with zipfile.ZipFile(out) as bundle:
        presets = json.loads(bundle.read("presets.json"))
    light = get_palette("paper_light")
    first_stop = presets[0]["properties"]["gradient"]["stops"][0]["color"]["rgba"]
    assert round(first_stop["red"] * 255) == light.bg_rgb[0]
    assert round(first_stop["green"] * 255) == light.bg_rgb[1]
    assert round(first_stop["blue"] * 255) == light.bg_rgb[2]


def test_cli_lists_palettes_and_keeps_the_old_command(capsys) -> None:
    assert cli_main(["palettes"]) == 0
    first = capsys.readouterr().out
    assert "slate_dark" in first

    assert cli_main(["themes"]) == 0
    assert capsys.readouterr().out == first


@pytest.mark.parametrize("bad", [{"preset": 5}, {"preset": ""}])
def test_palette_object_needs_a_usable_preset(bad: dict) -> None:
    result = validate_deck(_deck(palette=bad))
    assert result.valid is False

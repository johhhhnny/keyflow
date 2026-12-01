"""Design-system tests: the style JSONs, their blueprints, and style conformance."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from keyflow.audit import audit_deck
from keyflow.compiler import compile_deck
from keyflow.schema import parse_deck, validate_deck
from keyflow.styles import STYLES, get_style, style_from_dict
from keyflow.palettes import PALETTES

PNG_8x4 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAECAIAAAA8r+mnAAAAGUlEQVR42mO8Y2PDAAMJNgvgbCYGHIB0CQDupAKY6FyRogAAAABJRU5ErkJggg=="
)


def _deck_from_blueprint(style_id: str, blueprint_id: str) -> dict:
    spec = get_style(style_id)
    blueprint = spec.blueprint(blueprint_id)
    return {
        "title": blueprint_id,
        "style": spec.id,
        "scenes": [{
            "id": blueprint.id,
            "title": blueprint.id,
            "layout": "canvas",
            "show_title": False,
            "objects": [dict(obj, step=1) for obj in blueprint.objects],
        }],
    }


def _single_textbox(font_size: float, **extra: object) -> dict:
    obj = {
        "id": "tb",
        "kind": "textbox",
        "step": 1,
        "text": "文案",
        "font_size": font_size,
        "geometry": {"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.1},
        **extra,
    }
    return {
        "title": "Style check",
        "style": "slate_dark",
        "scenes": [{
            "id": "s", "title": "s", "layout": "canvas", "show_title": False,
            "objects": [obj],
            "frames": [{"visible_objects": ["tb"], "notes": "x"}],
        }],
    }


def test_builtin_styles_are_well_formed() -> None:
    assert {"slate_dark", "paper_light", "midnight_indigo"} <= set(STYLES)
    for style in STYLES.values():
        assert list(style.type_scale) == sorted(style.type_scale, reverse=True), style.id
        assert len(set(style.type_scale)) == len(style.type_scale), style.id
        assert style.blueprints, f"{style.id} has no blueprints"
        assert len({bp.id for bp in style.blueprints}) == len(style.blueprints)
        assert style.palette in PALETTES, f"{style.id} points at unknown theme '{style.palette}'"


@pytest.mark.parametrize(
    ("style_id", "blueprint_id"),
    [(style.id, bp.id) for style in STYLES.values() for bp in style.blueprints],
)
def test_every_blueprint_stamps_a_clean_scene(tmp_path: Path, style_id: str, blueprint_id: str) -> None:
    deck = _deck_from_blueprint(style_id, blueprint_id)
    # Every bitmap a blueprint references must exist for the compile step.
    for scene in deck["scenes"]:
        for obj in scene["objects"]:
            src = (obj.get("image") or {}).get("src")
            if src:
                (tmp_path / src).write_bytes(PNG_8x4)
    res = validate_deck(deck)
    assert res.valid is True, res.errors
    rep = audit_deck(deck, strict=True)
    assert rep.passed is True, [f.message for f in rep.errors]
    compile_deck(deck, tmp_path / "stamped.keyx", asset_root=str(tmp_path))


def test_off_scale_font_is_a_style_warning() -> None:
    on_scale = audit_deck(_single_textbox(28), strict=True)
    assert on_scale.passed is True

    off_scale = audit_deck(_single_textbox(31))
    assert [f.category for f in off_scale.warnings] == ["style_type_scale"]
    assert "31pt" in off_scale.warnings[0].message
    assert audit_deck(_single_textbox(31), strict=True).passed is False


def test_disallowed_primitive_is_flagged() -> None:
    deck = _deck_from_blueprint("paper_light", "editorial_lead")
    deck["scenes"][0]["objects"].append({
        "id": "shout",
        "kind": "callout",
        "step": 1,
        "metric": "1.8×",
        "label": "强调块",
        "geometry": {"x": 0.6, "y": 0.72, "width": 0.3, "height": 0.16},
    })
    rep = audit_deck(deck)
    primitives = [f for f in rep.warnings if f.category == "style_primitive"]
    assert primitives and "callout" in primitives[0].message


def test_style_density_is_enforced() -> None:
    deck = _deck_from_blueprint("paper_light", "quote_band")
    for i in range(9):
        deck["scenes"][0]["objects"].append({
            "id": f"extra_{i}",
            "kind": "textbox",
            "step": 1,
            "text": f"补丁 {i}",
            "font_size": 16,
            "geometry": {"x": 0.1, "y": 0.7 + i * 0.02, "width": 0.3, "height": 0.02},
        })
    rep = audit_deck(deck)
    assert any(f.category == "style_density" for f in rep.warnings)


def test_unknown_style_is_rejected() -> None:
    deck = _single_textbox(28)
    deck["style"] = "brutalist_chaos"
    res = validate_deck(deck)
    assert res.valid is False
    assert any("unknown style" in err for err in res.errors)


def test_style_supplies_its_theme() -> None:
    deck = _deck_from_blueprint("paper_light", "quote_band")
    assert parse_deck(deck).palette_id == "paper_light"

    explicit = json.loads(json.dumps(deck))
    explicit["theme"] = "slate_dark"
    assert parse_deck(explicit).palette_id == "slate_dark", "an explicit theme must win over the style"


def test_style_parser_rejects_unknown_fields_and_bad_scale() -> None:
    base = {
        "id": "x",
        "name": "X",
        "palette": "slate_dark",
        "type_scale": [40, 24],
    }
    assert style_from_dict(base).type_scale == (40.0, 24.0)

    with pytest.raises(ValueError, match="unknown field"):
        style_from_dict({**base, "vibe": "chaotic"})
    with pytest.raises(ValueError, match="type_scale"):
        style_from_dict({**base, "type_scale": [4]})

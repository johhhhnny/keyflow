"""Negative paths: every rule in validation must actually bite, and say where.

The happy path was covered long before this file; the error branches were not, so
a validator could stop firing and nothing would notice. Each case below is one
rule, asserted on the message so a silently dropped check fails loudly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from keyflow.schema import validate_deck


def _object(**overrides: Any) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "id": "o", "kind": "textbox", "step": 1, "text": "x", "font_size": 22, "align": "left",
        "geometry": {"x": 0.1, "y": 0.1, "width": 0.5, "height": 0.1},
    }
    obj.update(overrides)
    return obj


def _scene(**overrides: Any) -> dict[str, Any]:
    scene: dict[str, Any] = {
        "id": "s", "title": "s", "layout": "canvas", "show_title": False, "objects": [_object()],
    }
    scene.update(overrides)
    return scene


def _deck(**overrides: Any) -> dict[str, Any]:
    deck: dict[str, Any] = {"title": "T", "scenes": [_scene()]}
    deck.update(overrides)
    return deck


def _only_object(**overrides: Any) -> dict[str, Any]:
    return _deck(scenes=[_scene(objects=[_object(**overrides)])])


def _first_error(deck: dict[str, Any]) -> str:
    result = validate_deck(deck)
    assert result.valid is False, f"expected an error, got {result.errors}"
    return result.errors[0]


@pytest.mark.parametrize(
    ("deck", "fragment"),
    [
        (_deck(title="   "), "Missing or invalid top-level 'title'."),
        (_deck(titel="x"), "deck: unknown property 'titel'."),
        (_deck(palette=5), "'palette' must be a palette name or an object"),
        (_deck(palette="nope"), "unknown palette 'nope'"),
        (_deck(palette={"preset": 5}), "deck.palette.preset must be a palette name."),
        (_deck(palette={"nope_hex": "#FFFFFF"}), "unknown property 'nope_hex'"),
        (_deck(palette={"series_colors": []}), "series_colors must be a non-empty list"),
        (_deck(palette={"series_colors": ["red"]}), "invalid hex color 'red'"),
        (_deck(theme="nope"), "deck.theme: unknown palette 'nope'"),
        (_deck(slide_size="big"), "'slide_size' must be an object."),
        (_deck(slide_size={"width": "wide"}), "slide_size.width must be numeric."),
        (_deck(story_model="x"), "'story_model' must be an object."),
        (_deck(story_model={"claims": []}), "story_model.claims must be a non-empty list."),
        (_deck(story_model={"claims": ["x"]}), "claims[0]: must be an object."),
        (_deck(story_model={"claims": [{"type": "fact", "claim": "a"}]}), "missing 'id'."),
        (
            _deck(story_model={"claims": [
                {"id": "c1", "type": "fact", "claim": "a"},
                {"id": "c1", "type": "fact", "claim": "b"},
            ]}),
            "duplicate claim id 'c1'.",
        ),
        (_deck(story_model={"claims": [{"id": "c1", "type": "magic", "claim": "a"}]}), "invalid type 'magic'."),
        (_deck(scenes=[_scene(bogus=1)]), "unknown property 'bogus'."),
        (_deck(scenes=[_scene(layout="grid")]), "preset layouts were removed"),
        (_deck(scenes=[{"id": "s", "title": "s", "layout": "canvas"}]), "requires an 'objects' list"),
        (_deck(scenes=[_scene(objects=[_object(), _object()])]), "duplicate object id 'o'."),
        (_deck(scenes=[_scene(), _scene()]), "duplicate scene id 's'."),
        (_only_object(geometry="x"), "geometry: must be an object."),
        (_only_object(geometry={"x": -0.2, "y": 0.1, "width": 0.5, "height": 0.1}), "geometry.x: must be in"),
        (_only_object(kind="hologram"), "invalid kind 'hologram'."),
        (_only_object(shadow={"radius": -4}), "shadow.radius must be a number in [0, 100]."),
        (_only_object(reflection={"opacity": 2}), "reflection.opacity must be a number in [0, 1]."),
        (_only_object(parent="ghost"), "unknown parent object 'ghost'."),
        (_deck(scenes=[_scene(frames=[{"visible_objects": ["nope"]}])]), "unknown visible_objects id 'nope'."),
        (
            _deck(scenes=[_scene(frames=[{"visible_objects": ["o"], "object_states": {"ghost": {}}}])]),
            "object_states: unknown object 'ghost'.",
        ),
        (
            _deck(scenes=[_scene(frames=[{"visible_objects": ["o"], "object_states": {"o": {"series_count": 0}}}])]),
            "series_count: must be an integer >= 1.",
        ),
        (
            _deck(scenes=[_scene(frames=[{"visible_objects": ["o"], "object_states": {"o": {"bogus": 1}}}])]),
            "unknown property 'bogus'.",
        ),
        (_only_object(kind="chart", chart={"chart_type": "column", "categories": ["a"], "series": []}),
         "'series' must be a non-empty list."),
        (_only_object(kind="chart", chart={"chart_type": "pie3d", "categories": ["a"], "series": []}),
         "invalid chart_type 'pie3d'."),
        (_only_object(kind="table", table={"headers": ["a"], "rows": [["1"]],
                                          "merges": [{"row": 5, "col": 0}]}),
         "range exceeds the table"),
        (_deck(scenes=[_scene(grid={"columns": 0})]), "grid.columns must be an integer in [1, 24]."),
        (_deck(style="nope"), "style: unknown style 'nope'"),
    ],
)
def test_each_rule_reports_its_own_path(deck: dict[str, Any], fragment: str) -> None:
    assert fragment in _first_error(deck)


def test_unknown_object_key_mentions_the_object() -> None:
    error = _first_error(_only_object(bogus=1))
    assert "objects['o']" in error and "unknown property 'bogus'" in error


def test_missing_geometry_is_allowed_because_the_fallback_stack_places_it() -> None:
    """Objects without geometry are stacked by the solver; that is a feature, not a hole."""
    assert validate_deck(_only_object(geometry=None)).valid is True


def test_style_config_rejects_unknown_keys() -> None:
    error = _first_error(_deck(style_config={"bogus": 1}))
    assert "style_config" in error


def test_palette_file_path_is_checked_and_named(tmp_path: Path) -> None:
    bad = tmp_path / "palette.json"
    bad.write_text(json.dumps({"name": "x"}), encoding="utf-8")  # missing required colour tokens
    error = _first_error(_deck(palette=str(bad)))
    assert "invalid palette file" in error


def test_scene_palette_name_is_validated() -> None:
    error = _first_error(_deck(scenes=[_scene(palette="nope")]))
    assert "scenes[0].palette: unknown palette 'nope'" in error


def test_deprecated_theme_key_still_validates_but_warns() -> None:
    result = validate_deck(_deck(theme="paper_light"))
    assert result.valid is True
    assert any("deprecated" in warning for warning in result.warnings)

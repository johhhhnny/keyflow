"""Regression tests for the v0.9.0 third-party review fixes.

1. <use> failures are reported, never silently dropped.
2. Native chart/table bounds: 0 is a valid coordinate; AABB uses 4 corners.
3. Font metrics detection is two-layer (libraries + font files present);
   resolve_font tries the original family before alias fallback.
4. Magic Move auto style: rise tokens rise, unknown semantics fade.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from svg2keyx import ConvertContext, convert_page  # noqa: E402
from svg2keyx import fonts  # noqa: E402
from svg2keyx.magic import _auto_style  # noqa: E402
from svg2keyx.native_data import _resolve_bounds  # noqa: E402
from svg2keyx.transforms import IDENTITY  # noqa: E402


def test_use_failures_are_reported(tmp_path: Path):
    chain = "\n".join(
        f'<g id="a{i}"><use href="#a{i + 1}"/></g>' for i in range(9)
    )
    svg = tmp_path / "01_use.svg"
    svg.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <defs>{chain}<g id="a9"><rect width="10" height="10"/></g></defs>
  <use href="#nope"/>
  <use href="icons.svg#dot"/>
  <use href="#a0"/>
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    convert_page(ctx, svg, 1)
    kinds = {i.kind for i in ctx.issues}
    assert "missing-use-target" in kinds
    assert "unsupported-use-reference" in kinds
    assert "use-depth-exceeded" in kinds


class _El:
    def __init__(self, attrs: dict):
        self._attrs = attrs

    def get(self, key: str):
        return self._attrs.get(key)


def test_resolve_bounds_zero_coordinate():
    # x=0/y=0 are valid (flush with page edge), not "missing".
    bounds = _resolve_bounds(
        _El({"data-pptx-x": "999", "data-pptx-y": "999"}),
        {"x": 0, "y": 0, "width": 400, "height": 300},
        IDENTITY,
    )
    assert bounds == (0.0, 0.0, 400.0, 300.0)
    # Missing payload values still fall back to data-pptx-*.
    bounds = _resolve_bounds(
        _El({"data-pptx-x": "10", "data-pptx-y": "20",
             "data-pptx-width": "30", "data-pptx-height": "40"}),
        {},
        IDENTITY,
    )
    assert bounds == (10.0, 20.0, 30.0, 40.0)


def test_resolve_bounds_rotated_aabb_uses_four_corners():
    c = s = math.cos(math.radians(45))
    matrix = (c, s, -s, c, 0.0, 0.0)  # rotate 45deg
    x, y, w, h = _resolve_bounds(
        _El({}), {"x": 0, "y": 0, "width": 100, "height": 50}, matrix
    )
    # Four-corner AABB; two diagonal corners would give w=h=70.7.
    assert x == pytest.approx(-35.36, abs=0.01)
    assert y == pytest.approx(0.0, abs=0.01)
    assert w == pytest.approx(106.07, abs=0.01)
    assert h == pytest.approx(106.07, abs=0.01)


def test_font_metrics_two_layers(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(fonts, "_HAS_FONTTOOLS", True)
    monkeypatch.setattr(fonts, "_HAS_HARFBUZZ", True)
    # Libraries present but no font files (Linux container): not real.
    monkeypatch.setattr(fonts, "_list_font_files", lambda: [])
    assert fonts.has_metrics_libraries() is True
    assert fonts.has_real_metrics() is False
    monkeypatch.setattr(fonts, "_list_font_files", lambda: ["/x/Arial.ttf"])
    assert fonts.has_real_metrics() is True
    # Linux/Windows font dirs are searched too.
    assert "/usr/share/fonts" in fonts._FONT_DIRS
    assert any(d.endswith("Fonts") and "Windows" in d for d in fonts._FONT_DIRS)


def test_resolve_font_tries_original_before_alias(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        fonts, "find_font_face",
        lambda fam, bold=False: object() if fam == "Inter" else None,
    )
    assert fonts.resolve_font("Inter") == "Inter"  # installed: keep original
    monkeypatch.setattr(fonts, "find_font_face", lambda fam, bold=False: None)
    assert fonts.resolve_font("Inter") == "Arial"  # absent: alias fallback


def test_auto_style_unknown_semantics_fade():
    assert _auto_style({"id": "card-1"}) == "rise"
    assert _auto_style({"id": "step-2"}) == "rise"
    assert _auto_style({"id": "title-main"}) == "fade"
    assert _auto_style({"id": "chart-main"}) == "fade"
    assert _auto_style({"id": "hero-image"}) == "fade"
    assert _auto_style({"id": "network-diagram"}) == "fade"
    assert _auto_style({"id": None}) == "fade"

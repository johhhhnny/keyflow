"""Rotation/flip output as native Geometry.angle / flip_horizontally.

SVG rotate() used to be baked into bezier path coordinates, so Keynote saw
a different shape rather than a rotated object: Magic Move snapped the
rotation instead of interpolating it, and the angle was not editable.
Similarity transforms (uniform scale + rotation [+ flip] + translation)
now emit Geometry.angle (counterclockwise-positive, hence the sign flip
vs SVG's clockwise rotate); anything else keeps the baked-path fallback.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from svg2keyx import ConvertContext, convert_page  # noqa: E402
from svg2keyx.transforms import decompose_similarity, parse_transform  # noqa: E402


def _convert(tmp_path: Path, body: str):
    svg = tmp_path / "01.svg"
    svg.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">{body}</svg>',
        encoding="utf-8",
    )
    _, _, contents, _ = convert_page(ConvertContext(), svg, 1)
    return contents


def test_rect_rotate_emits_native_angle(tmp_path: Path):
    contents = _convert(
        tmp_path,
        '<rect x="540" y="310" width="200" height="100" fill="#F59E0B" '
        'transform="rotate(30 640 360)"/>',
    )
    geo = contents[0].object.shape.geometry
    # SVG rotate(30) clockwise -> Geometry.angle 330 counterclockwise.
    assert geo.angle == pytest.approx(330.0)
    # Size is the pre-rotation size.
    assert geo.size.width == pytest.approx(200.0)
    assert geo.size.height == pytest.approx(100.0)
    # Position is the rotated AABB top-left around the unchanged center.
    aw = 200 * math.cos(math.radians(30)) + 100 * math.sin(math.radians(30))
    ah = 200 * math.sin(math.radians(30)) + 100 * math.cos(math.radians(30))
    assert geo.position.x == pytest.approx(640 - aw / 2, abs=0.05)
    assert geo.position.y == pytest.approx(360 - ah / 2, abs=0.05)


def test_text_rotate_emits_native_angle(tmp_path: Path):
    contents = _convert(
        tmp_path,
        '<text x="100" y="360" font-size="20" text-anchor="middle" '
        'transform="rotate(-90 100 360)">Axis label</text>',
    )
    geo = contents[0].object.textbox.geometry
    assert geo.angle == pytest.approx(90.0)
    assert geo.size.width > geo.size.height
    # AABB center stays at the rotated box center (near the anchor point).
    aw = geo.size.height  # 90-degree rotation swaps AABB extents
    ah = geo.size.width
    assert geo.position.x + aw / 2 == pytest.approx(100.0, abs=15.0)
    assert geo.position.y + ah / 2 == pytest.approx(360.0, abs=15.0)


def test_rotate_with_translate_and_uniform_scale(tmp_path: Path):
    contents = _convert(
        tmp_path,
        '<rect x="0" y="0" width="100" height="50" fill="#2563EB" '
        'transform="translate(100 50) rotate(45) scale(2)"/>',
    )
    geo = contents[0].object.shape.geometry
    assert geo.angle == pytest.approx(315.0)
    assert geo.size.width == pytest.approx(200.0)
    assert geo.size.height == pytest.approx(100.0)
    # Local center (50, 25) -> scale(2) -> rotate(45) -> translate(100, 50).
    cx = 100 + (100 - 50) * math.cos(math.radians(45))
    cy = 50 + (100 + 50) * math.sin(math.radians(45))
    aw = 200 * math.cos(math.radians(45)) + 100 * math.sin(math.radians(45))
    ah = 200 * math.sin(math.radians(45)) + 100 * math.cos(math.radians(45))
    assert geo.position.x == pytest.approx(cx - aw / 2, abs=0.05)
    assert geo.position.y == pytest.approx(cy - ah / 2, abs=0.05)


def test_flip_emits_flip_horizontally(tmp_path: Path):
    contents = _convert(
        tmp_path,
        '<rect x="100" y="100" width="200" height="80" fill="#16A34A" '
        'transform="translate(1280 0) scale(-1 1)"/>',
    )
    geo = contents[0].object.shape.geometry
    assert geo.flip_horizontally is True
    assert not geo.angle
    assert geo.size.width == pytest.approx(200.0)
    assert geo.position.x == pytest.approx(980.0, abs=0.05)
    assert geo.position.y == pytest.approx(100.0, abs=0.05)


def test_non_similarity_transform_keeps_baked_path(tmp_path: Path):
    # Non-uniform scale + rotation and skew cannot decompose cleanly.
    assert decompose_similarity(parse_transform("scale(2 1) rotate(30)")) is None
    assert decompose_similarity(parse_transform("skewX(20)")) is None
    contents = _convert(
        tmp_path,
        '<rect x="100" y="100" width="200" height="100" fill="#DC2626" '
        'transform="scale(2 1) rotate(30)"/>',
    )
    geo = contents[0].object.shape.geometry
    assert not geo.angle
    assert not geo.flip_horizontally

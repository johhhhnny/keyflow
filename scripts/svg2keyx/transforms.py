"""2D affine transform parsing and composition for SVG elements.

Matrix representation is (a, b, c, d, e, f) matching SVG's column-vector
convention:
    x' = a*x + c*y + e
    y' = b*x + d*y + f
"""

from __future__ import annotations

import math
import re

Matrix = tuple[float, float, float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

_FUNC_RE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
_NUM_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")


def multiply(m1: Matrix, m2: Matrix) -> Matrix:
    """Return m1 * m2."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def parse_transform(attr: str | None) -> Matrix:
    """Parse an SVG transform attribute into a single 2D affine matrix."""
    if not attr or not attr.strip():
        return IDENTITY
    cur = IDENTITY
    for name, args_str in _FUNC_RE.findall(attr):
        nums = [float(v) for v in _NUM_RE.findall(args_str)]
        fn = name.lower()
        mat: Matrix | None = None
        if fn == "matrix" and len(nums) >= 6:
            mat = (nums[0], nums[1], nums[2], nums[3], nums[4], nums[5])
        elif fn == "translate" and len(nums) >= 1:
            tx = nums[0]
            ty = nums[1] if len(nums) >= 2 else 0.0
            mat = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif fn == "scale" and len(nums) >= 1:
            sx = nums[0]
            sy = nums[1] if len(nums) >= 2 else sx
            mat = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif fn == "rotate" and len(nums) >= 1:
            rad = math.radians(nums[0])
            cos_a, sin_a = math.cos(rad), math.sin(rad)
            rot = (cos_a, sin_a, -sin_a, cos_a, 0.0, 0.0)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                mat = multiply(
                    (1.0, 0.0, 0.0, 1.0, cx, cy),
                    multiply(rot, (1.0, 0.0, 0.0, 1.0, -cx, -cy)),
                )
            else:
                mat = rot
        elif fn == "skewx" and len(nums) >= 1:
            mat = (1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0)
        elif fn == "skewy" and len(nums) >= 1:
            mat = (1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0)
        if mat is not None:
            cur = multiply(cur, mat)
    return cur


def apply_point(m: Matrix, x: float, y: float) -> tuple[float, float]:
    """Transform a 2D point by matrix m."""
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def is_identity(m: Matrix) -> bool:
    return (
        abs(m[0] - 1.0) < 1e-9
        and abs(m[1]) < 1e-9
        and abs(m[2]) < 1e-9
        and abs(m[3] - 1.0) < 1e-9
        and abs(m[4]) < 1e-9
        and abs(m[5]) < 1e-9
    )


def scale_factor(m: Matrix) -> float:
    """Average linear scale factor (used for font-size / stroke-width scaling)."""
    sx = math.hypot(m[0], m[1])
    sy = math.hypot(m[2], m[3])
    return (sx + sy) / 2.0

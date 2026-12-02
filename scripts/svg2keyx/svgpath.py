"""SVG path parsing, normalization, and tight bounding-box calculation.

keyx's ``bezier.path`` is stretched into its ``geometry`` bounding box, so
``geometry`` must match the exact tight bounding box of the path (including
cubic Bezier extrema) to avoid curve distortion.
"""

from __future__ import annotations

import math
import re

from .transforms import IDENTITY, Matrix, apply_point, is_identity

_TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def tokenize(d: str) -> list[str | float]:
    """Tokenize an SVG path ``d`` string, handling compact numbers like '-10-20' or '.5.3'."""
    out: list[str | float] = []
    for tok in _TOKEN_RE.findall(d):
        if len(tok) == 1 and tok in "MmLlHhVvCcSsQqTtAaZz":
            out.append(tok)
        else:
            out.append(float(tok))
    return out


def parse(d: str) -> list[tuple[str, list[float]]]:
    """Parse ``d`` into [(CMD_UPPER, [absolute_floats])]."""
    tk = tokenize(d)
    cmds: list[tuple[str, list[float]]] = []
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    last_cmd: str | None = None
    last_ctrl: tuple[float, float] | None = None
    i = 0
    while i < len(tk):
        tok = tk[i]
        if isinstance(tok, str):
            cmd = tok
            i += 1
            if cmd in "Zz":
                cmds.append(("Z", []))
                cur = start
                last_cmd = "Z"
                last_ctrl = None
                continue
        else:
            if last_cmd is None:
                raise ValueError("path does not start with a command")
            cmd = last_cmd
            if cmd == "M":
                cmd = "L"
            elif cmd == "m":
                cmd = "l"

        rel = cmd.islower()
        upper = cmd.upper()
        n = ARGS.get(upper)
        if n is None:
            raise ValueError(f"unknown path command: {cmd}")
        vals = tk[i : i + n]
        if len(vals) < n or any(isinstance(v, str) for v in vals):
            raise ValueError(f"insufficient args for {cmd}: {vals}")
        i += n
        fvals = [float(v) for v in vals]

        if upper == "M":
            x, y = fvals
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            start = cur
            cmds.append(("M", list(cur)))
        elif upper == "L":
            x, y = fvals
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            cmds.append(("L", list(cur)))
        elif upper == "H":
            x = fvals[0]
            cur = (cur[0] + x, cur[1]) if rel else (x, cur[1])
            cmds.append(("L", list(cur)))
        elif upper == "V":
            y = fvals[0]
            cur = (cur[0], cur[1] + y) if rel else (cur[0], y)
            cmds.append(("L", list(cur)))
        elif upper == "C":
            x1, y1, x2, y2, x, y = fvals
            if rel:
                x1, y1 = cur[0] + x1, cur[1] + y1
                x2, y2 = cur[0] + x2, cur[1] + y2
                x, y = cur[0] + x, cur[1] + y
            cmds.append(("C", [x1, y1, x2, y2, x, y]))
            last_ctrl = (x2, y2)
            cur = (x, y)
        elif upper == "S":
            x2, y2, x, y = fvals
            if rel:
                x2, y2 = cur[0] + x2, cur[1] + y2
                x, y = cur[0] + x, cur[1] + y
            if last_cmd in ("C", "S", "c", "s") and last_ctrl:
                x1 = 2 * cur[0] - last_ctrl[0]
                y1 = 2 * cur[1] - last_ctrl[1]
            else:
                x1, y1 = cur
            cmds.append(("C", [x1, y1, x2, y2, x, y]))
            last_ctrl = (x2, y2)
            cur = (x, y)
        elif upper == "Q":
            x1, y1, x, y = fvals
            if rel:
                x1, y1 = cur[0] + x1, cur[1] + y1
                x, y = cur[0] + x, cur[1] + y
            cmds.append(("Q", [x1, y1, x, y]))
            last_ctrl = (x1, y1)
            cur = (x, y)
        elif upper == "T":
            x, y = fvals
            if rel:
                x, y = cur[0] + x, cur[1] + y
            if last_cmd in ("Q", "T", "q", "t") and last_ctrl:
                x1 = 2 * cur[0] - last_ctrl[0]
                y1 = 2 * cur[1] - last_ctrl[1]
            else:
                x1, y1 = cur
            cmds.append(("Q", [x1, y1, x, y]))
            last_ctrl = (x1, y1)
            cur = (x, y)
        elif upper == "A":
            rx, ry, rot, laf, sf, x, y = fvals
            if rel:
                x, y = cur[0] + x, cur[1] + y
            cmds.append(("A", [rx, ry, rot, laf, sf, x, y, *cur]))
            cur = (x, y)

        last_cmd = cmd
        if upper not in ("C", "S", "Q", "T"):
            last_ctrl = None
    return cmds


def _q2c(
    p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float]
) -> tuple[tuple[float, float], tuple[float, float]]:
    c1 = (p0[0] + 2 / 3 * (p1[0] - p0[0]), p0[1] + 2 / 3 * (p1[1] - p0[1]))
    c2 = (p2[0] + 2 / 3 * (p1[0] - p2[0]), p2[1] + 2 / 3 * (p1[1] - p2[1]))
    return c1, c2


def _arc2cubics(
    p0: tuple[float, float],
    rx: float,
    ry: float,
    rot_deg: float,
    laf: float,
    sf: float,
    p1: tuple[float, float],
) -> list[tuple[str, list[float]]]:
    if rx == 0 or ry == 0 or p0 == p1:
        return [("L", list(p1))]
    phi = math.radians(rot_deg % 360)
    cphi, sphi = math.cos(phi), math.sin(phi)
    dx2, dy2 = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1p = cphi * dx2 + sphi * dy2
    y1p = -sphi * dx2 + cphi * dy2
    rx, ry = abs(rx), abs(ry)
    lam = x1p**2 / rx**2 + y1p**2 / ry**2
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = rx**2 * ry**2 - rx**2 * y1p**2 - ry**2 * x1p**2
    den = rx**2 * y1p**2 + ry**2 * x1p**2
    co = math.sqrt(max(0.0, num / den)) if den else 0.0
    if bool(laf) == bool(sf):
        co = -co
    cxp = co * rx * y1p / ry
    cyp = -co * ry * x1p / rx
    cx = cphi * cxp - sphi * cyp + (p0[0] + p1[0]) / 2
    cy = sphi * cxp + cphi * cyp + (p0[1] + p1[1]) / 2

    def ang(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        n = math.hypot(ux, uy) * math.hypot(vx, vy)
        if n == 0:
            return 0.0
        a = math.acos(max(-1.0, min(1.0, dot / n)))
        return -a if ux * vy - uy * vx < 0 else a

    th1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dth = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sf and dth > 0:
        dth -= 2 * math.pi
    elif sf and dth < 0:
        dth += 2 * math.pi

    nseg = max(1, int(math.ceil(abs(dth) / (math.pi / 2))))
    delta = dth / nseg
    t = 4 / 3 * math.tan(delta / 4)
    out: list[tuple[str, list[float]]] = []
    th = th1
    for _ in range(nseg):
        th2 = th + delta
        cos1, sin1, cos2, sin2 = math.cos(th), math.sin(th), math.cos(th2), math.sin(th2)

        def pt(c: float, s: float) -> tuple[float, float]:
            return (cx + rx * c * cphi - ry * s * sphi, cy + rx * c * sphi + ry * s * cphi)

        p_start = pt(cos1, sin1)
        p_end = pt(cos2, sin2)
        d1 = (-rx * sin1 * cphi - ry * cos1 * sphi, -rx * sin1 * sphi + ry * cos1 * cphi)
        d2 = (-rx * sin2 * cphi - ry * cos2 * sphi, -rx * sin2 * sphi + ry * cos2 * cphi)
        out.append(
            (
                "C",
                [
                    p_start[0] + t * d1[0],
                    p_start[1] + t * d1[1],
                    p_end[0] - t * d2[0],
                    p_end[1] - t * d2[1],
                    p_end[0],
                    p_end[1],
                ],
            )
        )
        th = th2
    return out


def _cubic_extrema(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
) -> list[tuple[float, float]]:
    """Return endpoints and t in (0, 1) extrema of a cubic Bezier curve."""
    pts = [p0, p3]
    for axis in (0, 1):
        a = -p0[axis] + 3 * p1[axis] - 3 * p2[axis] + p3[axis]
        b = 2 * (p0[axis] - 2 * p1[axis] + p2[axis])
        c = -p0[axis] + p1[axis]
        roots: list[float] = []
        if abs(a) < 1e-9:
            if abs(b) > 1e-9:
                roots.append(-c / b)
        else:
            disc = b * b - 4 * a * c
            if disc >= 0:
                sq = math.sqrt(disc)
                roots += [(-b + sq) / (2 * a), (-b - sq) / (2 * a)]
        for t in roots:
            if 0 < t < 1:
                mt = 1 - t
                pts.append(
                    (
                        mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0],
                        mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1],
                    )
                )
    return pts


def normalize(d: str, matrix: Matrix = IDENTITY) -> tuple[str, tuple[float, float, float, float]]:
    """Normalize ``d`` to absolute M/L/C/Z, apply ``matrix``, and return (normalized_d, tight_bbox)."""
    cmds = parse(d)
    apply_m = not is_identity(matrix)

    # Expand Q and A into C/L first, then optionally transform control/end points.
    flat_cmds: list[tuple[str, list[float]]] = []
    cur = (0.0, 0.0)
    for c, v in cmds:
        if c == "M":
            cur = (v[0], v[1])
            flat_cmds.append(("M", [cur[0], cur[1]]))
        elif c == "L":
            cur = (v[0], v[1])
            flat_cmds.append(("L", [cur[0], cur[1]]))
        elif c == "C":
            flat_cmds.append(("C", list(v)))
            cur = (v[4], v[5])
        elif c == "Q":
            c1, c2 = _q2c(cur, (v[0], v[1]), (v[2], v[3]))
            flat_cmds.append(("C", [c1[0], c1[1], c2[0], c2[1], v[2], v[3]]))
            cur = (v[2], v[3])
        elif c == "A":
            rx, ry, rot, laf, sf, x, y = v[:7]
            p0 = (v[7], v[8])
            for cc, vv in _arc2cubics(p0, rx, ry, rot, laf, sf, (x, y)):
                flat_cmds.append((cc, vv))
            cur = (x, y)
        elif c == "Z":
            flat_cmds.append(("Z", []))

    out: list[str] = []
    xs: list[float] = []
    ys: list[float] = []
    cur = (0.0, 0.0)
    for c, v in flat_cmds:
        if c == "M":
            px, py = apply_point(matrix, v[0], v[1]) if apply_m else (v[0], v[1])
            cur = (px, py)
            xs.append(px)
            ys.append(py)
            out.append(f"M {px:.2f} {py:.2f}")
        elif c == "L":
            px, py = apply_point(matrix, v[0], v[1]) if apply_m else (v[0], v[1])
            cur = (px, py)
            xs.append(px)
            ys.append(py)
            out.append(f"L {px:.2f} {py:.2f}")
        elif c == "C":
            p1 = apply_point(matrix, v[0], v[1]) if apply_m else (v[0], v[1])
            p2 = apply_point(matrix, v[2], v[3]) if apply_m else (v[2], v[3])
            p3 = apply_point(matrix, v[4], v[5]) if apply_m else (v[4], v[5])
            for px, py in _cubic_extrema(cur, p1, p2, p3):
                xs.append(px)
                ys.append(py)
            out.append(f"C {p1[0]:.2f} {p1[1]:.2f} {p2[0]:.2f} {p2[1]:.2f} {p3[0]:.2f} {p3[1]:.2f}")
            cur = p3
        elif c == "Z":
            out.append("Z")

    if not xs or not ys:
        return d, (0.0, 0.0, 1.0, 1.0)
    return " ".join(out), (min(xs), min(ys), max(xs), max(ys))


def shift_path(d: str, dx: float, dy: float) -> str:
    """Shift a normalized M/L/C/Z path by (dx, dy)."""
    toks = d.replace(",", " ").split()
    out: list[str] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in ("M", "L"):
            out.append(f"{t} {float(toks[i + 1]) + dx:.2f} {float(toks[i + 2]) + dy:.2f}")
            i += 3
        elif t == "C":
            v = [float(x) for x in toks[i + 1 : i + 7]]
            out.append("C " + " ".join(f"{v[k] + (dx if k % 2 == 0 else dy):.2f}" for k in range(6)))
            i += 7
        elif t == "Z":
            out.append("Z")
            i += 1
        else:
            i += 1
    return " ".join(out)

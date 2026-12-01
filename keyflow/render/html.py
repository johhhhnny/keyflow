"""Dependency-free HTML/SVG preview renderer for compiled ``.keyx`` files.

``keyflow preview`` exports PNGs by driving Apple Keynote through AppleScript,
so on a machine without Keynote a compiled deck cannot be looked at at all.
This module reads the very same archive instead (``main.json`` plus
``presets.json``) and emits one self-contained HTML document whose sections are
positioned with the slide's own points, so a deck can be reviewed in any
browser and screenshotted in CI without Keynote.

Fidelity notes:

- geometry, colors, bezier paths, stroke widths, font sizes, alignment and
  opacity are read straight from the archive, so object placement matches
  Keynote to the point;
- fonts are resolved by the browser, and Keynote's text insets are not
  modelled, so glyph positions and wrapping differ slightly;
- ``table`` objects are rendered (cell fills, borders, text); ``chart`` objects
  are not rendered yet: they become a labelled placeholder and are counted in
  :attr:`RenderResult.unsupported`.
"""

from __future__ import annotations

import json
import math
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

# Declared with single quotes: FONT_STACK is interpolated into a double-quoted
# ``style="..."`` attribute, so an inner double quote would truncate the style.
FONT_STACK = (
    "'Helvetica Neue', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', "
    "system-ui, sans-serif"
)

# Dash pattern -> (dash, gap, ...) expressed as multiples of the stroke width.
_DASH_PATTERNS: dict[str, tuple[float, ...]] = {
    "medium_dash": (3.0, 2.0),
    "short_dash": (2.0, 2.0),
    "long_dash": (5.0, 3.0),
    "dash_dot": (4.0, 2.0, 0.8, 2.0),
    "dot": (0.8, 1.6),
}

_ALIGN = {"left": "flex-start", "center": "center", "right": "flex-end", "justified": "flex-start"}
_VALIGN = {"top": "flex-start", "center": "center", "bottom": "flex-end"}


def _family(font_name: Any) -> str:
    """Return a CSS font stack that starts with ``font_name`` when it adds information."""
    name = str(font_name).strip() if font_name else ""
    if not name or name in FONT_STACK:
        return FONT_STACK
    return f"'{name}', {FONT_STACK}"


@dataclass(frozen=True)
class RenderResult:
    """Outcome of an HTML preview render."""

    html_path: Path
    slide_count: int
    object_count: int
    unsupported: Mapping[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "html": str(self.html_path),
            "slides": self.slide_count,
            "objects": self.object_count,
            "unsupported": dict(sorted(self.unsupported.items())),
        }


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fmt(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _rgba(payload: Any) -> str | None:
    """Return a CSS color for ``{"rgba": {...}}`` fill/color payloads."""
    if not isinstance(payload, dict):
        return None
    rgba = payload.get("rgba")
    if not isinstance(rgba, dict):
        return None
    red = _num(rgba.get("red"))
    green = _num(rgba.get("green"))
    blue = _num(rgba.get("blue"))
    alpha = _num(rgba.get("alpha"), 1.0)
    return f"rgba({int(round(red * 255))},{int(round(green * 255))},{int(round(blue * 255))},{round(alpha, 3)})"


def _color_of(container: Any) -> str | None:
    """Extract a color from ``{"color": {"rgba": …}}`` style containers."""
    if not isinstance(container, dict):
        return None
    return _rgba(container.get("color"))


def _geometry(obj: Mapping[str, Any]) -> tuple[float, float, float, float]:
    geometry = obj.get("geometry") or {}
    position = geometry.get("position") or {}
    size = geometry.get("size") or {}
    return (
        _num(position.get("x")),
        _num(position.get("y")),
        _num(size.get("width")),
        _num(size.get("height")),
    )


def _stroke_line(stroke: Any) -> tuple[str | None, float, str]:
    """Return (color, width, dash attribute) for a ``stroke.line`` payload."""
    if not isinstance(stroke, dict):
        return None, 0.0, ""
    line = stroke.get("line")
    if not isinstance(line, dict):
        return None, 0.0, ""
    color = _rgba(line.get("color"))
    width = _num(line.get("width"), 1.0)
    pattern = _DASH_PATTERNS.get(str(line.get("pattern") or ""))
    dash = ""
    if pattern:
        values = " ".join(_fmt(width * factor) for factor in pattern)
        dash = f' stroke-dasharray="{values}"'
    return color, width, dash


def _background(presets: list[Mapping[str, Any]], slide: Mapping[str, Any]) -> str:
    background = slide.get("background") or {}
    standard = background.get("standard") or {}
    preset_id = standard.get("preset_identifier")
    for preset in presets:
        if preset.get("identifier") != preset_id:
            continue
        gradient = (preset.get("properties") or {}).get("gradient")
        if not isinstance(gradient, dict):
            continue
        stops = []
        for stop in gradient.get("stops") or []:
            color = _rgba(stop.get("color"))
            if color:
                stops.append(f"{color} {_fmt(_num(stop.get('fraction')) * 100)}%")
        if not stops:
            continue
        flavor = ((gradient.get("flavor") or {}).get("linear") or {})
        angle = _num(flavor.get("angle"), 135.0)
        if len(stops) == 1:
            return stops[0].split(" ")[0]
        return f"linear-gradient({_fmt(angle)}deg, {', '.join(stops)})"
    return "#000000"


def _text_box(tb: Mapping[str, Any]) -> str:
    """Render a textbox as an absolutely positioned HTML block."""
    x, y, width, height = _geometry(tb)
    paragraph = tb.get("paragraph_properties") or {}
    chars = paragraph.get("character_properties") or {}
    layout = tb.get("layout_properties") or {}
    text_payload = tb.get("text") or {}
    text = text_payload.get("string") or ""
    justify = _ALIGN.get(str(paragraph.get("alignment") or "left"), "flex-start")
    align_items = _VALIGN.get(str(layout.get("vertical_alignment") or "top"), "flex-start")
    color = _color_of(chars.get("character_fill")) or "#ffffff"
    font_size = _num(chars.get("font_size"), 24.0)
    weight = 700 if chars.get("bold") else 400
    family = _family(chars.get("font_name"))
    opacity = _num(tb.get("opacity"), 1.0)
    tracking = _num(chars.get("tracking"), 0.0)
    line_spacing = paragraph.get("line_spacing") or {}
    leading = _num(line_spacing.get("value"), 0.0) if isinstance(line_spacing, dict) else 0.0
    style = (
        f"left:{_fmt(x)}px;top:{_fmt(y)}px;width:{_fmt(width)}px;height:{_fmt(height)}px;"
        f"justify-content:{justify};align-items:{align_items};color:{color};"
        f"font-size:{_fmt(font_size)}px;font-weight:{weight};font-family:{family};"
        f"opacity:{_fmt(opacity)}"
    )
    if tracking:
        style += f";letter-spacing:{_fmt(tracking)}px"
    if leading:
        style += f";line-height:{_fmt(leading)}"
    if chars.get("italic"):
        style += ";font-style:italic"
    shadow = _shadow_css(tb)
    if shadow:
        style += f";filter:{shadow}"
    reflect = _reflection_css(tb)
    if reflect:
        style += f";{reflect}"
    runs = text_payload.get("text_runs")
    if isinstance(runs, list) and runs:
        body: list[str] = []
        for run in runs:
            if not isinstance(run, dict):
                continue
            r_style = run.get("style") or {}
            r_color = _color_of(r_style.get("character_fill")) or color
            r_size = _num(r_style.get("font_size"), font_size)
            r_weight = 700 if r_style.get("bold") else weight
            r_extra = ""
            if r_style.get("italic"):
                r_extra += ";font-style:italic"
            r_tracking = _num(r_style.get("tracking"), 0.0)
            if r_tracking:
                r_extra += f";letter-spacing:{_fmt(r_tracking)}px"
            body.append(
                f'<span style="color:{r_color};font-size:{_fmt(r_size)}px;font-weight:{r_weight}{r_extra}">'
                f'{escape(str(run.get("string") or ""))}</span>'
            )
        return f'<div class="tb" style="{style}">{"".join(body)}</div>'
    return f'<div class="tb" style="{style}">{escape(text)}</div>'


def _shape(shape: Mapping[str, Any]) -> str:
    x, y, width, height = _geometry(shape)
    bezier = ((shape.get("path") or {}).get("bezier") or {})
    path = bezier.get("path")
    if not path or width <= 0 or height <= 0:
        return ""
    fill = _color_of(shape.get("fill")) or "none"
    color, stroke_width, dash = _stroke_line(shape.get("stroke"))
    stroke = color or "none"
    opacity = _num(shape.get("opacity"), 1.0)
    shadow = _shadow_css(shape)
    # The path lives in unit space and is scaled by the wrapper <g>, so the filter
    # has to sit on an untransformed wrapper or the blur radius gets scaled too.
    inner = (
        f'<g transform="translate({_fmt(x)},{_fmt(y)}) scale({_fmt(width)},{_fmt(height)})">'
        f'<path d="{escape(str(path))}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{_fmt(stroke_width)}" vector-effect="non-scaling-stroke" '
        f'stroke-linecap="round" stroke-linejoin="round"{dash}/></g>'
    )
    opacity_attr = f' opacity="{_fmt(opacity)}"'
    body = (
        f'<g filter="{shadow}"{opacity_attr}>{inner}</g>'
        if shadow
        else f'<g{opacity_attr}>{inner}</g>'
    )

    reflect = shape.get("reflection")
    if not isinstance(reflect, dict):
        return body

    # Mirror the silhouette below the object, fading away from the object. The fill
    # gradient replaces the original fill so the copy fades instead of ending hard.
    rid = "".join(ch if ch.isalnum() else "_" for ch in str(shape.get("identifier") or "shape"))
    alpha = _num(reflect.get("opacity"), 1.0)
    band = min(120.0, max(1.0, height * 0.4))
    grad = (
        f'<defs><linearGradient id="rf_{rid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{fill}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{fill}" stop-opacity="{_fmt(alpha)}"/></linearGradient></defs>'
    )
    mirror = (
        f'<g clip-path="url(#rc_{rid})" transform="translate(0,{_fmt(2 * (y + height))}) scale(1,-1)" '
        f'opacity="{_fmt(alpha)}">'
        f'<g transform="translate({_fmt(x)},{_fmt(y)}) scale({_fmt(width)},{_fmt(height)})">'
        f'<path d="{escape(str(path))}" fill="url(#rf_{rid})" stroke="none"/></g></g>'
    )
    clip = (
        f'<clipPath id="rc_{rid}" clipPathUnits="userSpaceOnUse">'
        f'<rect x="{_fmt(x)}" y="{_fmt(y + height)}" width="{_fmt(width)}" height="{_fmt(band)}"/>'
        f'</clipPath>'
    )
    return grad + clip + body + mirror


def _polar(cx: float, cy: float, radius: float, angle: float) -> tuple[float, float]:
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def _arc_path(cx: float, cy: float, outer: float, inner: float, start: float, end: float) -> str:
    """Return an SVG arc band path from ``start`` to ``end`` (radians)."""
    large = 1 if abs(end - start) > math.pi else 0
    outer_end = _polar(cx, cy, outer, end)
    outer_start = _polar(cx, cy, outer, start)
    if inner <= 0:
        return (
            f"M {_fmt(cx)},{_fmt(cy)} L {_fmt(outer_start[0])},{_fmt(outer_start[1])} "
            f"A {_fmt(outer)},{_fmt(outer)} 0 {large} 1 {_fmt(outer_end[0])},{_fmt(outer_end[1])} Z"
        )
    inner_end = _polar(cx, cy, inner, end)
    inner_start = _polar(cx, cy, inner, start)
    return (
        f"M {_fmt(outer_start[0])},{_fmt(outer_start[1])} "
        f"A {_fmt(outer)},{_fmt(outer)} 0 {large} 1 {_fmt(outer_end[0])},{_fmt(outer_end[1])} "
        f"L {_fmt(inner_end[0])},{_fmt(inner_end[1])} "
        f"A {_fmt(inner)},{_fmt(inner)} 0 {large} 0 {_fmt(inner_start[0])},{_fmt(inner_start[1])} Z"
    )


_CARTESIAN_CHARTS = frozenset(
    {"column", "bar", "line", "area", "column_stacked", "bar_stacked", "scatter",
     "stacked_column", "stacked_bar"}
)

_SERIES_PALETTE = ("#5CCCFA", "#F4C44E", "#8CD98C", "#E0736B", "#B08CE0", "#6FD3C7")


def _chart_grid(
    chart: Mapping[str, Any],
) -> tuple[list[str], list[str], list[list[float | None]]]:
    """Pull the data grid out of a native chart payload.

    ``rows`` hold categories, ``columns`` hold series; a missing cell stays
    ``None`` so gaps in a line chart stay gaps.
    """
    data = chart.get("data") or {}
    categories = [str(c) for c in data.get("row_labels") or []]
    series_names = [str(c) for c in data.get("column_labels") or []]
    grid: list[list[float | None]] = []
    for row in data.get("rows") or []:
        cells: list[float | None] = []
        for value in row.get("values") or []:
            number = value.get("number")
            cells.append(_num(number) if number is not None else None)
        grid.append(cells)
    return categories, series_names, grid


def _nice_step(raw: float) -> float:
    """Round a tick step up to 1/2/2.5/5 x 10^n so axis labels stay readable."""
    if raw <= 0:
        return 1.0
    exponent = math.floor(math.log10(raw))
    base = raw / (10**exponent)
    for candidate in (1.0, 2.0, 2.5, 5.0, 10.0):
        if base <= candidate:
            return candidate * (10**exponent)
    return 10.0 ** (exponent + 1)


def _native_chart(chart: Mapping[str, Any], kind: str) -> tuple[list[str], list[str]]:
    """Render the non-circular native charts: column, bar, line, area, scatter."""
    x, y, width, height = _geometry(chart)
    categories, _names, grid = _chart_grid(chart)
    if not grid or width <= 0 or height <= 0:
        return [], []

    series_count = max((len(row) for row in grid), default=0)
    colors = []
    for index in range(series_count):
        entry = (chart.get("series") or [])[index] if index < len(chart.get("series") or []) else {}
        colors.append(_color_of(entry.get("fill")) or _SERIES_PALETTE[index % len(_SERIES_PALETTE)])

    horizontal = kind in ("bar", "stacked_bar")
    stacked = kind in ("stacked_column", "stacked_bar")
    # Horizontal bars need a gutter for their category labels; 16px wrapped every
    # name into two lines that spilled out of the chart's own rect.
    left = 124.0 if horizontal else 48.0
    bottom = 22.0 if horizontal else 26.0
    plot = (
        x + left,
        y + 10.0,
        max(1.0, width - left - 14.0),
        max(1.0, height - bottom - 10.0),
    )
    px, py, pw, ph = plot

    # Value range: stacked bars sum, everything else takes the raw extremes.
    totals: list[float] = []
    flat: list[float] = []
    for row in grid:
        present = [v for v in row if v is not None]
        flat.extend(present)
        totals.append(sum(present) if stacked else (max(present) if present else 0.0))
    vmax = max([0.0, *totals, *flat])
    vmin = min([0.0, *flat])
    span = (vmax - vmin) or 1.0

    svg: list[str] = [f'<rect x="{_fmt(px)}" y="{_fmt(py)}" width="{_fmt(pw)}" height="{_fmt(ph)}" fill="none"/>']
    html: list[str] = []

    # Sizes come from the compiled payload so the preview matches Keynote instead of
    # guessing 12-16pt numbers the reader cannot see.
    axis_chars = (((chart.get("category_axis") or {}).get("label_text_style") or {}).get("character_properties") or {})
    tick_pt = _num(axis_chars.get("font_size"), 18.0)
    first_series = (chart.get("series") or [{}])[0] or {}
    value_chars = ((first_series.get("value_label_text_style") or {}).get("character_properties") or {})
    value_pt = _num(value_chars.get("font_size"), 26.0)
    tick_h = round(tick_pt * 1.2, 1)

    axis_color = "#98A1B2"
    if horizontal:
        svg.append(
            f'<line x1="{_fmt(px)}" y1="{_fmt(py)}" x2="{_fmt(px)}" y2="{_fmt(py + ph)}" '
            f'stroke="{axis_color}" stroke-width="1"/>'
        )
    else:
        svg.append(
            f'<line x1="{_fmt(px)}" y1="{_fmt(py + ph)}" x2="{_fmt(px + pw)}" y2="{_fmt(py + ph)}" '
            f'stroke="{axis_color}" stroke-width="1"/>'
        )

    def _scale(value: float) -> float:
        return (value - vmin) / span

    # Value axis: gridlines plus tick labels, otherwise a bar chart shows no scale at all.
    step = _nice_step(span / 4.0)
    axis_min = math.floor(vmin / step) * step
    axis_max = math.ceil(vmax / step) * step
    tick_count = max(1, int(round((axis_max - axis_min) / step)))
    span = (axis_max - axis_min) or 1.0
    ticks = [axis_min + step * index for index in range(tick_count + 1)]
    for tick in ticks:
        label = f"{tick:g}"
        if horizontal:
            gx = px + _scale(tick) * pw
            svg.append(
                f'<line x1="{_fmt(gx)}" y1="{_fmt(py)}" x2="{_fmt(gx)}" y2="{_fmt(py + ph)}" '
                f'stroke="rgba(255,255,255,0.09)" stroke-width="1"/>'
            )
            label_left = min(gx - 26, px + pw - 50)
            style = (
                f"left:{_fmt(label_left - 10)}px;top:{_fmt(py + ph + 3)}px;width:{_fmt(tick_h * 3)}px;height:{_fmt(tick_h)}px;"
                f"justify-content:center;align-items:center;color:{axis_color};"
                f"font-size:{_fmt(tick_pt)}px;white-space:nowrap"
            )
        else:
            gy = py + ph - _scale(tick) * ph
            svg.append(
                f'<line x1="{_fmt(px)}" y1="{_fmt(gy)}" x2="{_fmt(px + pw)}" y2="{_fmt(gy)}" '
                f'stroke="rgba(255,255,255,0.09)" stroke-width="1"/>'
            )
            style = (
                f"left:{_fmt(px - 16 - tick_h * 2.2)}px;top:{_fmt(gy - tick_h / 2)}px;"
                f"width:{_fmt(tick_h * 2.2)}px;height:{_fmt(tick_h)}px;"
                f"justify-content:flex-end;align-items:center;color:{axis_color};"
                f"font-size:{_fmt(tick_pt)}px;white-space:nowrap"
            )
        html.append(f'<div class="tb tick" style="{style}">{escape(label)}</div>')

    if kind in ("line", "area"):
        step = pw / max(1, len(grid) - 1) if len(grid) > 1 else 0.0
        for s_idx in range(series_count):
            points = []
            for i, row in enumerate(grid):
                value = row[s_idx] if s_idx < len(row) else None
                if value is None:
                    continue
                points.append((px + i * step, py + ph - _scale(value) * ph))
            if len(points) < 2:
                continue
            path = " ".join(f"{_fmt(ax)},{_fmt(ay)}" for ax, ay in points)
            if kind == "area":
                base = py + ph - _scale(0.0) * ph
                area = f"M {_fmt(points[0][0])},{_fmt(base)} L {path.replace(' ', ' L ')} L {_fmt(points[-1][0])},{_fmt(base)} Z"
                svg.append(f'<path d="{area}" fill="{colors[s_idx]}" opacity="0.28" stroke="none"/>')
            svg.append(f'<polyline points="{path}" fill="none" stroke="{colors[s_idx]}" stroke-width="2.5" stroke-linejoin="round"/>')
            for ax, ay in points:
                svg.append(f'<circle cx="{_fmt(ax)}" cy="{_fmt(ay)}" r="3" fill="{colors[s_idx]}"/>')
    elif kind == "scatter":
        for i, row in enumerate(grid):
            cx = px + (len(grid) > 1 and i / (len(grid) - 1) or 0.5) * pw
            cy = py + ph - _scale(row[0] if row and row[0] is not None else 0.0) * ph
            svg.append(f'<circle cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="4.5" fill="{colors[0]}"/>')
    else:
        # Horizontal bars advance down the plot, so their slot is measured in height;
        # using the plot width pushed every row past the chart's own rect.
        slot = ((ph if horizontal else pw) / max(1, len(grid)))
        if stacked:
            bar = slot * 0.58
            for i, row in enumerate(grid):
                cursor = 0.0
                for s_idx, value in enumerate(row):
                    if value is None:
                        continue
                    start = py + ph - _scale(cursor) * ph
                    end = py + ph - _scale(cursor + value) * ph
                    if horizontal:
                        bx0 = px + _scale(cursor) * pw
                        bx1 = px + _scale(cursor + value) * pw
                        svg.append(
                            f'<rect x="{_fmt(bx0)}" y="{_fmt(py + i * slot + (slot - bar) / 2)}" '
                            f'width="{_fmt(max(1.0, bx1 - bx0))}" height="{_fmt(bar)}" fill="{colors[s_idx]}"/>'
                        )
                    else:
                        svg.append(
                            f'<rect x="{_fmt(px + i * slot + (slot - bar) / 2)}" y="{_fmt(min(start, end))}" '
                            f'width="{_fmt(bar)}" height="{_fmt(max(1.0, abs(end - start)))}" fill="{colors[s_idx]}"/>'
                        )
                    cursor += value
        else:
            group = slot * 0.66
            bar = group / max(1, series_count)
            series_payload = chart.get("series") or []
            for i, row in enumerate(grid):
                for s_idx, value in enumerate(row):
                    if value is None:
                        continue
                    offset = px + i * slot + (slot - group) / 2 + s_idx * bar
                    wants_label = bool(
                        (series_payload[s_idx] if s_idx < len(series_payload) else {}).get("show_value_labels")
                    )
                    text = f"{value:g}"
                    if horizontal:
                        length = _scale(value) * pw
                        bar_y = py + i * slot + (slot - group) / 2 + s_idx * bar
                        svg.append(
                            f'<rect x="{_fmt(px)}" y="{_fmt(bar_y)}" '
                            f'width="{_fmt(max(1.0, length))}" height="{_fmt(max(1.0, bar * 0.82))}" fill="{colors[s_idx]}"/>'
                        )
                        if wants_label:
                            style = (
                                f"left:{_fmt(px + max(1.0, length) + 8)}px;top:{_fmt(bar_y)}px;"
                                f"width:90px;height:{_fmt(max(1.0, bar * 0.82))}px;"
                                f"justify-content:flex-start;align-items:center;color:#E6E9EF;"
                                f"font-size:{_fmt(value_pt)}px;white-space:nowrap"
                            )
                            html.append(f'<div class="tb" style="{style}">{escape(text)}</div>')
                    else:
                        top = py + ph - _scale(value) * ph
                        svg.append(
                            f'<rect x="{_fmt(offset)}" y="{_fmt(min(top, py + ph))}" '
                            f'width="{_fmt(max(1.0, bar * 0.82))}" height="{_fmt(max(1.0, py + ph - top))}" '
                            f'fill="{colors[s_idx]}"/>'
                        )
                        if wants_label:
                            style = (
                                f"left:{_fmt(offset + bar * 0.82 / 2 - 40)}px;top:{_fmt(top - 22)}px;"
                                f"width:80px;height:20px;"
                                f"justify-content:center;align-items:center;color:#E6E9EF;"
                                f"font-size:{_fmt(value_pt)}px;white-space:nowrap"
                            )
                            html.append(f'<div class="tb" style="{style}">{escape(text)}</div>')

    axis_title = str(((chart.get("value_axis") or {}).get("title")) or "").strip()
    if axis_title:
        # Keynote draws the value-axis name under the axis; the preview has to do the
        # same instead of inventing a caption, or the two outputs disagree.
        style = (
            f"left:{_fmt(px + pw / 2 - 100)}px;top:{_fmt(py + ph + 22)}px;width:200px;height:18px;"
            f"justify-content:center;align-items:center;color:{axis_color};font-size:14px;white-space:nowrap"
        )
        html.append(f'<div class="tb" style="{style}">{escape(axis_title)}</div>')

    label_size = tick_pt
    label_slot = ((ph if horizontal else pw) / max(1, len(categories)))
    for i, name in enumerate(categories):
        slot = label_slot
        if horizontal:
            top = py + i * slot + slot / 2 - 9
            style = (
                f"left:{_fmt(px - left + 6)}px;top:{_fmt(top)}px;width:{_fmt(left - 12)}px;height:18px;"
                f"justify-content:flex-end;align-items:center;color:{axis_color};"
                f"font-size:{_fmt(label_size)}px;white-space:nowrap"
            )
        else:
            left_px = px + i * slot
            style = (
                f"left:{_fmt(left_px)}px;top:{_fmt(py + ph + 4)}px;width:{_fmt(slot)}px;height:18px;"
                f"justify-content:center;align-items:center;color:{axis_color};"
                f"font-size:{_fmt(label_size)}px"
            )
        html.append(f'<div class="tb" style="{style}">{escape(name)}</div>')
    return svg, html


def _luminance(css_color: str) -> float:
    """Relative luminance of a ``#rrggbb`` or ``rgba(...)`` string, 0..1."""
    text = css_color.strip()
    if text.startswith("#"):
        digits = text[1:]
        if len(digits) == 3:
            digits = "".join(ch * 2 for ch in digits)
        if len(digits) < 6:
            return 0.5
        channels = [int(digits[i:i + 2], 16) for i in (0, 2, 4)]
    elif text.lower().startswith("rgba") or text.lower().startswith("rgb"):
        inner = text[text.find("(") + 1: text.rfind(")")]
        parts = [part.strip() for part in inner.split(",")]
        channels = [int(float(part)) for part in parts[:3]]
    else:
        return 0.5

    def _lin(value: float) -> float:
        scaled = value / 255.0
        return scaled / 12.92 if scaled <= 0.04045 else ((scaled + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(channels[0]) + 0.7152 * _lin(channels[1]) + 0.0722 * _lin(channels[2])


def _readable_on(css_color: str) -> str:
    """Black or white label colour for text sitting on ``css_color``."""
    return "#111111" if _luminance(css_color) > 0.45 else "#FFFFFF"


def _with_unit(value: float, unit: str | None) -> str:
    """Format a slice value with the chart's unit, if it has one."""
    if not unit:
        return _fmt(value)
    return f"{_fmt(value)}{unit}" if unit == "%" else f"{_fmt(value)} {unit}"


def _pie_chart(chart: Mapping[str, Any], kind: str, unit: str | None = None) -> tuple[list[str], list[str]]:
    """Render ``pie`` / ``donut`` charts (other chart types stay placeholders)."""
    x, y, width, height = _geometry(chart)
    data = chart.get("data") or {}
    rows = data.get("rows") or []
    values = [
        _num(value.get("number"))
        for value in ((rows[0].get("values") if rows else []) or [])
    ]
    colors = [_color_of(entry.get("fill")) or "#888888" for entry in chart.get("chart_colors") or []]
    total = sum(value for value in values if value > 0)
    radius = min(width, height) / 2
    if not values or total <= 0 or radius <= 0:
        return [], []
    cx, cy = x + width / 2, y + height / 2
    inner = radius * 0.55 if kind == "donut" else 0.0
    series = (chart.get("series") or [{}])[0]
    label_style = (series.get("value_label_text_style") or {})
    chars = label_style.get("character_properties") or {}
    show_labels = bool(series.get("show_value_labels"))
    label_size = _num(chars.get("font_size"), 15.0)
    family = _family(chars.get("font_name"))

    svg: list[str] = []
    html: list[str] = []
    angle = -math.pi / 2
    for index, value in enumerate(values):
        if value <= 0:
            continue
        sweep = 2 * math.pi * value / total
        end = angle + sweep
        color = colors[index % len(colors)] if colors else "#888888"
        svg.append(
            f'<path d="{_arc_path(cx, cy, radius, inner, angle, min(end, angle + 2 * math.pi - 1e-6))}" '
            f'fill="{color}" stroke="none"/>'
        )
        if show_labels:
            mid = angle + sweep / 2
            lx, ly = _polar(cx, cy, (radius + inner) / 2, mid)
            text = _with_unit(value, unit)
            # A slice can be lighter or darker than the declared label colour;
            # pick the readable one per slice instead of trusting the style.
            style = (
                f"left:{_fmt(lx - 60)}px;top:{_fmt(ly - 14)}px;width:120px;height:28px;"
                f"justify-content:center;align-items:center;color:{_readable_on(color)};"
                f"font-size:{_fmt(label_size)}px;font-weight:700;font-family:{family}"
            )
            html.append(f'<div class="tb" style="{style}">{escape(text)}</div>')
        angle = end
    return svg, html


def _placeholder(obj: Mapping[str, Any], kind: str) -> str:
    x, y, width, height = _geometry(obj)
    label = escape(f"{kind} not rendered")
    return (
        f'<g><rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(width)}" height="{_fmt(height)}" '
        f'fill="rgba(255,0,0,0.06)" stroke="rgba(255,0,0,0.55)" stroke-width="1.5" '
        f'stroke-dasharray="6 4"/></g>'
        f'<div class="ph" style="left:{_fmt(x)}px;top:{_fmt(y)}px;width:{_fmt(width)}px;'
        f'height:{_fmt(height)}px">{label}</div>'
    )


_RESOURCE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}


def _data_uri(resource: Mapping[str, Any], filename: str) -> str | None:
    """Turn an embedded Base64 resource into a data URI, or None when it is indirect."""
    inline = resource.get("base64_encoded")
    if isinstance(inline, dict) and isinstance(inline.get("string"), str):
        suffix = (inline.get("filename") or filename).rsplit(".", 1)[-1].lower()
        mime = _RESOURCE_MIME.get(suffix, "image/png")
        return f"data:{mime};base64,{inline['string']}"
    return None


def _image(payload: Mapping[str, Any]) -> str:
    """Render a native image object: mask wrapper plus an <img> carrying the data URI."""
    fx, fy, fw, fh = _geometry(payload)
    resource = payload.get("resource") or {}
    uri = _data_uri(resource, str(payload.get("identifier") or "image.png"))
    alt = escape(str(payload.get("description") or ""))

    mask = payload.get("mask")
    if isinstance(mask, dict):
        mx, my, mw, mh = _geometry(mask) if mask.get("geometry") else (fx, fy, fw, fh)
    else:
        mx, my, mw, mh = fx, fy, fw, fh

    stroke = payload.get("stroke") or {}
    line = stroke.get("line") if isinstance(stroke, dict) else None
    border = ""
    if isinstance(line, dict):
        color = _color_of(line.get("color")) or "rgba(255,255,255,0.35)"
        width = _num(line.get("width"), 2.0)
        border = f"outline:{_fmt(width)}px solid {color};outline-offset:-{_fmt(width)}px;"
    opacity = _num(payload.get("opacity"), 1.0)

    wrapper_style = (
        f"left:{_fmt(mx)}px;top:{_fmt(my)}px;width:{_fmt(mw)}px;height:{_fmt(mh)}px;"
        f"overflow:hidden;{'opacity:' + _fmt(opacity) + ';' if opacity < 1 else ''}{border}"
    )
    shadow = _shadow_css(payload)
    if shadow:
        wrapper_style += f"filter:{shadow};"
    reflect = _reflection_css(payload)
    if reflect:
        wrapper_style += reflect
    if uri is None:
        return (
            f'<div class="img" style="{wrapper_style}"></div>'
            f'<div class="ph" style="left:{_fmt(mx)}px;top:{_fmt(my)}px;width:{_fmt(mw)}px;'
            f'height:{_fmt(mh)}px">image data missing</div>'
        )
    img_style = (
        f"position:absolute;left:{_fmt(fx - mx)}px;top:{_fmt(fy - my)}px;"
        f"width:{_fmt(fw)}px;height:{_fmt(fh)}px;display:block;"
    )
    return (
        f'<div class="img" style="{wrapper_style}">'
        f'<img src="{uri}" alt="{alt}" style="{img_style}"></div>'
    )


def _shadow_css(obj: Mapping[str, Any]) -> str:
    """CSS drop shadow for an object, following Shadow.dropShadow semantics."""
    shadow = obj.get("shadow")
    if not isinstance(shadow, dict):
        return ""
    drop = shadow.get("dropShadow")
    if not isinstance(drop, dict):
        return ""
    import math

    offset = _num(drop.get("offset"), 2.0)
    angle = _num(drop.get("angle"), 270.0)
    radius = _num(drop.get("radius"), 5.0)
    opacity = _num(drop.get("opacity"), 1.0)
    dx = offset * math.cos(math.radians(angle))
    dy = -offset * math.sin(math.radians(angle))
    color = _color_of(drop.get("color")) or "rgba(0,0,0,1)"
    if color.startswith("rgba("):
        rgb = color[5:].rsplit(",", 1)[0]
        color = f"rgba({rgb},{_fmt(opacity)})"
    return f"drop-shadow({_fmt(dx)}px {_fmt(dy)}px {_fmt(radius)}px {color})"


def _reflection_css(obj: Mapping[str, Any]) -> str:
    reflection = obj.get("reflection")
    if not isinstance(reflection, dict):
        return ""
    opacity = _num(reflection.get("opacity"), 1.0)
    return f"-webkit-box-reflect:below 0 linear-gradient(transparent,rgba(255,255,255,{_fmt(opacity)}));"


def _table_cell_text(cell: Mapping[str, Any], x: float, y: float, width: float, height: float) -> str:
    value = cell.get("value")
    if not isinstance(value, str) or not value:
        return ""
    props = cell.get("text_properties") or {}
    chars = props.get("character_properties") or {}
    justify = _ALIGN.get(str(props.get("alignment") or "left"), "flex-start")
    align_items = _VALIGN.get(
        str((cell.get("cell_properties") or {}).get("vertical_alignment") or "center"), "center"
    )
    color = _color_of(chars.get("character_fill")) or "#ffffff"
    font_size = _num(chars.get("font_size"), 18.0)
    weight = 700 if chars.get("bold") else 400
    family = _family(chars.get("font_name"))
    style = (
        f"left:{_fmt(x)}px;top:{_fmt(y)}px;width:{_fmt(width)}px;height:{_fmt(height)}px;"
        f"justify-content:{justify};align-items:{align_items};color:{color};"
        f"font-size:{_fmt(font_size)}px;font-weight:{weight};font-family:{family}"
    )
    return f'<div class="tb" style="{style}">{escape(value)}</div>'


def _table(obj: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Render a native table: cell fills, borders and text."""
    x, y, width, height = _geometry(obj)
    headers = obj.get("column_headers") or []
    columns = int(_num(obj.get("number_of_columns"), len(headers) or 1))
    default_col = _num(obj.get("default_column_width"), width / max(columns, 1))
    col_widths = [
        _num((headers[i] or {}).get("column_width"), default_col) if i < len(headers) else default_col
        for i in range(columns)
    ]
    total = sum(col_widths) or width
    col_widths = [w * width / total for w in col_widths]

    rows = obj.get("content") or []
    row_heights = [_num(row.get("row_height"), 0.0) for row in rows]
    total_height = sum(row_heights)
    if total_height > 0 and abs(total_height - height) > 0.5:
        row_heights = [h * height / total_height for h in row_heights]
    elif total_height <= 0 and rows:
        row_heights = [height / len(rows)] * len(rows)

    # Merge ranges address rows/columns by their stable ids; translate to indices.
    col_lookup = {
        str(h.get("column_identifier")): i
        for i, h in enumerate(headers)
        if isinstance(h, dict) and h.get("column_identifier")
    }
    row_lookup = {
        str(r.get("row_identifier")): i
        for i, r in enumerate(rows)
        if isinstance(r, dict) and r.get("row_identifier")
    }
    covered: set[tuple[int, int]] = set()
    spans: dict[tuple[int, int], tuple[int, int]] = {}
    for merge in obj.get("merges") or []:
        rng = ((merge or {}).get("row_column_id_range") or {})
        r0 = row_lookup.get(str(rng.get("top_left_row_identifier")))
        c0 = col_lookup.get(str(rng.get("top_left_column_identifier")))
        r1 = row_lookup.get(str(rng.get("bottom_right_row_identifier")))
        c1 = col_lookup.get(str(rng.get("bottom_right_column_identifier")))
        if r0 is None or c0 is None or r1 is None or c1 is None:
            continue
        r0, r1 = sorted((r0, r1))
        c0, c1 = sorted((c0, c1))
        spans[(r0, c0)] = (r1 - r0 + 1, c1 - c0 + 1)
        for rr in range(r0, r1 + 1):
            for cc in range(c0, c1 + 1):
                if (rr, cc) != (r0, c0):
                    covered.add((rr, cc))

    svg: list[str] = []
    html: list[str] = []
    cell_rects: list[tuple[int, int, float, float, float, float]] = []
    top = y
    for row_index, row in enumerate(rows):
        row_height = row_heights[row_index] if row_index < len(row_heights) else 0.0
        left = x
        hidden = str(row.get("visibility_state") or "visible") == "hidden"
        cells = [] if hidden else (row.get("cells") or [])
        for col_index, cell in enumerate(cells):
            if col_index >= len(col_widths):
                break
            covered_cell = (row_index, col_index) in covered
            col_width = col_widths[col_index]
            if not covered_cell:
                span_rows, span_cols = spans.get((row_index, col_index), (1, 1))
                draw_w = sum(col_widths[col_index : col_index + span_cols])
                draw_h = sum(row_heights[row_index : row_index + span_rows])
                fill = _color_of((cell.get("cell_properties") or {}).get("fill"))
                if fill:
                    svg.append(
                        f'<rect x="{_fmt(left)}" y="{_fmt(top)}" width="{_fmt(draw_w)}" '
                        f'height="{_fmt(draw_h)}" fill="{fill}"/>'
                    )
                cell_rects.append((row_index, col_index, left, top, draw_w, draw_h))
                html.append(_table_cell_text(cell, left, top, draw_w, draw_h))
            left += col_width
        top += row_height

    visual = obj.get("visual_properties") or {}
    body_strokes = visual.get("body_stroke_properties") or {}
    header_strokes = visual.get("header_row_stroke_properties") or {}
    # Cell borders are drawn per visible cell (not as full-width rules) so a merged
    # range shows one outline with no internal grid lines crossing it.
    grid_color, grid_width, grid_dash = _stroke_line(body_strokes.get("horizontal_border_stroke"))
    if not grid_color:
        grid_color, grid_width, grid_dash = _stroke_line(body_strokes.get("border_stroke"))
    if grid_color:
        for _rr, _cc, cell_x, cell_y, cell_w, cell_h in cell_rects:
            svg.append(
                f'<rect x="{_fmt(cell_x)}" y="{_fmt(cell_y)}" width="{_fmt(cell_w)}" '
                f'height="{_fmt(cell_h)}" fill="none" stroke="{grid_color}" '
                f'stroke-width="{_fmt(grid_width)}"{grid_dash}/>'
            )
    border_color, border_width, border_dash = _stroke_line(body_strokes.get("border_stroke"))
    if border_color:
        svg.append(
            f'<rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(width)}" height="{_fmt(height)}" '
            f'fill="none" stroke="{border_color}" stroke-width="{_fmt(border_width)}"{border_dash}/>'
        )
    header_color, header_width, header_dash = _stroke_line(header_strokes.get("separator_stroke"))
    if header_color and rows:
        svg.append(
            f'<line x1="{_fmt(x)}" y1="{_fmt(y + row_heights[0])}" x2="{_fmt(x + width)}" '
            f'y2="{_fmt(y + row_heights[0])}" stroke="{header_color}" '
            f'stroke-width="{_fmt(header_width)}"{header_dash}/>'
        )
    return svg, html


def _render_slide(
    slide: Mapping[str, Any],
    presets: list[Mapping[str, Any]],
    unsupported: dict[str, int],
) -> tuple[str, int]:
    svg_parts: list[str] = []
    html_parts: list[str] = []
    object_count = 0

    def _emit(kind: str, payload: Mapping[str, Any]) -> None:
        if kind == "textbox":
            markup = _text_box(payload)
            if markup:
                html_parts.append(markup)
        elif kind == "shape":
            markup = _shape(payload)
            if markup:
                svg_parts.append(markup)
        elif kind == "image":
            html_parts.append(_image(payload))
        elif kind == "table":
            table_svg, table_html = _table(payload)
            svg_parts.extend(table_svg)
            html_parts.extend(part for part in table_html if part)
        elif kind == "chart":
            chart_kind = next((key for key in payload if key not in ("type_identifier", "version")), "")
            chart_payload = payload.get(chart_kind) or {}
            if chart_kind in ("pie", "donut") and isinstance(chart_payload, dict):
                chart_ident = str(chart_payload.get("identifier") or payload.get("identifier") or "")
                unit = unit_by_chart.get(chart_ident)
                chart_svg, chart_html = _pie_chart(payload[chart_kind], chart_kind, unit)
                svg_parts.extend(chart_svg)
                html_parts.extend(chart_html)
            elif chart_kind in _CARTESIAN_CHARTS and isinstance(chart_payload, dict):
                chart_svg, chart_html = _native_chart(payload[chart_kind], chart_kind)
                svg_parts.extend(chart_svg)
                html_parts.extend(chart_html)
            else:
                unsupported[kind] = unsupported.get(kind, 0) + 1
                svg_parts.append(_placeholder(chart_payload, chart_kind or kind))
        elif kind == "group":
            for child in payload.get("children") or []:
                child_kind = next((key for key in child if key not in ("type_identifier", "version")), "")
                child_payload = child.get(child_kind)
                if child_kind and isinstance(child_payload, dict):
                    _emit(child_kind, child_payload)
        else:
            unsupported[kind] = unsupported.get(kind, 0) + 1
            svg_parts.append(_placeholder(payload, kind))

    # Pie/donut carry their unit on a sibling caption; collect it before drawing
    # so slice labels can say "55%" instead of a bare "55".
    unit_by_chart: dict[str, str] = {}
    for item in slide.get("contents") or []:
        tb = (item.get("object") or {}).get("textbox")
        if isinstance(tb, dict):
            ident = str(tb.get("identifier") or "")
            text = str((tb.get("text") or {}).get("string") or "")
            if ident.endswith("_unit") and text.startswith("单位："):
                unit_by_chart[ident[: -len("_unit")]] = text.split("单位：", 1)[1].strip()

    for item in slide.get("contents") or []:
        obj = item.get("object") or {}
        kinds = [key for key in obj if key not in ("type_identifier", "version")]
        if not kinds:
            continue
        kind = kinds[0]
        payload = obj.get(kind)
        object_count += 1
        if not isinstance(payload, dict):
            unsupported[kind] = unsupported.get(kind, 0) + 1
            continue
        if kind == "group":
            # Groups carry no paint of their own: children keep absolute geometry.
            for child in payload.get("children") or []:
                child_kind = next((key for key in child if key not in ("type_identifier", "version")), "")
                child_payload = child.get(child_kind)
                if child_kind and isinstance(child_payload, dict):
                    _emit(child_kind, child_payload)
            continue
        _emit(kind, payload)

    size = slide.get("_slide_size") or {}
    width = _num(size.get("width"), 1920.0)
    height = _num(size.get("height"), 1080.0)
    section = (
        f'<section class="slide" style="width:{_fmt(width)}px;height:{_fmt(height)}px;'
        f'background:{_background(presets, slide)}">'
        f'<svg class="vec" viewBox="0 0 {_fmt(width)} {_fmt(height)}" '
        f'width="{_fmt(width)}" height="{_fmt(height)}">{"".join(svg_parts)}</svg>'
        f'{"".join(html_parts)}</section>'
    )
    return section, object_count


_DOCUMENT = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  html, body {{ margin: 0; padding: 0; background: #1a1a1c; }}
  .slide {{ position: relative; overflow: hidden; margin: {gap}px auto; box-shadow: 0 2px 18px rgba(0,0,0,.45); }}
  .vec {{ position: absolute; inset: 0; }}
  .tb {{ position: absolute; display: flex; line-height: 1.25; letter-spacing: .2px;
        white-space: pre-wrap; word-break: break-word; }}
  .ph {{ position: absolute; display: flex; align-items: center; justify-content: center;
        font: 12px {font}; color: rgba(255,90,90,.9); }}
  .img {{ position: absolute; }}
  .img img {{ max-width: none; }}
</style>
</head>
<body>
{slides}
</body>
</html>
"""


def render_keyx_html(
    keyx_path: str | Path,
    out_path: str | Path,
    *,
    title: str | None = None,
    gap: int = 24,
) -> RenderResult:
    """Render every slide of ``keyx_path`` into a single self-contained HTML file.

    Args:
        keyx_path: compiled presentation to read.
        out_path: destination ``.html`` file (parent directories are created).
        title: document title; defaults to ``"<stem> preview"``.
        gap: vertical gap in points between rendered slides.

    Returns:
        :class:`RenderResult` with slide/object counts and unsupported kinds.
    """
    source = Path(keyx_path)
    if not source.exists():
        raise FileNotFoundError(f"KeyFlow presentation not found: {source}")

    with zipfile.ZipFile(source) as archive:
        main = json.loads(archive.read("main.json"))
        presets = (
            json.loads(archive.read("presets.json")) if "presets.json" in archive.namelist() else []
        )

    slide_size = main.get("slide_size") or {}
    slides = main.get("slides") or []
    unsupported: dict[str, int] = {}
    sections: list[str] = []
    object_count = 0
    for slide in slides:
        slide = dict(slide)
        slide["_slide_size"] = slide_size
        section, count = _render_slide(slide, presets, unsupported)
        sections.append(section)
        object_count += count

    document = _DOCUMENT.format(
        title=escape(title or f"{source.stem} preview"),
        gap=gap,
        font=FONT_STACK,
        slides="\n".join(sections),
    )
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(document, encoding="utf-8")
    return RenderResult(
        html_path=destination,
        slide_count=len(slides),
        object_count=object_count,
        unsupported=unsupported,
    )
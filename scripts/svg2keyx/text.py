"""SVG <text> / <tspan> conversion with Keynote baseline calibration and line splitting."""

from __future__ import annotations

from typing import Any

from creator_studio_doc_format.core import (
    AlignmentType,
    CanvasObject,
    CharacterProperties,
    Constituent,
    Geometry,
    Paragraph,
    ParagraphProperties,
    Position,
    Size,
    SlideObject,
    SourceKind,
    Stroke,
    Text,
    Textbox,
    TextRun,
)

from .context import ConvertContext
from .paint import NS, get_attr, parse_color, parse_style, solid_fill, with_alpha
from .transforms import Matrix, apply_point, scale_factor

BASELINE_K = {
    "PingFang SC": 1.0561,
    "PingFang SC|bold": 1.0576,
    "Arial": 0.9147,
    "Arial|bold": 0.9162,
}
DEFAULT_K = 1.0561
CJK_K = 1.0561

FONT_MAP = {
    "SimHei": "PingFang SC",
    "Microsoft YaHei": "PingFang SC",
    "microsoft yahei": "PingFang SC",
    "Helvetica": "Arial",
    "Helvetica Neue": "Arial",
    "sans-serif": "PingFang SC",
}
KNOWN_FONTS = {"PingFang SC", "Arial"}


def _num_val(val: str | None, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(str(val).replace("px", "").strip())
    except ValueError:
        return default


def char_w(ch: str, fs: float) -> float:
    return fs * (1.0 if ord(ch) > 0x2E7F else 0.52)


def text_width_estimate(s: str, fs: float, tracking: float = 0.0) -> float:
    return sum(char_w(c, fs) + tracking * fs for c in s)


def has_cjk(s: str) -> bool:
    return any(ord(c) > 0x2E7F or 0x3000 <= ord(c) <= 0x303F or 0xFF00 <= ord(c) <= 0xFFEF for c in s)


def baseline_k(font: str, bold: bool, text: str = "") -> float:
    k = BASELINE_K.get(f"{font}|bold" if bold else font, BASELINE_K.get(font, DEFAULT_K))
    if has_cjk(text):
        k = max(k, CJK_K)
    return k


def _run_of(
    ctx: ConvertContext,
    text: str,
    font: str,
    color: tuple[float, float, float, float] | None,
    bold: bool,
    tracking: float,
    fs: float,
) -> TextRun:
    style = CharacterProperties(font_size=round(float(fs), 2))
    if font:
        style.font_name = font
        if font not in KNOWN_FONTS:
            ctx.warn_font_once(font, DEFAULT_K)
    if bold:
        style.bold = True
    if tracking:
        style.tracking = round(tracking, 4)
    if color:
        style.character_fill = solid_fill(color)
    return TextRun(string=text, style=style)


def make_textbox(
    ctx: ConvertContext,
    x: float,
    y: float,
    runs: list[tuple[str, str, tuple[float, float, float, float] | None, bool, float, float]],
    fs: float,
    anchor: str = "start",
    bold: bool = False,
    font: str = "PingFang SC",
) -> SlideObject:
    plain = "".join(r[0] for r in runs)
    k = max(baseline_k(r[1], r[3], r[0]) for r in runs) if runs else baseline_k(font, bold)
    top = y - k * fs

    max_tr = max((r[4] for r in runs), default=0.0)
    est = text_width_estimate(plain, fs, max_tr) + fs * 2.5

    if anchor == "middle":
        box_w = max(est, 60.0)
        box_x = x - box_w / 2
        if box_x < 0:
            box_w += box_x * 2
            box_x = 0.0
        align = AlignmentType.CENTER
    elif anchor == "end":
        box_w = max(est, 60.0)
        box_x = x - box_w
        if box_x < 0:
            box_w, box_x = x, 0.0
        align = AlignmentType.RIGHT
    else:
        box_w, box_x = max(est, 60.0), max(0.0, x)
        align = None

    g = Geometry(
        position=Position(x=round(box_x, 2), y=round(top, 2)),
        size=Size(width=round(box_w, 2), height=round(fs * 1.6, 2)),
        width_valid=(anchor == "start"),
        height_valid=False,
    )
    para = Paragraph(contents=[Constituent(run=_run_of(ctx, r[0], r[1], r[2], r[3], r[4], r[5])) for r in runs])
    if align:
        para.style = ParagraphProperties(alignment=align)

    return SlideObject(
        source_kind=SourceKind.USER,
        object=CanvasObject(
            textbox=Textbox(
                geometry=g,
                stroke=Stroke(empty=True),
                text=Text(paragraphs=[para]),
            )
        ),
    )


def emit_text(
    ctx: ConvertContext,
    el: Any,
    op: float,
    inherit: dict[str, Any],
    root_font: str | None,
    matrix: Matrix,
) -> list[SlideObject]:
    """Convert an SVG <text> (and its <tspan> children) into one or more Textbox SlideObjects.

    <tspan> elements with explicit ``x``, ``y``, or non-zero ``dy`` start a new
    positioned line so vertical baseline calibration stays exact in Keynote.
    """
    style_map = parse_style(el)
    scale = scale_factor(matrix)
    fs_attr = get_attr(el, "font-size", style_map)
    base_fs = (_num_val(fs_attr) if fs_attr else (inherit.get("size") or 18.0)) * scale
    fam = (get_attr(el, "font-family", style_map) or inherit.get("font") or root_font or "").strip()
    base_font = FONT_MAP.get(fam, fam) or "PingFang SC"
    w_attr = get_attr(el, "font-weight", style_map) or inherit.get("weight")
    base_bold = w_attr in ("bold", "700", "800", "900")
    ls_attr = get_attr(el, "letter-spacing", style_map)
    base_ls = (_num_val(ls_attr) if ls_attr else (inherit.get("ls") or 0.0)) * scale
    base_fop = _num_val(get_attr(el, "fill-opacity", style_map), 1.0) * op
    f_attr = get_attr(el, "fill", style_map) or inherit.get("fill") or "#000000"
    base_fill = None if f_attr == "none" else with_alpha(parse_color(f_attr), base_fop)
    anchor = get_attr(el, "text-anchor", style_map) or "start"

    cur_x = _num_val(el.get("x"))
    cur_y = _num_val(el.get("y"))

    # Group runs by line: [(line_x, line_y, line_fs, line_anchor, runs)]
    lines: list[tuple[float, float, float, str, list[Any]]] = []
    cur_runs: list[Any] = []
    line_x, line_y, line_fs, line_anchor = cur_x, cur_y, base_fs, anchor

    def flush_line() -> None:
        nonlocal cur_runs
        filtered = [r for r in cur_runs if r[0]]
        if filtered and "".join(r[0] for r in filtered).strip():
            lines.append((line_x, line_y, line_fs, line_anchor, filtered))
        cur_runs = []

    if el.text:
        cur_runs.append((el.text, base_font, base_fill, base_bold, base_ls / base_fs, base_fs))

    for child in list(el):
        ctag = child.tag[len(NS) :] if child.tag.startswith(NS) else child.tag
        if ctag != "tspan":
            continue
        cstyle = parse_style(child)
        has_new_pos = (
            child.get("x") is not None
            or child.get("y") is not None
            or _num_val(child.get("dy"), 0.0) != 0.0
        )
        if has_new_pos and cur_runs:
            flush_line()
        if child.get("x") is not None:
            cur_x = _num_val(child.get("x"))
            line_x = cur_x
        if child.get("y") is not None:
            cur_y = _num_val(child.get("y"))
            line_y = cur_y
        if child.get("dx") is not None:
            cur_x += _num_val(child.get("dx"))
            if has_new_pos:
                line_x = cur_x
        if child.get("dy") is not None:
            cur_y += _num_val(child.get("dy"))
            line_y = cur_y

        txt = "".join(child.itertext())
        if txt:
            cf = (get_attr(child, "font-family", cstyle) or base_font).strip()
            cf = FONT_MAP.get(cf, cf) or base_font
            cw = get_attr(child, "font-weight", cstyle)
            cb = cw in ("bold", "700", "800", "900") or (cw is None and base_bold)
            cfs_raw = get_attr(child, "font-size", cstyle)
            cfs = _num_val(cfs_raw) * scale if cfs_raw else base_fs
            clos_raw = get_attr(child, "letter-spacing", cstyle)
            clos = _num_val(clos_raw) * scale if clos_raw else base_ls
            cfop = _num_val(get_attr(child, "fill-opacity", cstyle), 1.0) * _num_val(get_attr(child, "opacity", cstyle), 1.0) * op
            cfill_attr = get_attr(child, "fill", cstyle)
            # Inherit parent <text> fill when <tspan> does not override fill.
            if cfill_attr is None:
                cfill = base_fill
            elif cfill_attr == "none":
                cfill = None
            else:
                cfill = with_alpha(parse_color(cfill_attr), cfop)
            if has_new_pos:
                line_fs = cfs
                line_anchor = get_attr(child, "text-anchor", cstyle) or anchor
            cur_runs.append((txt, cf, cfill, cb, clos / cfs, cfs))

        if child.tail:
            cur_runs.append((child.tail, base_font, base_fill, base_bold, base_ls / base_fs, base_fs))

    flush_line()

    out: list[SlideObject] = []
    for lx, ly, lfs, lanchor, lruns in lines:
        tx, ty = apply_point(matrix, lx, ly)
        out.append(make_textbox(ctx, tx, ty, lruns, lfs, lanchor, base_bold, base_font))
    return out

"""SVG <text> / <tspan> conversion with dynamic font metrics and line splitting."""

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
from .fonts import DEFAULT_K, baseline_k, find_font_face, measure_line_width, resolve_font
from .paint import NS, get_attr, parse_color, parse_style, solid_fill, with_alpha
from .transforms import Matrix, apply_point, decompose_similarity, rotated_aabb_position, scale_factor


def _num_val(val: str | None, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(str(val).replace("px", "").strip())
    except ValueError:
        return default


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
        if font not in ("PingFang SC", "Arial") and find_font_face(font, bold=bold) is None:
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
    clamp: bool = True,
) -> SlideObject:
    k = max(baseline_k(r[1], r[3], r[0]) for r in runs) if runs else baseline_k(font, bold)
    top = y - k * fs

    # Exact HarfBuzz-measured advance + safety padding to prevent unexpected wrapping
    measured_w = measure_line_width(runs) + fs * 1.2

    if anchor == "middle":
        box_w = max(measured_w, 60.0)
        box_x = x - box_w / 2
        if clamp and box_x < 0:
            box_w += box_x * 2
            box_x = 0.0
        align = AlignmentType.CENTER
    elif anchor == "end":
        box_w = max(measured_w, 60.0)
        box_x = x - box_w
        if clamp and box_x < 0:
            box_w, box_x = x, 0.0
        align = AlignmentType.RIGHT
    else:
        box_w, box_x = max(measured_w, 60.0), max(0.0, x) if clamp else x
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


def _resolve_style(
    ctx: ConvertContext,
    el: Any,
    parent: dict[str, Any],
    scale: float,
    *,
    count_opacity: bool = True,
) -> dict[str, Any]:
    """Resolve one element's text style over its parent's (inner wins).

    ppt-master's canonical authoring puts the real style on the innermost
    <tspan> run (fill/font-size/font-weight) while outer <text>/<tspan>
    carry defaults, so every level must override the previous one.
    """
    style_map = parse_style(el)
    out = dict(parent)

    fam = get_attr(el, "font-family", style_map)
    if fam:
        out["fam"] = fam

    fs_raw = get_attr(el, "font-size", style_map)
    if fs_raw:
        v = str(fs_raw).strip().lower()
        if v.endswith("%"):
            out["fs"] = parent["fs"] * _num_val(v[:-1], 100.0) / 100.0
        elif v.endswith("em"):
            out["fs"] = parent["fs"] * _num_val(v[:-2], 1.0)
        else:
            out["fs"] = _num_val(v, parent["fs"] / scale if scale else parent["fs"]) * scale

    weight = get_attr(el, "font-weight", style_map)
    if weight is not None:
        out["bold"] = str(weight).strip().lower() in ("bold", "bolder", "600", "700", "800", "900")

    ls_raw = get_attr(el, "letter-spacing", style_map)
    if ls_raw is not None:
        out["ls"] = 0.0 if str(ls_raw).strip().lower() == "normal" else _num_val(ls_raw) * scale

    fill = get_attr(el, "fill", style_map)
    if fill is not None:
        out["fill"] = None if fill.strip().lower() == "none" else fill

    alpha = parent["alpha"] * _num_val(get_attr(el, "fill-opacity", style_map), 1.0)
    if count_opacity:
        alpha *= _num_val(get_attr(el, "opacity", style_map), 1.0)
    out["alpha"] = alpha

    anchor = get_attr(el, "text-anchor", style_map)
    if anchor:
        out["anchor"] = anchor.strip().lower()

    if (get_attr(el, "font-style", style_map) or "").strip().lower() in ("italic", "oblique"):
        ctx.report("unsupported-text-style", "斜体暂不支持，已按正体输出")
    if "underline" in (get_attr(el, "text-decoration", style_map) or ""):
        ctx.report("unsupported-text-style", "下划线暂不支持，已忽略")
    return out


def emit_text(
    ctx: ConvertContext,
    el: Any,
    op: float,
    inherit: dict[str, Any],
    root_font: str | None,
    matrix: Matrix,
) -> list[SlideObject]:
    """Convert an SVG <text> (and nested <tspan> runs) into Textbox SlideObjects.

    Styles resolve per run from ancestor <g> -> <text> -> outer <tspan> ->
    inner <tspan>, innermost winning, so ppt-master's canonical nested-tspan
    authoring keeps its real fill/font-size/font-weight instead of falling
    back to the outer defaults.
    """
    scale = scale_factor(matrix)
    weight = inherit.get("weight")
    parent: dict[str, Any] = {
        "fam": inherit.get("font") or root_font or "",
        "fs": (inherit.get("size") or 18.0) * scale,
        "bold": str(weight).strip().lower() in ("bold", "bolder", "600", "700", "800", "900") if weight else False,
        "ls": (inherit.get("ls") or 0.0) * scale,
        "fill": inherit.get("fill") or "#000000",
        "alpha": op,
        "anchor": "start",
    }
    base = _resolve_style(ctx, el, parent, scale, count_opacity=False)

    cur_x = _num_val(el.get("x"))
    cur_y = _num_val(el.get("y"))

    lines: list[tuple[float, float, str, list[Any]]] = []
    cur_runs: list[Any] = []
    line_x, line_y, line_anchor = cur_x, cur_y, base["anchor"]

    def flush_line() -> None:
        nonlocal cur_runs
        filtered = [r for r in cur_runs if r[0]]
        if filtered and "".join(r[0] for r in filtered).strip():
            lines.append((line_x, line_y, line_anchor, filtered))
        cur_runs = []

    def add_run(txt: str | None, style: dict[str, Any]) -> None:
        if not txt:
            return
        font = resolve_font(style["fam"], default="PingFang SC", text=txt) if style["fam"] else "PingFang SC"
        fill = None if style["fill"] is None else with_alpha(parse_color(style["fill"]), style["alpha"])
        fs = style["fs"] or base["fs"]
        cur_runs.append((txt, font, fill, style["bold"], style["ls"] / fs if fs else 0.0, fs))

    def walk(node: Any, style: dict[str, Any]) -> None:
        nonlocal cur_x, cur_y, line_x, line_y, line_anchor
        add_run(node.text, style)
        for child in list(node):
            ctag = child.tag[len(NS) :] if child.tag.startswith(NS) else child.tag
            if ctag == "tspan":
                cstyle = _resolve_style(ctx, child, style, scale)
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
                if has_new_pos:
                    line_anchor = cstyle["anchor"]
                walk(child, cstyle)
            if child.tail:
                add_run(child.tail, style)

    walk(el, base)
    flush_line()

    out: list[SlideObject] = []
    sim = decompose_similarity(matrix)
    for lx, ly, lanchor, lruns in lines:
        line_fs = max(r[5] for r in lruns)
        biggest = max(lruns, key=lambda r: r[5])
        if sim is not None and (abs(sim[1]) > 1e-9 or sim[2]):
            # Build the box unrotated in scaled local space, then place it by
            # its center with a native Geometry.angle (counterclockwise-
            # positive, hence the sign flip vs SVG rotate). This keeps
            # rotated labels (e.g. rotate(-90) axis titles) editable and
            # Magic-Move-interpolatable instead of axis-aligned.
            s, svg_angle, flip = sim
            box = make_textbox(
                ctx, lx * s, ly * s, lruns, line_fs, lanchor, biggest[3], biggest[1],
                clamp=False,
            )
            geo = box.object.textbox.geometry
            bw, bh = geo.size.width, geo.size.height
            cx, cy = apply_point(
                matrix,
                (geo.position.x + bw / 2) / s,
                (geo.position.y + bh / 2) / s,
            )
            bx, by = rotated_aabb_position(cx, cy, bw, bh, svg_angle)
            geo.position = Position(x=round(bx, 2), y=round(by, 2))
            geo.angle = round(-svg_angle % 360.0, 4)
            if flip:
                geo.flip_horizontally = True
            out.append(box)
        else:
            tx, ty = apply_point(matrix, lx, ly)
            out.append(make_textbox(ctx, tx, ty, lruns, line_fs, lanchor, biggest[3], biggest[1]))
    return out

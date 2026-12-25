"""Core SVG -> .keyx deck and page converter."""

from __future__ import annotations

import math
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from creator_studio_doc_format.core import (
    BezierPath,
    CanvasObject,
    Constituent,
    Fill,
    Geometry,
    Image,
    IndirectResource,
    KeynoteTheme,
    KeyxDocument,
    LineEnd,
    Paragraph,
    Position,
    Presentation,
    Rect,
    Resource,
    Shape,
    Size,
    Slide,
    SlideBackground,
    SlideObject,
    SourceKind,
    Stroke,
    Technique,
    Text,
    TextRun,
)
from creator_studio_doc_format.core import Path as ShapePath
from creator_studio_doc_format.validation import validate_document

from .context import ConvertContext
from .magic import expand_frames, load_sidecar, plan_units
from .errors import KeyflowError
from .native_data import convert_native_chart, convert_native_table, extract_json_metadata
from .notes import discover_notes
from .paint import (
    NS,
    NUM_RE,
    XLINK,
    add_resource,
    collect_gradients,
    collect_patterns,
    get_attr,
    gradient_fill,
    image_fill,
    parse_color,
    parse_style,
    resolve_paint,
    solid_fill,
    stroke_obj,
    technique_from_el,
)
from .svgpath import normalize as normalize_path
from .svgpath import shift_path
from .text import emit_text
from .transforms import (
    IDENTITY,
    Matrix,
    apply_point,
    decompose_similarity,
    is_identity,
    multiply,
    parse_transform,
    rotated_aabb_position,
    scale_factor,
)

SKIP_TAGS = {
    "svg",
    "g",
    "defs",
    "symbol",
    "tspan",
    "stop",
    "linearGradient",
    "radialGradient",
    "pattern",
    "clipPath",
    "marker",
    "mask",
    "title",
    "desc",
    "metadata",
    "style",
}


def _tag_name(el: Any) -> str:
    return el.tag[len(NS) :] if el.tag.startswith(NS) else el.tag


def _num(el: Any, key: str, default: float = 0.0) -> float:
    v = el.get(key)
    if v is None or v == "":
        return default
    try:
        return float(str(v).replace("px", "").strip())
    except ValueError:
        return default


def _rect_path(w: float, h: float, rx: float = 0.0, ry: float = 0.0) -> str:
    if rx <= 0 and ry <= 0:
        return f"M 0 0 L {w:.2f} 0 L {w:.2f} {h:.2f} L 0 {h:.2f} Z"
    rx = min(rx or ry, w / 2)
    ry = min(ry or rx, h / 2)
    k = 0.5522847498307936
    kx, ky = rx * k, ry * k
    return (
        f"M {rx:.2f} 0 L {w - rx:.2f} 0 "
        f"C {w - rx + kx:.2f} 0 {w:.2f} {ry - ky:.2f} {w:.2f} {ry:.2f} "
        f"L {w:.2f} {h - ry:.2f} "
        f"C {w:.2f} {h - ry + ky:.2f} {w - rx + kx:.2f} {h:.2f} {w - rx:.2f} {h:.2f} "
        f"L {rx:.2f} {h:.2f} "
        f"C {rx - kx:.2f} {h:.2f} 0 {h - ry + ky:.2f} 0 {h - ry:.2f} "
        f"L 0 {ry:.2f} "
        f"C 0 {ry - ky:.2f} {rx - kx:.2f} 0 {rx:.2f} 0 Z"
    )


def _ellipse_path(rx: float, ry: float) -> str:
    k = 0.5522847498307936
    ox, oy = rx, ry
    return (
        f"M 0 {oy:.3f} "
        f"C 0 {oy - ry * k:.3f} {ox - rx * k:.3f} 0 {ox:.3f} 0 "
        f"C {ox + rx * k:.3f} 0 {2 * ox:.3f} {oy - ry * k:.3f} {2 * ox:.3f} {oy:.3f} "
        f"C {2 * ox:.3f} {oy + ry * k:.3f} {ox + rx * k:.3f} {2 * oy:.3f} {ox:.3f} {2 * oy:.3f} "
        f"C {ox - rx * k:.3f} {2 * oy:.3f} 0 {oy + ry * k:.3f} 0 {oy:.3f} Z"
    )


def _shape_from_d(
    d: str,
    matrix: Matrix,
    *,
    fill: Fill | None = None,
    stroke: Stroke | None = None,
    opacity: float = 1.0,
    head: LineEnd = LineEnd.NONE,
    tail: LineEnd = LineEnd.NONE,
) -> SlideObject:
    sim = decompose_similarity(matrix)
    if sim is not None and (abs(sim[1]) > 1e-9 or sim[2]):
        # Rotation/flip go out as native Geometry.angle/flip_horizontally
        # instead of being baked into path coordinates, so the object stays
        # editable by angle in Keynote and Magic Move can interpolate the
        # rotation. The path keeps its unrotated shape (uniform scale only);
        # position is the rotated AABB top-left, size is pre-rotation.
        scale, svg_angle, flip = sim
        nd, b = normalize_path(d, (scale, 0.0, 0.0, scale, 0.0, 0.0))
        bw = max(b[2] - b[0], 0.5)
        bh = max(b[3] - b[1], 0.5)
        local = shift_path(nd, -b[0], -b[1])
        cx, cy = apply_point(matrix, (b[0] + b[2]) / 2 / scale, (b[1] + b[3]) / 2 / scale)
        bx, by = rotated_aabb_position(cx, cy, bw, bh, svg_angle)
        return _place(
            bx, by, bw, bh, fill=fill, stroke=stroke, path=local, opacity=opacity,
            head=head, tail=tail, angle=-svg_angle, flip=flip,
        )
    nd, b = normalize_path(d, matrix)
    bx, by = b[0], b[1]
    bw = max(b[2] - bx, 0.5)
    bh = max(b[3] - by, 0.5)
    local = shift_path(nd, -bx, -by)
    return _place(
        bx, by, bw, bh, fill=fill, stroke=stroke, path=local, opacity=opacity, head=head, tail=tail
    )


def _place(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: Fill | None = None,
    stroke: Stroke | None = None,
    path: str | None = None,
    opacity: float = 1.0,
    head: LineEnd = LineEnd.NONE,
    tail: LineEnd = LineEnd.NONE,
    angle: float = 0.0,
    flip: bool = False,
) -> SlideObject:
    geo_kw: dict[str, Any] = {}
    if angle:
        # Geometry.angle is counterclockwise-positive (SVG rotate is not).
        geo_kw["angle"] = round(angle % 360.0, 4)
    if flip:
        geo_kw["flip_horizontally"] = True
    kw: dict[str, Any] = {
        "geometry": Geometry(
            position=Position(x=round(x, 2), y=round(y, 2)),
            size=Size(width=round(max(w, 0.05), 2), height=round(max(h, 0.05), 2)),
            **geo_kw,
        ),
        "stroke": stroke or Stroke(empty=True),
    }
    if path:
        kw["path"] = ShapePath(
            bezier=BezierPath(
                path=path,
                space=Rect(
                    position=Position(x=0, y=0),
                    size=Size(width=max(w, 0.05), height=max(h, 0.05)),
                ),
            )
        )
    if fill is not None:
        kw["fill"] = fill
    if head != LineEnd.NONE:
        kw["head"] = head
    if tail != LineEnd.NONE:
        kw["tail"] = tail
    if opacity < 1.0:
        kw["opacity"] = round(opacity, 3)
    return SlideObject(source_kind=SourceKind.USER, object=CanvasObject(shape=Shape(**kw)))


def _covers_page(el: Any, w: float, h: float) -> bool:
    tag = _tag_name(el)
    if tag not in ("rect", "image"):
        return False
    return _num(el, "x") <= 0.5 and _num(el, "y") <= 0.5 and _num(el, "width") >= w - 0.5 and _num(el, "height") >= h - 0.5


def _extract_background(
    ctx: ConvertContext,
    root: Any,
    w: float,
    h: float,
    grads: dict[str, dict[str, Any]],
    patterns: dict[str, str],
    base_dir: str,
) -> tuple[Fill | None, set[int]]:
    """Composite top-level full-page background/decoration layers into Slide.background."""
    layers: list[Any] = []
    for el in root:
        if _tag_name(el) in ("defs", "title", "desc", "metadata"):
            continue
        if not _covers_page(el, w, h):
            break
        if el.get("data-pptx-role") not in ("background", "decoration"):
            break
        layers.append(el)
    if not layers:
        return None, set()

    skip_objs = {id(e) for e in layers}

    def alpha_of(el: Any) -> float:
        st = parse_style(el)
        op = _num(el, "opacity", float(st.get("opacity", 1.0)) if "opacity" in st else 1.0)
        fop = _num(el, "fill-opacity", float(st.get("fill-opacity", 1.0)) if "fill-opacity" in st else 1.0)
        return op * fop

    if len(layers) == 1:
        el = layers[0]
        if _tag_name(el) == "image":
            href = el.get("href") or el.get(XLINK)
            return image_fill(ctx, href, base_dir, technique_from_el(el)), skip_objs
        fa = (get_attr(el, "fill", parse_style(el)) or "").strip()
        if fa.startswith("url("):
            gid = fa[fa.find("#") + 1 : fa.rfind(")")].strip()
            if gid in patterns:
                return image_fill(ctx, patterns[gid], base_dir, Technique.TILE), skip_objs
            _, g = resolve_paint(fa, grads, 1.0)
            return (gradient_fill(g) if g else None), skip_objs

    flats: list[tuple[tuple[float, float, float, float], float]] = []
    for el in layers:
        fa = get_attr(el, "fill", parse_style(el)) or ""
        c = parse_color(fa)
        if c is None:
            return None, set()
        flats.append((c, alpha_of(el)))

    r, g, b, ca = flats[0][0]
    a0 = ca * flats[0][1]
    pr, pg, pb, pa = r * a0, g * a0, b * a0, a0
    for c, al in flats[1:]:
        ea = c[3] * al
        pr = c[0] * ea + pr * (1 - ea)
        pg = c[1] * ea + pg * (1 - ea)
        pb = c[2] * ea + pb * (1 - ea)
        pa = ea + pa * (1 - ea)
    if pa <= 1e-6:
        return None, set()
    return solid_fill((pr / pa, pg / pa, pb / pa, pa)), skip_objs


def _marker_child_points(marker_el: Any) -> tuple[list[tuple[float, float]], Any] | None:
    """Polygon points of a <marker>'s first geometry child (path/polygon/polyline).

    ppt-master's canonical arrowhead is
    ``<marker viewBox="0 0 10 10" refX="10" refY="5" markerWidth="2.5"
    markerHeight="2.5" orient="auto-start-reverse" markerUnits="strokeWidth">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="..."/></marker>``.
    Only straight-segment outlines are supported; anything else returns
    None so the caller can report it instead of silently dropping it.
    """
    for ch in list(marker_el):
        tag = _tag_name(ch)
        if tag == "path":
            d = ch.get("d") or ""
            if re.search(r"[CQASTHVcqasthv]", d):
                return None
            nums = [float(v) for v in NUM_RE.findall(d)]
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            return (pts, ch) if len(pts) >= 3 else None
        if tag in ("polygon", "polyline"):
            nums = [float(v) for v in NUM_RE.findall(ch.get("points", ""))]
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            return (pts, ch) if len(pts) >= 3 else None
    return None


def _marker_line_end(
    marker_el: Any, stroke_c: tuple[float, float, float, float] | None
) -> LineEnd | None:
    """Map a <marker> to a native Keynote line-end decoration, if possible.

    Keynote shapes with an open path carry ``head``/``tail`` decorations
    (filled arrow, circle, diamond, ...) that scale with the stroke width
    and stay editable as one line object. That beats emitting a separate
    triangle sized by the SVG marker viewport: ppt-master's canonical
    marker (markerWidth 2.5, strokeWidth units, stroke 4) yields a 10px
    triangle that looks lost next to the 4px shaft, while Keynote's own
    filled arrow is proportioned to the line.

    Returns None (caller falls back to a separate marker shape) when the
    marker has a fixed orient angle, an unrecognised outline, or an
    explicit fill colour different from the shaft colour (a native
    decoration always takes the line colour).
    """
    orient = (marker_el.get("orient") or "0").strip().lower()
    if orient not in ("auto", "auto-start-reverse"):
        return None
    for ch in list(marker_el):
        tag = _tag_name(ch)
        if tag not in ("path", "polygon", "polyline", "circle", "ellipse", "rect"):
            continue
        child_fill = (get_attr(ch, "fill", parse_style(ch)) or "").strip().lower()
        filled = child_fill not in ("none", "")
        if filled and child_fill not in ("context-stroke", "context-fill"):
            col = parse_color(child_fill)
            if col is not None and stroke_c is not None:
                if any(abs(a - b) > 0.02 for a, b in zip(col[:3], stroke_c[:3], strict=True)):
                    return None
        if tag in ("circle", "ellipse"):
            return LineEnd.FILLED_CIRCLE if filled else LineEnd.OPEN_CIRCLE
        if tag == "rect":
            return LineEnd.FILLED_SQUARE if filled else LineEnd.OPEN_SQUARE
        got = _marker_child_points(marker_el)
        if got is None:
            return None
        pts, _child = got
        # Drop a repeated closing point before counting corners.
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) == 3:
            return LineEnd.FILLED_ARROW if filled else LineEnd.OPEN_ARROW
        if len(pts) == 4:
            return LineEnd.FILLED_DIAMOND if filled else LineEnd.OPEN_ARROW
        if len(pts) == 2:
            return LineEnd.SIMPLE_ARROW
        return None
    return None


def _collect_defs(root: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Collect reusable <defs> elements (by id) and <clipPath> elements."""
    id_map: dict[str, Any] = {}
    clip_map: dict[str, Any] = {}
    for el in root.iter():
        eid = el.get("id")
        if not eid:
            continue
        tag = _tag_name(el)
        if tag == "clipPath":
            clip_map[eid] = el
        elif tag not in ("linearGradient", "radialGradient", "pattern", "stop"):
            id_map[eid] = el
    return id_map, clip_map


def _clip_shape_d(clip_el: Any) -> str | None:
    """Extract a normalized-ready path ``d`` from the first geometry child of a <clipPath>."""
    for ch in list(clip_el):
        tag = _tag_name(ch)
        if tag == "rect":
            x, y, w, h = _num(ch, "x"), _num(ch, "y"), _num(ch, "width"), _num(ch, "height")
            if w > 0 and h > 0:
                return shift_path(_rect_path(w, h, _num(ch, "rx"), _num(ch, "ry")), x, y)
        elif tag in ("circle", "ellipse"):
            cx, cy = _num(ch, "cx"), _num(ch, "cy")
            rx = _num(ch, "r") or _num(ch, "rx")
            ry = _num(ch, "r") or _num(ch, "ry")
            if rx > 0 and ry > 0:
                return shift_path(_ellipse_path(rx, ry), cx - rx, cy - ry)
        elif tag == "path":
            d = ch.get("d")
            if d:
                return d
    return None


_ENTITY_DECL_RE = re.compile(rb"<!ENTITY\b")
_XML_COMMENT_OR_CDATA_RE = re.compile(rb"<!--.*?-->|<!\[CDATA\[.*?\]\]>", re.DOTALL)


def _parse_svg(svg_path: str | os.PathLike[str]) -> ET.Element:
    """Parse an SVG file, rejecting DOCTYPE entity declarations up front.

    ElementTree never fetches external entities, but internal entities can
    still expand exponentially (billion laughs). Normal SVG decks never need
    ENTITY declarations, so refuse the file with a plain-language error
    instead of trying to parse it safely.
    """
    try:
        data = Path(svg_path).read_bytes()
    except OSError as exc:
        raise KeyflowError(
            f"cannot read SVG file: {svg_path} ({exc.strerror or exc})",
            hint="check the file exists and is readable, then retry",
        ) from exc
    # 注释/CDATA 里出现 "<!ENTITY" 只是文本，不算声明，先剔掉再扫描。
    if _ENTITY_DECL_RE.search(_XML_COMMENT_OR_CDATA_RE.sub(b"", data)):
        raise KeyflowError(
            f"refusing to parse SVG with ENTITY declarations (entity-expansion protection): {svg_path}",
            hint="remove the ENTITY declarations from the DOCTYPE and retry",
        )
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise KeyflowError(
            f"cannot parse SVG as XML: {svg_path} ({exc})",
            hint="fix the XML syntax error in this file (the position above points at it) and retry",
        ) from exc


def _unit_meta(el: Any, objs: list[SlideObject]) -> dict[str, Any]:
    """Describe one top-level unit for Magic Move reveal planning."""
    bounds = None
    raw = (el.get("data-pptx-bounds") or "").replace(",", " ").split()
    if len(raw) == 4:
        try:
            bounds = tuple(float(v) for v in raw)
        except ValueError:
            bounds = None
    if bounds is None and objs:
        xs, ys, xe, ye = [], [], [], []
        for obj in objs:
            for kind in ("shape", "textbox", "image", "table", "chart",
                         "group", "connectionLine", "movie", "audio"):
                inner = getattr(obj.object, kind, None)
                if inner is None:
                    continue
                if kind == "chart":
                    inner = next((c for c in vars(inner).values()
                                  if c is not None and hasattr(c, "geometry")), inner)
                geo = getattr(inner, "geometry", None)
                if geo is not None:
                    xs.append(geo.position.x); ys.append(geo.position.y)
                    xe.append(geo.position.x + geo.size.width)
                    ye.append(geo.position.y + geo.size.height)
                break
        if xs:
            bounds = (min(xs), min(ys), max(xe) - min(xs), max(ye) - min(ys))
    return {
        "id": el.get("id"),
        "tag": _tag_name(el),
        "layer": el.get("data-pptx-layer"),
        "role": el.get("data-pptx-role"),
        "placeholder": el.get("data-pptx-placeholder"),
        "bounds": bounds,
    }


def convert_page(
    ctx: ConvertContext,
    svg_path: str | os.PathLike[str],
    slide_index: int = 1,
    *,
    native_charts_and_tables: bool = True,
    units_out: list[tuple[int, int]] | None = None,
    unit_meta_out: list[dict[str, Any]] | None = None,
) -> tuple[float, float, list[SlideObject], Fill | None]:
    """Convert a single SVG file into (width, height, contents, background_fill)."""
    ctx.slide_index = slide_index
    if ctx.project_root is None:
        # 单独调用 convert_page 时，以 SVG 所在目录为图片安全边界。
        ctx.project_root = os.path.dirname(os.path.abspath(svg_path))
    root = _parse_svg(svg_path)
    if any(_tag_name(el) == "style" for el in root.iter()):
        ctx.report("unsupported-css", "<style> 中的 CSS 类样式暂不支持，已忽略")
    raw_vb = root.get("viewBox")
    if raw_vb is None:
        # 通用 SVG 可能没有 viewBox：不报错，记入报告并按 1280x720 兜底。
        ctx.report("missing-viewbox", "SVG has no viewBox; assuming a 1280x720 slide")
        raw_vb = "0 0 1280 720"
    vb = raw_vb.replace(",", " ").split()
    try:
        w, h = float(vb[2]), float(vb[3])
        if len(vb) != 4 or w <= 0 or h <= 0:
            raise ValueError
    except (IndexError, ValueError):
        raise KeyflowError(
            f"malformed viewBox {raw_vb!r} in {svg_path}",
            hint='viewBox should look like viewBox="0 0 1280 720" (min-x min-y width height)',
        ) from None
    root_font = root.get("font-family")
    base_dir = os.path.dirname(os.path.abspath(svg_path))
    grads = collect_gradients(root)
    patterns = collect_patterns(root)
    id_map, clip_map = _collect_defs(root)
    bg_fill, bg_skip = _extract_background(ctx, root, w, h, grads, patterns, base_dir)
    contents: list[SlideObject] = []

    def walk(
        node: Any,
        op_parent: float = 1.0,
        inherit: dict[str, Any] | None = None,
        matrix: Matrix = IDENTITY,
        use_depth: int = 0,
    ) -> None:
        if inherit is None:
            inherit = {
                "font": root_font,
                "size": None,
                "fill": None,
                "stroke": None,
                "weight": None,
                "ls": None,
            }
        for el in list(node):
            if id(el) in bg_skip:
                continue
            tag = _tag_name(el)
            st = parse_style(el)
            el_m = multiply(matrix, parse_transform(el.get("transform")))
            el_op = op_parent * _num(el, "opacity", float(st.get("opacity", 1.0)) if "opacity" in st else 1.0)

            if tag == "g":
                replace_with = (el.get("data-pptx-replace-with") or "").strip().lower()
                if native_charts_and_tables and replace_with in ("table", "chart"):
                    payload = extract_json_metadata(el)
                    if payload is not None:
                        # A single bad native object must never sink the whole
                        # deck: any failure (incl. pydantic ValidationError
                        # from upstream metadata drift) falls back to the SVG
                        # vector rendering and is recorded in the report.
                        try:
                            if replace_with == "table":
                                native_obj = convert_native_table(el, payload, el_m)
                                if native_obj is not None:
                                    contents.append(native_obj)
                                    continue
                            else:
                                native_objs = convert_native_chart(el, payload, el_m)
                                if native_objs is not None:
                                    contents.extend(native_objs)
                                    continue
                        except Exception as exc:  # noqa: BLE001 - deliberate fallback
                            label = "表格" if replace_with == "table" else "图表"
                            ctx.report(
                                "native-fallback",
                                f"原生{label}转换失败（{type(exc).__name__}），已回退为矢量图形",
                            )
                        else:
                            label = "表格" if replace_with == "table" else "图表"
                            ctx.report("native-fallback", f"原生{label}转换失败，已回退为矢量图形")

                nxt = dict(inherit)
                for attr, key, is_num in (
                    ("font-family", "font", False),
                    ("font-size", "size", True),
                    ("fill", "fill", False),
                    ("stroke", "stroke", False),
                    ("font-weight", "weight", False),
                    ("letter-spacing", "ls", True),
                ):
                    v = get_attr(el, attr, st)
                    if v is not None:
                        nxt[key] = _num_val(v) if is_num else v
                walk(el, el_op, nxt, el_m, use_depth)
                continue

            if tag == "use":
                href = (el.get("href") or el.get(XLINK) or "").strip()
                if use_depth >= 8:
                    ctx.report("use-depth-exceeded", f"<use> 引用嵌套超过 8 层，已跳过（href={href!r}）")
                    continue
                if not href.startswith("#"):
                    ctx.report("unsupported-use-reference", f"<use> 外部引用暂不支持，已跳过（href={href!r}）")
                    continue
                if href[1:] not in id_map:
                    ctx.report("missing-use-target", f"<use> 引用的 {href} 不存在，已跳过")
                    continue
                if True:
                    target = id_map[href[1:]]
                    ux, uy = _num(el, "x"), _num(el, "y")
                    use_m = multiply(el_m, (1.0, 0.0, 0.0, 1.0, ux, uy))
                    nxt = dict(inherit)
                    for attr, key, is_num in (
                        ("font-family", "font", False),
                        ("font-size", "size", True),
                        ("fill", "fill", False),
                        ("stroke", "stroke", False),
                        ("font-weight", "weight", False),
                        ("letter-spacing", "ls", True),
                    ):
                        v = get_attr(el, attr, st)
                        if v is not None:
                            nxt[key] = _num_val(v) if is_num else v
                    if _tag_name(target) in ("g", "symbol"):
                        walk(target, el_op, nxt, use_m, use_depth + 1)
                    else:
                        emit(target, _tag_name(target), el_op, nxt, use_m)
                continue

            if tag in SKIP_TAGS or not tag:
                if tag in ("mask", "filter", "foreignObject", "a", "animate", "animateTransform", "set"):
                    ctx.report("unsupported-element", f"<{tag}> 暂不支持，已跳过")
                continue
            if tag not in ("rect", "circle", "ellipse", "line", "polygon", "polyline", "path", "image", "text"):
                ctx.report("unsupported-element", f"<{tag}> 暂不支持，已跳过")
                continue
            emit(el, tag, op_parent, inherit, el_m)

    def _num_val(val: str, default: float = 0.0) -> float:
        try:
            return float(str(val).replace("px", "").strip())
        except ValueError:
            return default

    def native_line_ends(
        el: Any, stroke_c: tuple[float, float, float, float] | None
    ) -> tuple[LineEnd, LineEnd, set[str]]:
        """(tail, head, consumed kinds) for marker-start/marker-end.

        Recognised markers become native Keynote line-end decorations on
        the shaft shape itself, so an arrowed line stays a single editable
        line object. Anything unrecognised is left for emit_markers.
        """
        st = parse_style(el)
        shorthand = get_attr(el, "marker", st)
        ends = {"start": LineEnd.NONE, "end": LineEnd.NONE}
        consumed: set[str] = set()
        for kind in ("start", "end"):
            ref = get_attr(el, f"marker-{kind}", st) or shorthand
            if not ref or "url(" not in ref:
                continue
            mid_id = ref[ref.find("#") + 1 : ref.rfind(")")].strip()
            marker_el = id_map.get(mid_id)
            if marker_el is None or _tag_name(marker_el) != "marker":
                continue
            line_end = _marker_line_end(marker_el, stroke_c)
            if line_end is not None:
                ends[kind] = line_end
                consumed.add(kind)
        return ends["start"], ends["end"], consumed

    def emit_markers(
        el: Any,
        pts: list[tuple[float, float]],
        stroke_c: tuple[float, float, float, float] | None,
        fill_c: tuple[float, float, float, float] | None,
        sw: float,
        op: float,
        skip_kinds: set[str] | None = None,
    ) -> None:
        """Emit <marker> arrowheads for a line/polyline/path (page coords).

        Fallback for markers that cannot become native line-end
        decorations (marker-mid, fixed orient, exotic outlines). Handles
        marker-start/mid/end (and the `marker` shorthand),
        markerUnits=strokeWidth|userSpaceOnUse, viewBox/refX/refY scaling
        and orient=auto|auto-start-reverse|<angle>.
        """
        if len(pts) < 2:
            return
        st = parse_style(el)
        shorthand = get_attr(el, "marker", st)
        specs: list[tuple[str, tuple[float, float], float, str]] = []
        for kind in ("start", "mid", "end"):
            if skip_kinds and kind in skip_kinds:
                continue
            ref = get_attr(el, f"marker-{kind}", st) or shorthand
            if not ref or "url(" not in ref:
                continue
            mid_id = ref[ref.find("#") + 1 : ref.rfind(")")].strip()
            marker_el = id_map.get(mid_id)
            if marker_el is None or _tag_name(marker_el) != "marker":
                ctx.report("unsupported-marker", f"marker #{mid_id} 未找到，已跳过箭头")
                continue
            if kind == "start":
                ang = math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])
                specs.append((mid_id, pts[0], ang, kind))
            elif kind == "end":
                ang = math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0])
                specs.append((mid_id, pts[-1], ang, kind))
            else:
                for i in range(1, len(pts) - 1):
                    ang = math.atan2(pts[i + 1][1] - pts[i - 1][1], pts[i + 1][0] - pts[i - 1][0])
                    specs.append((mid_id, pts[i], ang, kind))

        for mid_id, (px, py), tangent, kind in specs:
            marker_el = id_map[mid_id]
            got = _marker_child_points(marker_el)
            if got is None:
                ctx.report("unsupported-marker", "marker 形状暂不支持（仅直边多边形），已跳过箭头")
                continue
            local_pts, child = got
            vb = [float(v) for v in NUM_RE.findall(marker_el.get("viewBox", ""))]
            vb_x, vb_y, vb_w, vb_h = vb if len(vb) == 4 and vb[2] > 0 and vb[3] > 0 else (0.0, 0.0, 10.0, 10.0)
            unit = sw if (marker_el.get("markerUnits") or "strokeWidth") == "strokeWidth" else 1.0
            sx = _num(marker_el, "markerWidth", 3.0) * unit / vb_w
            sy = _num(marker_el, "markerHeight", 3.0) * unit / vb_h
            ref_x, ref_y = _num(marker_el, "refX"), _num(marker_el, "refY")
            orient = (marker_el.get("orient") or "0").strip().lower()
            if orient == "auto":
                ang = tangent
            elif orient == "auto-start-reverse":
                ang = tangent + math.pi if kind == "start" else tangent
            else:
                try:
                    ang = math.radians(float(orient))
                except ValueError:
                    ang = tangent
            cos_a, sin_a = math.cos(ang), math.sin(ang)
            page_pts = []
            for lx, ly in local_pts:
                dx, dy = (lx - ref_x) * sx, (ly - ref_y) * sy
                page_pts.append((px + dx * cos_a - dy * sin_a, py + dx * sin_a + dy * cos_a))
            child_fill = get_attr(child, "fill", parse_style(child))
            if child_fill and child_fill.strip().lower() == "context-fill":
                col = fill_c or stroke_c
            elif child_fill and child_fill.strip().lower() not in ("context-stroke", "none"):
                col = parse_color(child_fill) or stroke_c
            else:
                col = stroke_c
            if col is None:
                col = (0.0, 0.0, 0.0, 1.0)
            xs = [p[0] for p in page_pts]
            ys = [p[1] for p in page_pts]
            bx, by = min(xs), min(ys)
            bw, bh = max(max(xs) - bx, 0.5), max(max(ys) - by, 0.5)
            cmds = [f"M {page_pts[0][0] - bx:.2f} {page_pts[0][1] - by:.2f}"]
            cmds += [f"L {qx - bx:.2f} {qy - by:.2f}" for qx, qy in page_pts[1:]]
            cmds.append("Z")
            contents.append(_place(bx, by, bw, bh, fill=solid_fill(col), path=" ".join(cmds), opacity=op))

    def emit(el: Any, tag: str, op_parent: float, inherit: dict[str, Any], matrix: Matrix) -> None:
        st = parse_style(el)
        op = _num(el, "opacity", float(st.get("opacity", 1.0)) if "opacity" in st else 1.0) * op_parent
        f_attr = get_attr(el, "fill", st)
        if f_attr is None:
            f_attr = inherit.get("fill")
        s_attr = get_attr(el, "stroke", st)
        if s_attr is None:
            s_attr = inherit.get("stroke")

        fop = float(get_attr(el, "fill-opacity", st, "1.0") or 1.0)
        sop = float(get_attr(el, "stroke-opacity", st, "1.0") or 1.0)
        sw = float(str(get_attr(el, "stroke-width", st, "1.0") or "1.0").replace("px", "")) * scale_factor(matrix)
        dash = get_attr(el, "stroke-dasharray", st)

        fill: Fill | None = None
        fill_c: tuple[float, float, float, float] | None = None
        if f_attr and f_attr.strip().startswith("url("):
            gid = f_attr[f_attr.find("#") + 1 : f_attr.rfind(")")].strip()
            if gid in patterns:
                fill = image_fill(ctx, patterns[gid], base_dir, Technique.TILE)
        if fill is None:
            fill_c, fill_g = resolve_paint(f_attr, grads, fop)
            fill = gradient_fill(fill_g) if fill_g else solid_fill(fill_c)
        stroke_c, _ = resolve_paint(s_attr, grads, sop)
        stroke = stroke_obj(stroke_c, sw, dash) if s_attr else None

        if tag == "rect":
            rw, rh = _num(el, "width"), _num(el, "height")
            if rw <= 0 or rh <= 0:
                return
            rx, ry = _num(el, "rx"), _num(el, "ry")
            x, y = _num(el, "x"), _num(el, "y")
            if is_identity(matrix):
                contents.append(_place(x, y, rw, rh, fill=fill, stroke=stroke, path=_rect_path(rw, rh, rx, ry), opacity=op))
            else:
                d = shift_path(_rect_path(rw, rh, rx, ry), x, y)
                contents.append(_shape_from_d(d, matrix, fill=fill, stroke=stroke, opacity=op))

        elif tag in ("circle", "ellipse"):
            cx, cy = _num(el, "cx"), _num(el, "cy")
            rx = _num(el, "r") or _num(el, "rx")
            ry = _num(el, "r") or _num(el, "ry")
            if rx <= 0 or ry <= 0:
                return
            if is_identity(matrix):
                contents.append(_place(cx - rx, cy - ry, 2 * rx, 2 * ry, fill=fill, stroke=stroke, path=_ellipse_path(rx, ry), opacity=op))
            else:
                d = shift_path(_ellipse_path(rx, ry), cx - rx, cy - ry)
                contents.append(_shape_from_d(d, matrix, fill=fill, stroke=stroke, opacity=op))

        elif tag == "line":
            x1, y1 = apply_point(matrix, _num(el, "x1"), _num(el, "y1"))
            x2, y2 = apply_point(matrix, _num(el, "x2"), _num(el, "y2"))
            # A line is one open-path shape with a stroke (Keynote reads a
            # single straight open segment as a line), so marker arrowheads
            # become its native head/tail decorations instead of separate
            # triangles. The bbox is padded by half the stroke width so a
            # horizontal/vertical line still has a non-degenerate frame.
            tail, head, consumed = native_line_ends(el, stroke_c)
            line_stroke = stroke or stroke_obj(stroke_c or (0.0, 0.0, 0.0, 1.0), sw, dash)
            sim = decompose_similarity(matrix)
            if sim is not None and (abs(sim[1]) > 1e-9 or sim[2]):
                raw_d = (
                    f"M {_num(el, 'x1'):.2f} {_num(el, 'y1'):.2f} "
                    f"L {_num(el, 'x2'):.2f} {_num(el, 'y2'):.2f}"
                )
                contents.append(
                    _shape_from_d(raw_d, matrix, stroke=line_stroke, opacity=op, head=head, tail=tail)
                )
            else:
                pad = max(sw, 0.75) / 2
                bx, by = min(x1, x2) - pad, min(y1, y2) - pad
                bw = max(abs(x2 - x1) + 2 * pad, 0.5)
                bh = max(abs(y2 - y1) + 2 * pad, 0.5)
                d = f"M {x1 - bx:.2f} {y1 - by:.2f} L {x2 - bx:.2f} {y2 - by:.2f}"
                contents.append(
                    _place(bx, by, bw, bh, stroke=line_stroke, path=d, opacity=op, head=head, tail=tail)
                )
            emit_markers(el, [(x1, y1), (x2, y2)], stroke_c, fill_c, sw, op, skip_kinds=consumed)

        elif tag in ("polygon", "polyline"):
            nums = [float(v) for v in NUM_RE.findall(el.get("points", ""))]
            if len(nums) < 4:
                return
            pts = [apply_point(matrix, nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            bx, by = min(xs), min(ys)
            bw = max(max(xs) - bx, 0.5)
            bh = max(max(ys) - by, 0.5)
            cmds = [f"M {pts[0][0] - bx:.2f} {pts[0][1] - by:.2f}"]
            cmds += [f"L {px - bx:.2f} {py - by:.2f}" for px, py in pts[1:]]
            # Only polygons close; a polyline stays an open path so native
            # head/tail decorations can attach to its ends.
            tail = head = LineEnd.NONE
            consumed: set[str] = set()
            if tag == "polygon":
                cmds.append("Z")
            else:
                tail, head, consumed = native_line_ends(el, stroke_c)
            sim = decompose_similarity(matrix)
            if sim is not None and (abs(sim[1]) > 1e-9 or sim[2]):
                raw = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
                raw_cmds = [f"M {raw[0][0]:.2f} {raw[0][1]:.2f}"]
                raw_cmds += [f"L {px:.2f} {py:.2f}" for px, py in raw[1:]]
                if tag == "polygon":
                    raw_cmds.append("Z")
                contents.append(
                    _shape_from_d(
                        " ".join(raw_cmds), matrix, fill=fill, stroke=stroke,
                        opacity=op, head=head, tail=tail,
                    )
                )
            else:
                contents.append(
                    _place(
                        bx, by, bw, bh, fill=fill, stroke=stroke, path=" ".join(cmds),
                        opacity=op, head=head, tail=tail,
                    )
                )
            emit_markers(el, pts, stroke_c, fill_c, sw, op, skip_kinds=consumed)

        elif tag == "path":
            d = el.get("d")
            if not d:
                return
            # Native decorations only display on an open path; a closed
            # path keeps the separate-shape marker fallback.
            tail = head = LineEnd.NONE
            consumed: set[str] = set()
            if not re.search(r"[Zz]", d):
                tail, head, consumed = native_line_ends(el, stroke_c)
            contents.append(
                _shape_from_d(d, matrix, fill=fill, stroke=stroke, opacity=op, head=head, tail=tail)
            )
            nums = [float(v) for v in NUM_RE.findall(d)]
            raw_pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            if len(raw_pts) >= 2:
                emit_markers(
                    el,
                    [apply_point(matrix, qx, qy) for qx, qy in raw_pts],
                    stroke_c,
                    fill_c,
                    sw,
                    op,
                    skip_kinds=consumed,
                )

        elif tag == "image":
            href = el.get("href") or el.get(XLINK)
            fn = add_resource(ctx, href, base_dir)
            if not fn:
                return
            x, y = _num(el, "x"), _num(el, "y")
            iw, ih = _num(el, "width"), _num(el, "height")
            if iw <= 0 or ih <= 0:
                return
            clip_attr = get_attr(el, "clip-path", st) or ""
            if clip_attr.startswith("url("):
                cid = clip_attr[clip_attr.find("#") + 1 : clip_attr.rfind(")")].strip()
                if cid in clip_map:
                    clip_d = _clip_shape_d(clip_map[cid])
                    if clip_d:
                        img_fill = image_fill(ctx, href, base_dir, technique_from_el(el))
                        if img_fill is not None:
                            contents.append(_shape_from_d(clip_d, matrix, fill=img_fill, opacity=op))
                            return
            sim = decompose_similarity(matrix)
            if sim is not None and (abs(sim[1]) > 1e-9 or sim[2]):
                scale, svg_angle, flip = sim
                bw, bh = max(iw * scale, 0.5), max(ih * scale, 0.5)
                cx, cy = apply_point(matrix, x + iw / 2, y + ih / 2)
                bx, by = rotated_aabb_position(cx, cy, bw, bh, svg_angle)
                geo_kw: dict[str, Any] = {"angle": round(-svg_angle % 360.0, 4)}
                if flip:
                    geo_kw["flip_horizontally"] = True
            else:
                x1, y1 = apply_point(matrix, x, y)
                x2, y2 = apply_point(matrix, x + iw, y + ih)
                bx, by = min(x1, x2), min(y1, y2)
                bw, bh = max(abs(x2 - x1), 0.5), max(abs(y2 - y1), 0.5)
                geo_kw = {}
            img = Image(
                geometry=Geometry(
                    position=Position(x=round(bx, 2), y=round(by, 2)),
                    size=Size(width=round(bw, 2), height=round(bh, 2)),
                    **geo_kw,
                ),
                resource=Resource(indirect=IndirectResource(filename=fn)),
            )
            if op < 1.0:
                img.opacity = round(op, 3)
            contents.append(SlideObject(object=CanvasObject(image=img)))

        elif tag == "text":
            contents.extend(emit_text(ctx, el, op, inherit, root_font, matrix))

    # Walk one top-level element at a time so callers (Magic Move) can see
    # which objects belong to which top-level group/element: those are the
    # reveal units. A shim parent keeps walk()'s child semantics unchanged.
    for child in list(root):
        start = len(contents)
        shim = ET.Element("g")
        shim.append(child)
        walk(shim)
        if units_out is not None and len(contents) > start:
            units_out.append((start, len(contents)))
            if unit_meta_out is not None:
                unit_meta_out.append(_unit_meta(child, contents[start:]))

    for i, obj in enumerate(contents):
        ident = f"s{slide_index:02d}-o{i:03d}"
        co = obj.object
        for kind in ("shape", "textbox", "image", "table", "chart", "group", "connectionLine", "movie", "audio"):
            inner = getattr(co, kind, None)
            if inner is not None:
                inner.identifier = ident
                break
    return w, h, contents, bg_fill


def convert_deck(
    src_path: str | os.PathLike[str],
    out_keyx: str | os.PathLike[str],
    *,
    with_notes: bool = True,
    native_charts_and_tables: bool = True,
    allow_external_images: bool = False,
    magic_move: str | None = None,
    magic_move_style: str = "auto",
    magic_move_max_frames: int = 12,
    ctx: ConvertContext | None = None,
) -> tuple[int, int]:
    """Convert a ppt-master project dir, SVG dir, or single SVG file to .keyx.

    By default only images inside the input project directory (or, for a
    single SVG file, its directory) are embedded; references escaping it are
    skipped and recorded in the conversion report. Pass
    ``allow_external_images=True`` to embed images from anywhere on disk.
    """
    src = Path(src_path).resolve()
    out = Path(out_keyx).resolve()

    if src.is_dir():
        svg_dir = src / "svg_output" if (src / "svg_output").is_dir() else src
        svg_files = sorted(p for p in svg_dir.iterdir() if p.is_file() and p.suffix.lower() == ".svg")
        if not svg_files:
            raise KeyflowError(
                f"no .svg files found in directory: {svg_dir}",
                hint="point keyflow at a ppt-master project dir (with svg_output/), "
                "a directory of .svg files, or a single .svg file",
            )
        notes_map = discover_notes(src, svg_files) if with_notes else {}
    elif src.is_file():
        if src.suffix.lower() != ".svg":
            raise KeyflowError(
                f"input file is not an .svg file: {src}",
                hint="pass a .svg file, a directory of .svg files, or a ppt-master project dir",
            )
        svg_files = [src]
        notes_map = {}
    else:
        raise KeyflowError(
            f"input path does not exist: {src}",
            hint="check the path for typos; it should be a ppt-master project dir, "
            "a directory of .svg files, or a single .svg file",
        )

    # 输入校验通过后才建输出目录，避免报错时留下空目录。
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise KeyflowError(
            f"cannot create output directory: {out.parent} ({exc.strerror or exc})",
            hint="choose an output path in a writable directory with -o",
        ) from exc

    if ctx is None:
        ctx = ConvertContext()
    ctx.project_root = str(src if src.is_dir() else src.parent)
    ctx.allow_external_images = allow_external_images
    if magic_move not in (None, "reveal"):
        raise KeyflowError(
            f"--magic-move={magic_move} is not implemented yet",
            hint="use --magic-move (grouped reveal); SMIL sampling is planned",
        )
    pages = []
    page_units: list[list[tuple[int, int]]] = []
    page_metas: list[list[dict[str, Any]]] = []
    for i, svg_file in enumerate(svg_files, 1):
        units: list[tuple[int, int]] = []
        metas: list[dict[str, Any]] = []
        page = convert_page(
            ctx,
            svg_file,
            i,
            native_charts_and_tables=native_charts_and_tables,
            units_out=units if magic_move else None,
            unit_meta_out=metas if magic_move else None,
        )
        pages.append((svg_file.stem, page))
        page_units.append(units)
        page_metas.append(metas)
    sidecar = None
    if magic_move:
        sidecar, sidecar_error = load_sidecar(src if src.is_dir() else src.parent)
        if sidecar_error:
            ctx.report("magic-move-sidecar", sidecar_error)

    def _note_obj(text_str: str | None) -> Text | None:
        if not text_str:
            return None
        paras = [
            Paragraph(contents=[Constituent(run=TextRun(string=line))])
            for line in text_str.splitlines()
        ]
        return Text(paragraphs=paras) if paras else None

    w, h = pages[0][1][0], pages[0][1][1]
    slides: list[Slide] = []
    if magic_move:
        # Plan each page first (static chrome, semantic style, sidecar
        # order), then expand. Per-page cap first, then a whole-deck
        # cap: shrink the per-page cap, and if that is not enough leave
        # later pages unexpanded. All truncation is reported.
        plans = [
            plan_units(page_metas[i], page_w=pages[i][1][0], page_h=pages[i][1][1],
                       style=magic_move_style, sidecar=sidecar, stem=pages[i][0])
            for i in range(len(pages))
        ]

        def _planned_frames(plan: dict[str, Any], cap: int) -> int:
            if not plan["steps"]:
                return 1
            base = 1 if any(u["static"] for u in plan["units"]) else 0
            return min(base + len(plan["steps"]), max(1, cap))

        cap = max(1, magic_move_max_frames)
        while cap > 1 and sum(_planned_frames(pl, cap) for pl in plans) > 200:
            cap -= 1
        total_frames = 0
        merged_pages = 0
        skipped_pages = 0
        page_reports = []
        for i, (stem, (_, ph, contents, bg_fill)) in enumerate(pages):
            units = page_units[i]
            plan = plans[i]
            if not plan["steps"] or total_frames + _planned_frames(plan, cap) > 200:
                if plan["steps"]:
                    skipped_pages += 1
                frames = [contents]
            else:
                frames, merged = expand_frames(
                    contents, units, style=magic_move_style,
                    max_frames=cap, slide_height=ph, plan=plan,
                )
                merged_pages += 1 if merged else 0
            total_frames += len(frames)
            page_reports.append({
                "slide": stem,
                "frames": len(frames),
                "sidecar": plan["sidecar"],
                "units": [
                    {"id": u["id"], "static": u["static"], "reason": u["reason"],
                     "style": u["style"], "order": u["order"]}
                    for u in plan["units"]
                ],
                "reveal_order": [
                    plan["units"][idx]["id"] for step in plan["steps"] for idx in step
                ],
            })
            for fi, frame in enumerate(frames):
                slides.append(
                    Slide(
                        identifier=f"slide-{i + 1}-f{fi}" if len(frames) > 1 else f"slide-{i + 1}",
                        contents=frame,
                        background=SlideBackground(standard=bg_fill) if bg_fill else None,
                        # Notes on the first frame; later frames are its
                        # depth-2 children in the slide navigator.
                        note=_note_obj(notes_map.get(stem)) if fi == 0 else None,
                        depth=1 if fi == 0 else 2,
                    )
                )
        ctx.magic_move = {
            "mode": "reveal",
            "style": magic_move_style,
            "source_slides": len(pages),
            "frames": total_frames,
            "max_frames_per_slide": cap,
            "merged_pages": merged_pages,
            "skipped_pages": skipped_pages,
            "sidecar": sidecar is not None,
            "pages": page_reports,
        }
        if merged_pages or skipped_pages:
            ctx.report(
                "magic-move-truncated",
                f"Magic Move 帧数上限：{merged_pages} 页合并了揭示步，"
                f"{skipped_pages} 页未展开（单页 ≤{cap} 帧、整份 ≤200 页）",
            )
    else:
        slides = [
            Slide(
                identifier=f"slide-{i + 1}",
                contents=contents,
                background=SlideBackground(standard=bg_fill) if bg_fill else None,
                note=_note_obj(notes_map.get(stem)),
            )
            for i, (stem, (_, _, contents, bg_fill)) in enumerate(pages)
        ]

    doc = KeyxDocument(
        resources=dict(ctx.resources),
        payload=Presentation(
            theme=KeynoteTheme(name="White", locale="en_US"),
            slide_size=Size(width=w, height=h),
            slides=slides,
        ),
    )
    try:
        doc.save(str(out), pre_save_hooks=[validate_document])
    except OSError as exc:
        raise KeyflowError(
            f"cannot write output file: {out} ({exc.strerror or exc})",
            hint="check the output directory is writable (and the file is not open elsewhere), then retry",
        ) from exc
    return len(slides), sum(len(s.contents or []) for s in slides)

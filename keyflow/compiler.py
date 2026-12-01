"""Native .keyx compiler built on Apple's creator-studio-doc-format."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

from creator_studio_doc_format.core import (
    RGBA,
    AlignmentType,
    AreaChart,
    BarChart,
    BezierPath,
    BodyStrokeProperties,
    CanvasObject,
    Cell,
    CellProperties,
    CharacterProperties,
    Chart,
    ChartCategoryAxis,
    ChartColor,
    ChartData,
    ChartDataRow,
    ChartDataSource,
    ChartDataValue,
    ChartSeries,
    ChartValueAxis,
    Color,
    ColumnChart,
    ColumnHeader,
    Constituent,
    DonutChart,
    Fill,
    Flavor,
    Geometry,
    Group,
    Gradient,
    KeynoteTheme,
    KeyxDocument,
    LayoutProperties,
    Line,
    LineChart,
    LineEnd,
    Linear,
    OverallProperties,
    Paragraph,
    ParagraphProperties,
    Pattern,
    PieChart,
    PlotDirection,
    Position,
    Presentation,
    Preset,
    Rect,
    Row,
    ScatterChart,
    SeriesValueLabelPosition,
    Shape,
    Size,
    Slide,
    SlideBackground,
    SlideObject,
    StackedBarChart,
    StackedColumnChart,
    Stop,
    Stroke,
    Table,
    TableColumnHeaderKind,
    TableColumnHeaderVisibilityState,
    TableRowKind,
    TableRowVisibilityState,
    Text,
    Textbox,
    TextRun,
    VerticalAlignmentType,
    VisualProperties,
)
from creator_studio_doc_format.core import Path as ShapePath
from creator_studio_doc_format.validation import validate_document

from keyflow.exporter import export_slide_pngs  # noqa: F401 (backward-compat re-export)
from keyflow.layout import (
    BoxRect,
    PlacedBox,
    PlacedChart,
    PlacedEdge,
    PlacedRegionFrame,
    PlacedShape,
    PlacedTable,
    PlacedTextbox,
    ResolvedFrame,
    _text_units,
    resolve_scene,
)
from keyflow.pace import pace_deck
from keyflow.schema import DeckSpec, NodeVariant, StyleConfigSpec, parse_deck, validate_deck
from keyflow.styles import STYLES, StyleSpec
from keyflow.themes import ThemePreset, apply_palette_overrides, contrast_ratio, get_theme, hex_to_rgb_float
from keyflow.tokens import (
    CHART_Y_LABEL_MAX_W_PT,
    CHART_Y_LABEL_MIN_W_PT,
    DEFAULT_ARROW_WIDTH,
    DEFAULT_CARD_CORNER_PX,
    DEFAULT_SUBTITLE_SIZE,
    DEFAULT_TITLE_MAX_SIZE,
    DEFAULT_TITLE_MIN_SIZE,
    MUTED_CARD_ALPHA,
)

from keyflow.objects import OBJECT_RENDERERS
from keyflow.objects.charts import (  # noqa: F401
    _CHART_MODEL_MAP,
    _format_chart_num,
    _make_bezier_shape,
    _make_chart_header_and_legend,
    _make_chart_objects,
    _make_vector_chart_objects,
)
from keyflow.objects.decoration import shadow_model, reflection_model
from keyflow.objects.media import make_image_objects
from keyflow.objects.helpers import (  # noqa: F401
    _ALIGN_MAP,
    _BG_PRESET_ID,
    _UNIT_SPACE,
    _build_background_preset,
    _clip_ray_to_box_edge,
    _endpoints_between_boxes,
    _fill_for_variant,
    _make_box_objects,
    _make_dashed_container,
    _make_open_line_shape,
    _make_solid_card,
    _make_textbox,
    _quad_bezier_extrema,
    _readable_text_rgb,
    _rgba,
    _rgba4,
    _rgba_int,
    _rounded_rect_path,
    _stroke_for_box,
)
from keyflow.objects.table import _make_table_objects  # noqa: F401







def _make_edge_objects(
    slide_prefix: str,
    edge: PlacedEdge,
    box_rects: dict[str, BoxRect],
    theme: ThemePreset,
    *,
    scale: float,
    arrow_base_width: float = DEFAULT_ARROW_WIDTH,
) -> list[SlideObject]:
    pattern = Pattern.MEDIUM_DASH if edge.style == "dashed" else Pattern.SOLID
    outset = round(14.0 * max(0.75, scale), 1)
    p0, p1 = _endpoints_between_boxes(
        box_rects[edge.from_id],
        box_rects[edge.to_id],
        outset=outset,
        curve_pass_through=edge.curve_control,
    )
    objs: list[SlideObject] = [
        _make_open_line_shape(
            f"{slide_prefix}_edge_{edge.id}",
            p0,
            p1,
            color=_rgba(theme.arrow_rgb),
            width=round(arrow_base_width * max(0.78, scale), 1),
            pattern=pattern,
            opacity=edge.opacity,
            curve_pass_through=edge.curve_control,
        )
    ]
    if edge.label and edge.label_rect:
        objs.append(
            _make_textbox(
                f"{slide_prefix}_edge_{edge.id}_label",
                edge.label_rect,
                edge.label,
                font_name=theme.font_body,
                font_size=round(21.0 * max(0.8, scale), 1),
                color=_rgba(theme.subtitle_rgb),
                bold=True,
                opacity=edge.opacity,
            )
        )
    return objs




def _ellipse_unit_path() -> str:
    """Unit-space SVG ellipse path inside [0, 1] x [0, 1]."""
    return "M 0.5,0 A 0.5,0.5 0 1 1 0.4999,0 Z"


def _shape_path_for(shape: PlacedShape) -> str:
    if shape.shape_type == "custom" and shape.svg_path:
        return shape.svg_path
    if shape.shape_type == "ellipse":
        return _ellipse_unit_path()
    if shape.shape_type == "rect":
        return "M 0,0 H 1 V 1 H 0 Z"
    if shape.shape_type == "pill":
        return _rounded_rect_path(shape.rect.w, shape.rect.h, corner_px=min(shape.rect.w, shape.rect.h) / 2.0)
    return _rounded_rect_path(shape.rect.w, shape.rect.h, corner_px=16.0)


def _make_shape_object(slide_prefix: str, shape: PlacedShape, theme: ThemePreset) -> SlideObject:
    fill_rgba = (
        _rgba(hex_to_rgb_float(shape.fill_hex))
        if shape.fill_hex
        else _fill_for_variant(theme, shape.variant, is_subcard=False)
    )
    if shape.border_hex:
        stroke_rgb = _rgba(hex_to_rgb_float(shape.border_hex))
        stroke = Stroke(
            line=Line(
                color=Color(rgba=stroke_rgb),
                width=2.0,
                pattern=Pattern.MEDIUM_DASH if shape.dashed else Pattern.SOLID,
            )
        )
    elif shape.dashed:
        stroke = Stroke(
            line=Line(
                color=Color(rgba=_rgba(theme.group_border_rgb)),
                width=2.0,
                pattern=Pattern.MEDIUM_DASH,
            )
        )
    else:
        stroke = _stroke_for_box(theme, shape.variant, is_subcard=False)

    text_rgba = _rgba(hex_to_rgb_float(shape.color_hex)) if shape.color_hex else _rgba(theme.text_rgb)
    sh = Shape(
        identifier=f"{slide_prefix}_{shape.id}",
        geometry=Geometry(
            position=Position(x=shape.rect.x, y=shape.rect.y),
            size=Size(width=shape.rect.w, height=shape.rect.h),
        ),
        path=ShapePath(bezier=BezierPath(path=_shape_path_for(shape), space=_UNIT_SPACE)),
        fill=Fill(color=Color(rgba=fill_rgba)),
        stroke=stroke,
        opacity=shape.opacity,
        layout_properties=LayoutProperties(vertical_alignment=VerticalAlignmentType.CENTER),
        paragraph_properties=ParagraphProperties(
            alignment=AlignmentType.CENTER,
            character_properties=CharacterProperties(
                font_name=theme.font_body,
                font_size=28.0,
                bold=True,
                character_fill=Fill(color=Color(rgba=text_rgba)),
            ),
        ),
        text=Text(string=shape.label) if shape.label else None,
    )
    if shape.shadow is not None:
        sh.shadow = shadow_model(shape.shadow)
    if shape.reflection is not None:
        sh.reflection = reflection_model(shape.reflection)
    return SlideObject(object=CanvasObject(shape=sh))


def _make_region_frame_objects(
    slide_prefix: str,
    rf: PlacedRegionFrame,
    theme: ThemePreset,
) -> list[SlideObject]:
    objs: list[SlideObject] = [
        _make_dashed_container(
            f"{slide_prefix}_reg_{rf.id}",
            rf.rect,
            theme,
            corner_px=18.0,
        )
    ]
    if rf.title and rf.title_rect:
        objs.append(
            _make_textbox(
                f"{slide_prefix}_reg_{rf.id}_title",
                rf.title_rect,
                rf.title,
                font_name=theme.font_title,
                font_size=22.0,
                color=_rgba(theme.badge_text_rgb),
                bold=True,
                alignment=AlignmentType.LEFT,
            )
        )
    return objs


def _object_rect(obj: CanvasObject) -> tuple[float, float, float, float] | None:
    """Read (x, y, w, h) from any canvas primitive, including nested groups."""
    for attr in ("shape", "textbox", "image", "table", "chart", "group"):
        model = getattr(obj, attr, None)
        geometry = getattr(model, "geometry", None) if model is not None else None
        if geometry is None or geometry.position is None or geometry.size is None:
            continue
        return (
            float(geometry.position.x),
            float(geometry.position.y),
            float(geometry.size.width),
            float(geometry.size.height),
        )
    return None


def _assemble_groups(
    items: list[tuple[int, int, str, list[SlideObject]]],
    parent_of: Mapping[str, str] | None,
    slide_prefix: str,
    *,
    mode: str = "auto",
) -> list[list[SlideObject]]:
    """Fold objects that declare ``parent`` into native .keyx Group objects.

    A group is emitted only when every member is on the slide in this frame: a
    partially revealed cluster stays flat, because a group appears and moves as
    one object.
    """
    if not items or not parent_of or mode == "split":
        return [objs for *_, objs in items]

    objs_of: dict[str, list[SlideObject]] = {oid: objs for _, _, oid, objs in items}
    present = set(objs_of)
    # Grouping is all-or-nothing: only a complete cluster becomes one object, so a
    # frame that reveals members one by one keeps them flat until the last arrives.
    declared: dict[str, list[str]] = {}
    for oid, pid in parent_of.items():
        if pid:
            declared.setdefault(pid, []).append(oid)
    children: dict[str, list[str]] = {
        pid: [kid for kid in kids if kid in present]
        for pid, kids in declared.items()
        if pid in present and all(kid in present for kid in kids)
    }
    if not children:
        return [objs for *_, objs in items]

    def build(pid: str, stack: frozenset[str]) -> list[SlideObject] | None:
        if pid in stack:
            return None
        kids = [k for k in children.get(pid, []) if k not in stack]
        if not kids:
            return None
        members: list[SlideObject] = list(objs_of.get(pid, []))
        for kid in kids:
            nested = build(kid, stack | {pid}) if kid in children else None
            members.extend(nested if nested else objs_of.get(kid, []))
        if len(members) < 2:
            return None
        rects = [r for r in (_object_rect(so.object) for so in members) if r is not None]
        if not rects:
            return None
        x0 = min(r[0] for r in rects)
        y0 = min(r[1] for r in rects)
        x1 = max(r[0] + r[2] for r in rects)
        y1 = max(r[1] + r[3] for r in rects)
        return [
            SlideObject(
                object=CanvasObject(
                    group=Group(
                        identifier=f"{slide_prefix}_{pid}_group",
                        geometry=Geometry(
                            position=Position(x=x0, y=y0),
                            size=Size(width=x1 - x0, height=y1 - y0),
                        ),
                        children=[so.object for so in members],
                    )
                )
            )
        ]

    roots = [pid for pid in children if parent_of.get(pid) not in children]
    built = {pid: build(pid, frozenset()) for pid in roots}
    roots = [pid for pid in roots if built.get(pid)]
    if not roots:
        return [objs for *_, objs in items]

    consumed: set[str] = set()

    def mark(pid: str) -> None:
        for kid in children.get(pid, []):
            consumed.add(kid)
            mark(kid)

    for pid in roots:
        mark(pid)
    first_index = {}
    for idx, (_, _, oid, _) in enumerate(items):
        for pid in roots:
            if oid == pid or oid in _descendants(children, pid):
                first_index.setdefault(pid, idx)

    out: list[list[SlideObject]] = []
    emitted: set[str] = set()
    for idx, (_, _, oid, objs) in enumerate(items):
        for pid in roots:
            if first_index.get(pid) == idx and pid not in emitted:
                out.append(built[pid])  # type: ignore[arg-type]
                emitted.add(pid)
        if oid in consumed and oid not in roots:
            continue
        if oid in roots:
            continue
        out.append(objs)
    return out


def _descendants(children: Mapping[str, list[str]], pid: str) -> set[str]:
    out: set[str] = set()
    stack = list(children.get(pid, []))
    while stack:
        cur = stack.pop()
        if cur in out:
            continue
        out.add(cur)
        stack.extend(children.get(cur, []))
    return out


def _render_slide(
    slide_num: int,
    frame: ResolvedFrame,
    theme: ThemePreset,
    bg: SlideBackground,
    *,
    style_config: StyleConfigSpec | None = None,
    asset_root: str | Path | None = None,
    parent_of: Mapping[str, str] | None = None,
    style: StyleSpec | None = None,
) -> Slide:
    slide_prefix = f"s{slide_num}"
    contents: list[SlideObject] = []
    title_max = style_config.title_max_size if (style_config and style_config.title_max_size is not None) else DEFAULT_TITLE_MAX_SIZE
    sub_size = style_config.subtitle_size if (style_config and style_config.subtitle_size is not None) else DEFAULT_SUBTITLE_SIZE
    corner_px = (
        style_config.card_corner_px
        if (style_config and style_config.card_corner_px is not None)
        else (theme.card_corner_px if theme.card_corner_px is not None else DEFAULT_CARD_CORNER_PX)
    )
    arrow_w = style_config.arrow_width if (style_config and style_config.arrow_width is not None) else DEFAULT_ARROW_WIDTH


    if frame.title_rect is not None:
        box_title_cap = min(title_max, frame.title_rect.h * 0.75)
        title_size = round(min(box_title_cap, max(min(DEFAULT_TITLE_MIN_SIZE, box_title_cap), (frame.title_rect.w - 80.0) / max(1.0, _text_units(frame.title) * 0.56))), 1)
        contents.append(
            _make_textbox(
                f"{slide_prefix}_title",
                frame.title_rect,
                frame.title,
                font_name=theme.font_title,
                font_size=title_size,
                color=_rgba(theme.title_rgb),
                bold=True,
            )
        )

    if frame.subtitle and frame.subtitle_rect:
        contents.append(
            _make_textbox(
                f"{slide_prefix}_subtitle",
                frame.subtitle_rect,
                frame.subtitle,
                font_name=theme.font_body,
                font_size=sub_size,
                color=_rgba(theme.subtitle_rgb),
                bold=False,
            )
        )

    for rf in frame.region_frames:
        contents.extend(_make_region_frame_objects(slide_prefix, rf, theme))

    connector_rects: dict[str, BoxRect] = {}
    layered_items: list[tuple[int, int, str, list[SlideObject]]] = []
    seq = 0
    for shape in frame.shapes:
        sh_obj = _make_shape_object(slide_prefix, shape, theme)
        if getattr(shape, "rotation", 0.0) and sh_obj.object.shape is not None:
            sh_obj.object.shape.geometry.angle = float(shape.rotation)
        layered_items.append((getattr(shape, "z_index", 0), seq, shape.id, [sh_obj]))
        seq += 1
        connector_rects[shape.id] = shape.rect

    for chart in frame.charts:
        layered_items.append((getattr(chart, "z_index", 0), seq, chart.id, _make_chart_objects(slide_prefix, chart, theme)))
        seq += 1
        connector_rects[chart.id] = chart.rect

    for table in frame.tables:
        layered_items.append((getattr(table, "z_index", 0), seq, table.id, _make_table_objects(slide_prefix, table, theme)))
        seq += 1
        connector_rects[table.id] = table.rect

    for image in getattr(frame, "images", ()):
        image_objs = make_image_objects(slide_prefix, image, theme, base_dir=asset_root)
        layered_items.append((getattr(image, "z_index", 0), seq, image.id, image_objs))
        seq += 1
        connector_rects[image.id] = image.rect

    for tb in frame.textboxes:
        # Style typography fills in what the object left open; explicit wins.
        eff_font = tb.font_name
        eff_tracking = tb.tracking
        eff_leading = tb.line_spacing
        if style is not None:
            typo = style.typography
            scale = style.type_scale
            if len(scale) > 1:
                title_tier = scale[1]
            else:
                title_tier = scale[0] if scale else 0.0
            is_title = tb.font_size >= title_tier
            if eff_leading is None:
                eff_leading = typo.line_spacing
            if eff_tracking is None:
                eff_tracking = typo.title_tracking if is_title else typo.body_tracking
            if eff_font is None and is_title and typo.title_font:
                eff_font = typo.title_font
        t_color = _rgba(hex_to_rgb_float(tb.color_hex)) if tb.color_hex else _rgba(theme.text_rgb)
        t_fill = Fill(color=Color(rgba=_rgba(hex_to_rgb_float(tb.fill_hex)))) if tb.fill_hex else None
        tb_obj = _make_textbox(
            f"{slide_prefix}_{tb.id}",
            tb.rect,
            tb.text,
            font_name=eff_font or theme.font_body,
            font_size=tb.font_size,
            color=t_color,
            bold=tb.bold,
            italic=getattr(tb, "italic", False),
            opacity=tb.opacity,
            fill=t_fill,
            alignment=_ALIGN_MAP.get(tb.align, AlignmentType.CENTER),
            tracking=eff_tracking,
            line_spacing=eff_leading,
        )
        if getattr(tb, "shadow", None) is not None and tb_obj.object.textbox is not None:
            tb_obj.object.textbox.shadow = shadow_model(tb.shadow)
        if getattr(tb, "reflection", None) is not None and tb_obj.object.textbox is not None:
            tb_obj.object.textbox.reflection = reflection_model(tb.reflection)
        runs = getattr(tb, "runs", ())
        if runs and tb_obj.object.textbox is not None:
            tb_obj.object.textbox.text = Text(
                text_runs=[
                    TextRun(
                        string=run.text,
                        style=CharacterProperties(
                            font_name=tb.font_name or theme.font_body,
                            font_size=float(run.font_size or tb.font_size),
                            bold=bool(tb.bold if run.bold is None else run.bold),
                            **(
                                {"italic": True}
                                if (run.italic if run.italic is not None else getattr(tb, "italic", False))
                                else {}
                            ),
                            **(
                                {"tracking": float(run.tracking if run.tracking is not None else tb.tracking)}
                                if (run.tracking if run.tracking is not None else getattr(tb, "tracking", None)) is not None
                                else {}
                            ),
                            character_fill=Fill(
                                color=Color(
                                    rgba=_rgba(hex_to_rgb_float(run.color_hex))
                                    if run.color_hex
                                    else t_color
                                )
                            ),
                        ),
                    )
                    for run in runs
                ]
            )
        if getattr(tb, "rotation", 0.0) and tb_obj.object.textbox is not None:
            tb_obj.object.textbox.geometry.angle = float(tb.rotation)
        layered_items.append((getattr(tb, "z_index", 0), seq, tb.id, [tb_obj]))
        seq += 1
        connector_rects[tb.id] = tb.rect

    caption_color = _rgba(theme.arrow_rgb)
    for box in frame.boxes:
        objs, _ = _make_box_objects(
            slide_prefix,
            box,
            theme,
            scale=frame.scale,
            caption_color=caption_color,
            corner_base_px=corner_px,
        )
        if getattr(box, "rotation", 0.0):
            for s_obj in objs:
                if s_obj.object.shape is not None:
                    s_obj.object.shape.geometry.angle = float(box.rotation)
                elif s_obj.object.textbox is not None:
                    s_obj.object.textbox.geometry.angle = float(box.rotation)
        layered_items.append((getattr(box, "z_index", 0), seq, box.id, objs))
        seq += 1
        connector_rects[box.id] = box.rect

    layered_items.sort(key=lambda item: (item[0], item[1]))
    for item_objs in _assemble_groups(
        layered_items, parent_of, slide_prefix, mode=getattr(frame, "grouping", "auto")
    ):
        contents.extend(item_objs)

    for edge in frame.edges:
        if edge.from_id in connector_rects and edge.to_id in connector_rects:
            contents.extend(
                _make_edge_objects(
                    slide_prefix,
                    edge,
                    connector_rects,
                    theme,
                    scale=frame.scale,
                    arrow_base_width=arrow_w,
                )
            )

    return Slide(
        background=bg,
        contents=contents,
        depth=frame.depth,
        note=Text(string=frame.notes) if frame.notes else None,
    )


def _merge_style_config(
    deck_sc: StyleConfigSpec | None,
    scene_sc: StyleConfigSpec | None,
) -> StyleConfigSpec | None:
    if deck_sc is None and scene_sc is None:
        return None
    return StyleConfigSpec(
        title_max_size=(
            scene_sc.title_max_size if (scene_sc and scene_sc.title_max_size is not None)
            else (deck_sc.title_max_size if deck_sc else None)
        ),
        subtitle_size=(
            scene_sc.subtitle_size if (scene_sc and scene_sc.subtitle_size is not None)
            else (deck_sc.subtitle_size if deck_sc else None)
        ),
        card_corner_px=(
            scene_sc.card_corner_px if (scene_sc and scene_sc.card_corner_px is not None)
            else (deck_sc.card_corner_px if deck_sc else None)
        ),
        arrow_width=(
            scene_sc.arrow_width if (scene_sc and scene_sc.arrow_width is not None)
            else (deck_sc.arrow_width if deck_sc else None)
        ),
    )


def _apply_slide_overrides(slides: list[Slide], overrides: Mapping[str, Any]) -> None:
    """Apply per-object patch overrides (keyed by object identifier) without modifying compiler code."""
    for slide in slides:
        for item in slide.contents:
            target = item.object.shape or item.object.textbox or item.object.table or item.object.chart
            if target is None or not getattr(target, "identifier", None):
                continue
            patch = overrides.get(target.identifier)
            if not isinstance(patch, Mapping):
                continue
            geom = getattr(target, "geometry", None)
            if geom is not None:
                if "x" in patch:
                    geom.position.x = float(patch["x"])
                if "y" in patch:
                    geom.position.y = float(patch["y"])
                if "w" in patch:
                    geom.size.width = max(10.0, float(patch["w"]))
                if "h" in patch:
                    geom.size.height = max(10.0, float(patch["h"]))
                if "dx" in patch:
                    geom.position.x += float(patch["dx"])
                if "dy" in patch:
                    geom.position.y += float(patch["dy"])
                if "dw" in patch:
                    geom.size.width = max(10.0, geom.size.width + float(patch["dw"]))
                if "dh" in patch:
                    geom.size.height = max(10.0, geom.size.height + float(patch["dh"]))
            if "opacity" in patch and hasattr(target, "opacity"):
                target.opacity = max(0.0, min(1.0, float(patch["opacity"])))
            if "font_size" in patch and (item.object.shape is not None or item.object.textbox is not None):
                fs = float(patch["font_size"])
                sh = item.object.shape or item.object.textbox
                if getattr(sh, "paragraph_properties", None) and sh.paragraph_properties.character_properties:
                    sh.paragraph_properties.character_properties.font_size = fs
                if getattr(sh, "text", None) and getattr(sh.text, "paragraphs", None):
                    for para in sh.text.paragraphs:
                        if para.style and para.style.character_properties:
                            para.style.character_properties.font_size = fs


def _render_cover_slide(
    deck: DeckSpec,
    theme: ThemePreset,
    bg: SlideBackground,
    *,
    style_config: StyleConfigSpec | None = None,
) -> Slide:
    """Render an editorial cover slide with generous whitespace, optional kicker, accent bar, and meta footer."""
    cover = deck.cover
    assert cover is not None
    w = float(deck.slide_width)
    h = float(deck.slide_height)
    is_center = cover.align == "center"
    para_align = AlignmentType.CENTER if is_center else AlignmentType.LEFT
    margin_x = 140.0
    content_w = w - 2.0 * margin_x if is_center else min(1320.0, w - 2.0 * margin_x)
    content_x = (w - content_w) / 2.0 if is_center else margin_x

    title_txt = (cover.title or deck.title).strip()
    subtitle_txt = (
        cover.subtitle.strip()
        if cover.subtitle
        else (deck.story_model.core_question.strip() if (deck.story_model and deck.story_model.core_question) else "")
    )
    kicker_txt = cover.kicker.strip() if cover.kicker else ""
    meta_txt = cover.meta.strip() if cover.meta else ""

    max_title_sz = float(style_config.title_max_size) if (style_config and style_config.title_max_size is not None) else 72.0
    title_sz = min(max_title_sz, 72.0) if len(title_txt) <= 22 else (60.0 if len(title_txt) <= 38 else 50.0)
    title_lines = max(1, int((len(title_txt) * title_sz * 0.72) // max(content_w, 400.0)) + 1)
    title_h = max(96.0, title_lines * title_sz * 1.24)

    block_y = round(h * 0.30, 1)
    contents: list[SlideObject] = []

    # Subtle decorative background geometric ring on the right for asymmetrical editorial balance
    if not is_center:
        ring_sz = round(h * 0.54, 1)
        contents.append(
            SlideObject(
                object=CanvasObject(
                    shape=Shape(
                        identifier="cover_deco_ring",
                        geometry=Geometry(
                            position=Position(x=w - ring_sz * 0.62, y=(h - ring_sz) / 2.0),
                            size=Size(width=ring_sz, height=ring_sz),
                        ),
                        path=ShapePath(bezier=BezierPath(path="M 0.5,0 A 0.5,0.5 0 1 1 0.4999,0 Z")),
                        fill=Fill(color=Color(rgba=_rgba(theme.accent_border_rgb, 0.05))),
                        stroke=Stroke(line=Line(color=Color(rgba=_rgba(theme.accent_border_rgb, 0.22)), width=1.5, pattern=Pattern.SOLID)),
                        opacity=1.0,
                    )
                )
            )
        )

    cur_y = block_y
    if kicker_txt:
        contents.append(
            _make_textbox(
                "cover_kicker",
                BoxRect(content_x, cur_y, content_w, 34.0),
                kicker_txt,
                font_name=theme.font_body,
                font_size=20.0,
                color=_rgba(theme.accent_text_rgb),
                bold=True,
                alignment=para_align,
            )
        )
        cur_y += 46.0

    contents.append(
        _make_textbox(
            "cover_title",
            BoxRect(content_x, cur_y, content_w, title_h),
            title_txt,
            font_name=theme.font_title,
            font_size=title_sz,
            color=_rgba(theme.title_rgb),
            bold=True,
            alignment=para_align,
        )
    )
    cur_y += title_h + 22.0

    if subtitle_txt:
        sub_h = 84.0 if len(subtitle_txt) > 45 else 48.0
        contents.append(
            _make_textbox(
                "cover_subtitle",
                BoxRect(content_x, cur_y, content_w, sub_h),
                subtitle_txt,
                font_name=theme.font_body,
                font_size=28.0,
                color=_rgba(theme.subtitle_rgb),
                bold=False,
                alignment=para_align,
            )
        )
        cur_y += sub_h + 12.0

    if cover.accent_bar:
        if is_center:
            bar_w = 120.0
            contents.append(
                _make_solid_card(
                    "cover_accent_bar",
                    BoxRect((w - bar_w) / 2.0, block_y - 24.0, bar_w, 5.0),
                    fill_rgb=_rgba(theme.accent_border_rgb),
                    stroke=Stroke(empty=True),
                    corner_px=2.5,
                )
            )
        else:
            bar_h = max(80.0, cur_y - block_y - 12.0)
            contents.append(
                _make_solid_card(
                    "cover_accent_bar",
                    BoxRect(content_x - 28.0, block_y + 4.0, 6.0, bar_h),
                    fill_rgb=_rgba(theme.accent_border_rgb),
                    stroke=Stroke(empty=True),
                    corner_px=3.0,
                )
            )

    if meta_txt:
        footer_y = h - 130.0
        contents.append(
            _make_open_line_shape(
                "cover_divider",
                (content_x, footer_y - 16.0),
                (content_x + min(content_w, 520.0), footer_y - 16.0),
                color=_rgba(theme.card_border_rgb, 0.5),
                width=1.2,
                pattern=Pattern.SOLID,
                head=LineEnd.NONE,
            )
        )
        contents.append(
            _make_textbox(
                "cover_meta",
                BoxRect(content_x, footer_y, content_w, 34.0),
                meta_txt,
                font_name=theme.font_body,
                font_size=18.0,
                color=_rgba(theme.sublabel_rgb),
                bold=False,
                alignment=para_align,
            )
        )

    return Slide(
        background=bg,
        contents=contents,
        depth=0,
        note=Text(string=subtitle_txt or title_txt),
    )


def compile_deck(
    deck_or_raw: DeckSpec | dict[str, Any],
    output_path: str | Path,
    *,
    theme_override: str | None = None,
    overrides: Mapping[str, Any] | str | Path | None = None,
    asset_root: str | Path | None = None,
) -> Path:
    """Validate, pace if needed, lay out, and compile a KeyFlow deck specification into a .keyx file."""
    if isinstance(deck_or_raw, dict):
        validation = validate_deck(deck_or_raw)
        if not validation.valid:
            raise ValueError("Invalid storyboard:\n- " + "\n- ".join(validation.errors))
        materialized = pace_deck(deck_or_raw, overwrite_existing=False)
        deck = parse_deck(materialized)
    else:
        deck = deck_or_raw

    base_theme = apply_palette_overrides(get_theme(theme_override or deck.theme), deck.palette)
    presets: list[Preset] = [_build_background_preset(base_theme, _BG_PRESET_ID)]
    seen_preset_ids: set[str] = {_BG_PRESET_ID}
    default_bg = SlideBackground(standard=Fill(preset_identifier=_BG_PRESET_ID))

    slides: list[Slide] = []
    slide_counter = 1
    if deck.cover is not None and deck.cover.enabled:
        slides.append(_render_cover_slide(deck, base_theme, default_bg, style_config=deck.style_config))
        slide_counter = 2
    for scene in deck.scenes:
        scene_theme = apply_palette_overrides(base_theme, scene.palette)
        if scene.palette and any(k in scene.palette for k in ("bg_hex", "bg_gradient_end_hex")):
            bg_id = f"{_BG_PRESET_ID}_{scene.id}"
            if bg_id not in seen_preset_ids:
                presets.append(_build_background_preset(scene_theme, bg_id))
                seen_preset_ids.add(bg_id)
            scene_bg = SlideBackground(standard=Fill(preset_identifier=bg_id))
        else:
            scene_bg = default_bg

        resolved_frames = resolve_scene(
            scene,
            deck.slide_width,
            deck.slide_height,
        )
        eff_style = _merge_style_config(deck.style_config, scene.style_config)
        style_spec = STYLES.get(deck.style) if deck.style else None
        for frame in resolved_frames:
            slides.append(
                _render_slide(
                    slide_counter,
                    frame,
                    scene_theme,
                    scene_bg,
                    style_config=eff_style,
                    asset_root=asset_root,
                    style=style_spec,
                    parent_of={
                        obj.id: str(obj.parent)
                        for obj in scene.objects
                        if getattr(obj, "parent", None)
                    },
                )
            )
            slide_counter += 1

    if overrides is not None:
        if isinstance(overrides, (str, Path)):
            ov_path = Path(overrides)
            ov_map = json.loads(ov_path.read_text(encoding="utf-8"))
        else:
            ov_map = overrides
        if isinstance(ov_map, Mapping):
            _apply_slide_overrides(slides, ov_map)

    doc = KeyxDocument(
        payload=Presentation(
            theme=KeynoteTheme(name="White", locale="en_US"),
            slide_size=Size(width=deck.slide_width, height=deck.slide_height),
            slides=slides,
        ),
        presets=presets,
    )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out, pre_save_hooks=[validate_document])
    return out


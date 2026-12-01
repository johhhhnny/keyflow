"""Freeform canvas layout solver and chart/table slot partitioning."""

from __future__ import annotations

import math
from typing import Any

from keyflow.layouts.types import (
    BoxRect,
    PlacedBox,
    PlacedChart,
    PlacedChartSeries,
    PlacedEdge,
    PlacedImage,
    PlacedReflection,
    PlacedRegionFrame,
    PlacedRun,
    PlacedShadow,
    PlacedShape,
    PlacedTable,
    PlacedTextbox,
    ResolvedFrame,
    _text_units,
)
from keyflow.schema import CanvasObjectSpec, ChartSpec, FrameSpec, RegionSpec, SceneSpec


def _compute_chart_axis_bounds(chart: ChartSpec) -> tuple[float | None, float | None]:
    """Compute locked (axis_min, axis_max) across all series so progressive frames never jump scale."""
    if chart.chart_type in ("pie", "donut"):
        return chart.axis_min, chart.axis_max

    if chart.chart_type == "waterfall":
        vals = list(chart.series[0].values) if chart.series else []
        running = 0.0
        levels: list[float] = [0.0]
        total_kw = ("总计", "合计", "期末", "total", "net", "ending")
        for idx, v in enumerate(vals):
            cat_l = chart.categories[idx].lower() if idx < len(chart.categories) else ""
            is_end_total = idx == len(vals) - 1 and abs(v - running) <= max(1e-3, abs(running) * 1e-3)
            if idx == 0 or is_end_total or any(k in cat_l for k in total_kw):
                running = float(v)
            else:
                running += float(v)
            levels.append(running)
        raw_min = min([0.0, *levels])
        raw_max = max([1.0, *levels])
    elif chart.chart_type in ("stacked_column", "stacked_bar"):
        cat_count = len(chart.categories)
        pos_sums = [0.0] * cat_count
        neg_sums = [0.0] * cat_count
        for sr in chart.series:
            for idx, v in enumerate(sr.values[:cat_count]):
                if v >= 0:
                    pos_sums[idx] += v
                else:
                    neg_sums[idx] += v
        raw_min = min([0.0, *neg_sums])
        raw_max = max([1.0, *pos_sums])
    else:
        vals = [v for sr in chart.series for v in sr.values]
        raw_min = min([0.0, *vals]) if vals else 0.0
        raw_max = max([1.0, *vals]) if vals else 1.0

    span = max(1e-6, raw_max - raw_min)
    if chart.axis_min is not None:
        ax_min = chart.axis_min
    else:
        ax_min = (raw_min - span * 0.14) if raw_min < 0 else raw_min
    if chart.axis_max is not None:
        ax_max = chart.axis_max
    else:
        raw_top = raw_max + span * 0.12
        # Snap to a clean multiple of 4*step so 4-interval tick labels stay neat integers
        if ax_min == 0.0 and raw_top >= 8.0:
            mag = 10.0 ** max(0, int(math.floor(math.log10(raw_top))) - 1)
            step = mag * (2.0 if raw_top / mag > 40 else 1.0)
            unit_4 = 4.0 * step
            ax_max = math.ceil(raw_top / unit_4) * unit_4
        else:
            ax_max = raw_top
    return ax_min, ax_max


def _placed_shadow(obj: Any) -> PlacedShadow | None:
    spec = getattr(obj, "shadow", None)
    if spec is None or not spec.enabled:
        return None
    return PlacedShadow(
        radius=float(spec.radius),
        offset=float(spec.offset),
        opacity=float(spec.opacity),
        angle=float(spec.angle),
        color_hex=spec.color_hex,
    )


def _placed_reflection(obj: Any) -> PlacedReflection | None:
    spec = getattr(obj, "reflection", None)
    if spec is None:
        return None
    return PlacedReflection(opacity=float(spec.opacity), fade=float(spec.fade))


def _partition_region_slots(
    inner: BoxRect,
    objects: list[CanvasObjectSpec],
    arrange: str,
    gap: float,
) -> list[tuple[CanvasObjectSpec, BoxRect]]:
    """Allocate exact non-overlapping sub-rectangles inside a region for its assigned objects."""
    k = len(objects)
    if k == 0:
        return []
    if k == 1:
        obj = objects[0]
        if obj.kind == "callout":
            h = min(inner.h, max(120.0, inner.h * 0.65))
            return [(obj, BoxRect(inner.x, inner.cy - h / 2.0, inner.w, h))]
        return [(obj, inner)]

    if arrange == "row":
        total_w = max(40.0, inner.w - max(0, k - 1) * gap)
        w_sum = sum(max(0.1, o.weight) for o in objects)
        cursor_x = inner.x
        out: list[tuple[CanvasObjectSpec, BoxRect]] = []
        for o in objects:
            ow = total_w * (max(0.1, o.weight) / w_sum)
            out.append((o, BoxRect(cursor_x, inner.y, ow, inner.h)))
            cursor_x += ow + gap
        return out

    if arrange == "grid":
        cols = 2 if k <= 4 else math.ceil(math.sqrt(k))
        rows = math.ceil(k / cols)
        cell_w = max(40.0, (inner.w - max(0, cols - 1) * gap) / cols)
        cell_h = max(40.0, (inner.h - max(0, rows - 1) * gap) / rows)
        out = []
        for idx, o in enumerate(objects):
            r_idx, c_idx = divmod(idx, cols)
            out.append(
                (
                    o,
                    BoxRect(
                        inner.x + c_idx * (cell_w + gap),
                        inner.y + r_idx * (cell_h + gap),
                        cell_w,
                        cell_h,
                    ),
                )
            )
        return out

    # Default: vertical "stack"
    total_h = max(40.0, inner.h - max(0, k - 1) * gap)
    w_sum = sum(max(0.1, o.weight) for o in objects)
    cursor_y = inner.y
    out = []
    for o in objects:
        oh = total_h * (max(0.1, o.weight) / w_sum)
        out.append((o, BoxRect(inner.x, cursor_y, inner.w, oh)))
        cursor_y += oh + gap
    return out


def _resolve_canvas_scene(
    scene: SceneSpec,
    canvas_w: float,
    area_top: float,
    area_bottom: float,
    *,
    title_rect: BoxRect | None,
    subtitle_rect: BoxRect | None,
) -> list[ResolvedFrame]:
    """Resolve a freeform region/grid canvas scene with anchor-locked object coordinates."""
    safe_x = 80.0
    safe_w = max(200.0, canvas_w - 160.0)
    safe_y = area_top
    safe_h = max(160.0, area_bottom - area_top)

    regions = scene.regions or [RegionSpec(id="main", col=1, row=1, col_span=12, row_span=1, arrange="stack")]
    grid_cols = scene.grid.columns if scene.grid else 12
    grid_rows = (
        scene.grid.rows
        if (scene.grid and scene.grid.rows is not None)
        else max((r.row + r.row_span - 1 for r in regions), default=1)
    )
    grid_gap = scene.grid.gap if scene.grid else 28.0
    cell_w = max(20.0, (safe_w - max(0, grid_cols - 1) * grid_gap) / grid_cols)
    cell_h = max(20.0, (safe_h - max(0, grid_rows - 1) * grid_gap) / grid_rows)

    region_outer: dict[str, BoxRect] = {}
    region_inner: dict[str, BoxRect] = {}
    region_frames: list[PlacedRegionFrame] = []
    for reg in regions:
        rx = safe_x + (reg.col - 1) * (cell_w + grid_gap)
        ry = safe_y + (reg.row - 1) * (cell_h + grid_gap)
        rw = reg.col_span * cell_w + max(0, reg.col_span - 1) * grid_gap
        rh = reg.row_span * cell_h + max(0, reg.row_span - 1) * grid_gap
        outer = BoxRect(rx, ry, rw, rh)
        region_outer[reg.id] = outer

        pad = reg.padding if reg.padding > 0 else (18.0 if reg.frame or reg.title else 0.0)
        title_h = 44.0 if reg.title else 0.0
        inner = BoxRect(
            rx + pad,
            ry + pad + title_h,
            max(40.0, rw - 2 * pad),
            max(40.0, rh - 2 * pad - title_h),
        )
        region_inner[reg.id] = inner
        if reg.frame or reg.title:
            t_rect = BoxRect(rx + pad, ry + max(6.0, pad * 0.5), max(80.0, rw - 2 * pad), 36.0) if reg.title else None
            region_frames.append(PlacedRegionFrame(id=reg.id, title=reg.title, rect=outer, title_rect=t_rect))

    default_reg_id = regions[0].id
    objs_by_region: dict[str, list[CanvasObjectSpec]] = {r.id: [] for r in regions}
    spatial_objs: list[CanvasObjectSpec] = []
    for obj in scene.objects:
        if obj.geometry is not None or obj.anchor is not None:
            spatial_objs.append(obj)
        else:
            target_reg = obj.region if (obj.region and obj.region in objs_by_region) else default_reg_id
            objs_by_region[target_reg].append(obj)

    obj_rects: dict[str, BoxRect] = {}
    for reg in regions:
        slots = _partition_region_slots(
            region_inner[reg.id],
            objs_by_region[reg.id],
            reg.arrange,
            reg.gap,
        )
        for obj, rect in slots:
            obj_rects[obj.id] = rect

    # Resolve freeform normalized geometry objects
    for obj in spatial_objs:
        if obj.geometry is not None:
            g = obj.geometry
            # Shapes may be hairlines (rules, ticks); everything else keeps a
            # 20px floor so text and images stay legible.
            floor = 1.0 if getattr(obj, "kind", "") == "shape" else 20.0
            obj_rects[obj.id] = BoxRect(
                safe_x + g.x * safe_w,
                safe_y + g.y * safe_h,
                max(floor, g.width * safe_w),
                max(floor, g.height * safe_h),
            )

    # Derive stacking depth from the declared parent chain so a container never
    # collides with its own children during the overlap audit.
    parent_depth: dict[str, int] = {}

    def _depth(obj_id: str, seen: frozenset[str] = frozenset()) -> int:
        if obj_id in parent_depth:
            return parent_depth[obj_id]
        obj = by_id.get(obj_id)
        parent = getattr(obj, "parent", None) if obj is not None else None
        if parent is None or parent in seen:
            parent_depth[obj_id] = 0
            return 0
        depth = 1 + _depth(parent, seen | {obj_id})
        parent_depth[obj_id] = depth
        return depth

    by_id = {o.id: o for o in scene.objects}
    for obj in scene.objects:
        _depth(obj.id)

    def _stack_z(obj: Any) -> int:
        return int(getattr(obj, "z_index", 0)) + parent_depth.get(obj.id, 0)

    # Resolve anchor-positioned objects topologically
    pending_anchors = [o for o in spatial_objs if o.geometry is None and o.anchor is not None]
    for _ in range(len(pending_anchors) + 1):
        if not pending_anchors:
            break
        still_pending: list[CanvasObjectSpec] = []
        for obj in pending_anchors:
            anc = obj.anchor
            if anc is None or anc.to not in obj_rects:
                still_pending.append(obj)
                continue
            t_rect = obj_rects[anc.to]
            w = max(20.0, (anc.width * safe_w) if anc.width is not None else min(t_rect.w, 240.0))
            h = max(20.0, (anc.height * safe_h) if anc.height is not None else min(t_rect.h, 80.0))
            dx = anc.offset_x * safe_w
            dy = anc.offset_y * safe_h
            pt = anc.point
            t_right = t_rect.x + t_rect.w
            t_bottom = t_rect.y + t_rect.h
            if pt == "top":
                rx, ry = t_rect.cx + dx - w / 2.0, t_rect.y + dy - h
            elif pt == "bottom":
                rx, ry = t_rect.cx + dx - w / 2.0, t_bottom + dy
            elif pt == "left":
                rx, ry = t_rect.x + dx - w, t_rect.cy + dy - h / 2.0
            elif pt == "right":
                rx, ry = t_right + dx, t_rect.cy + dy - h / 2.0
            elif pt == "top_left":
                rx, ry = t_rect.x + dx - w / 2.0, t_rect.y + dy - h / 2.0
            elif pt == "top_right":
                rx, ry = t_right + dx - w / 2.0, t_rect.y + dy - h / 2.0
            elif pt == "bottom_left":
                rx, ry = t_rect.x + dx - w / 2.0, t_bottom + dy - h / 2.0
            elif pt == "bottom_right":
                rx, ry = t_right + dx - w / 2.0, t_bottom + dy - h / 2.0
            else:
                rx, ry = t_rect.cx + dx - w / 2.0, t_rect.cy + dy - h / 2.0
            obj_rects[obj.id] = BoxRect(rx, ry, w, h)
        if len(still_pending) == len(pending_anchors):
            for obj in still_pending:
                obj_rects[obj.id] = BoxRect(safe_x, safe_y, 240.0, 80.0)
            break
        pending_anchors = still_pending

    chart_bounds: dict[str, tuple[float | None, float | None]] = {}
    for obj in scene.objects:
        if obj.kind == "chart" and obj.chart is not None:
            chart_bounds[obj.id] = _compute_chart_axis_bounds(obj.chart)

    frames_to_render = scene.frames or [
        FrameSpec(visible_objects=[o.id for o in scene.objects], notes=scene.intro_note)
    ]

    resolved_frames: list[ResolvedFrame] = []
    for f_idx, frame in enumerate(frames_to_render):
        vis_ids = (
            set(frame.visible_objects)
            if frame.visible_objects is not None
            else {o.id for o in scene.objects}
        )
        focus_ids = set(frame.focus_objects) if frame.focus_objects is not None else None

        placed_boxes: list[PlacedBox] = []
        placed_edges: list[PlacedEdge] = []
        placed_charts: list[PlacedChart] = []
        placed_tables: list[PlacedTable] = []
        placed_shapes: list[PlacedShape] = []
        placed_images: list[PlacedImage] = []
        placed_textboxes: list[PlacedTextbox] = []
        connector_rects: dict[str, BoxRect] = {}
        active_regions: set[str] = set()

        for obj in scene.objects:
            if obj.id not in vis_ids:
                continue
            if obj.geometry is None and obj.anchor is None:
                target_reg = obj.region if (obj.region and obj.region in objs_by_region) else default_reg_id
                active_regions.add(target_reg)
            rect = obj_rects[obj.id]
            opacity = 1.0 if (focus_ids is None or obj.id in focus_ids) else 0.42
            state = frame.object_states.get(obj.id, {})
            connector_rects[obj.id] = rect
            rot = obj.geometry.rotation if obj.geometry is not None else 0.0

            if obj.kind in ("card", "callout"):
                placed_boxes.append(
                    PlacedBox(
                        id=obj.id,
                        label=obj.label or obj.id,
                        sublabel=obj.sublabel,
                        badge=obj.badge,
                        metric=obj.metric,
                        rect=rect,
                        kind="callout" if obj.kind == "callout" else "card",
                        variant=obj.variant if obj.kind == "card" else ("accent" if obj.variant == "primary" else obj.variant),
                        opacity=opacity,
                        fill_hex=obj.fill_hex,
                        border_hex=obj.border_hex,
                        color_hex=obj.color_hex,
                        surface=obj.surface,
                        align=obj.align,
                        gauge=obj.gauge,
                        z_index=_stack_z(obj),
                        group=obj.group,
                        shadow=_placed_shadow(obj),
                        reflection=_placed_reflection(obj),
                        rotation=rot,
                    )
                )
            elif obj.kind == "textbox":
                placed_textboxes.append(
                    PlacedTextbox(
                        id=obj.id,
                        text=(obj.text or "") if not obj.runs else "".join(r.text for r in obj.runs),
                        rect=rect,
                        font_size=obj.font_size or 28.0,
                        bold=bool(obj.bold) if obj.bold is not None else False,
                        italic=bool(obj.italic) if obj.italic is not None else False,
                        align=obj.align,
                        tracking=obj.tracking,
                        line_spacing=obj.line_spacing,
                        font_name=obj.font_name,
                        color_hex=obj.color_hex,
                        fill_hex=obj.fill_hex,
                        runs=tuple(
                            PlacedRun(
                                text=r.text,
                                bold=r.bold,
                                italic=r.italic,
                                color_hex=r.color_hex,
                                font_size=r.font_size,
                                tracking=r.tracking,
                            )
                            for r in obj.runs
                        ),
                        opacity=opacity,
                        z_index=_stack_z(obj),
                        group=obj.group,
                        rotation=rot,
                    )
                )
            elif obj.kind == "image":
                spec = obj.image
                if spec is not None:
                    placed_images.append(
                        PlacedImage(
                            id=obj.id,
                            rect=rect,
                            src=spec.src,
                            fit=spec.fit,
                            alt=spec.alt,
                            border_hex=obj.border_hex,
                            opacity=opacity,
                            z_index=_stack_z(obj),
                            group=obj.group,
                            shadow=_placed_shadow(obj),
                            reflection=_placed_reflection(obj),
                            rotation=rot,
                        )
                    )
            elif obj.kind == "shape":
                placed_shapes.append(
                    PlacedShape(
                        id=obj.id,
                        shape_type=obj.shape_type,
                        svg_path=obj.svg_path,
                        label=obj.label,
                        rect=rect,
                        fill_hex=obj.fill_hex,
                        border_hex=obj.border_hex,
                        color_hex=obj.color_hex,
                        dashed=obj.dashed,
                        variant=obj.variant,
                        opacity=opacity,
                        z_index=_stack_z(obj),
                        group=obj.group,
                        shadow=_placed_shadow(obj),
                        reflection=_placed_reflection(obj),
                        rotation=rot,
                    )
                )
            elif obj.kind == "chart" and obj.chart is not None:
                ch = obj.chart
                ax_min, ax_max = chart_bounds[obj.id]
                sr_limit = max(1, int(state.get("series_count", len(ch.series))))
                cat_limit = max(1, int(state.get("category_count", len(ch.categories))))
                placed_series = [
                    PlacedChartSeries(
                        name=sr.name,
                        values=[
                            (v if (s_idx < sr_limit and c_idx < cat_limit) else None)
                            for c_idx, v in enumerate(sr.values)
                        ],
                        color_hex=sr.color_hex,
                        active=(s_idx < sr_limit),
                        full_values=list(sr.values),
                    )
                    for s_idx, sr in enumerate(ch.series)
                ]
                use_vector = (
                    (ch.chart_type in ("waterfall", "football_field", "radar", "progress_bars"))
                    or bool(ch.highlight_categories or ch.estimate_from is not None or ch.reference_lines)
                    or (ch.render_mode == "vector")
                    or (ch.render_mode == "auto" and ch.reveal != "whole")
                )
                show_leg = (
                    ch.show_legend
                    if ch.show_legend is not None
                    else (ch.chart_type not in ("waterfall", "football_field", "progress_bars") and (len(ch.series) > 1 or ch.chart_type in ("pie", "donut")))
                )
                placed_charts.append(
                    PlacedChart(
                        id=obj.id,
                        chart_type=ch.chart_type,
                        title=ch.title,
                        rect=rect,
                        categories=list(ch.categories),
                        series=placed_series,
                        unit=ch.unit,
                        show_title=ch.show_title,
                        show_legend=show_leg,
                        show_value_labels=ch.show_value_labels,
                        value_label_size=ch.value_label_size,
                        axis_label_size=ch.axis_label_size,
                        axis_min=ax_min,
                        axis_max=ax_max,
                        opacity=opacity,
                        render_mode=ch.render_mode,
                        use_vector=use_vector,
                        highlight_categories=tuple(ch.highlight_categories),
                        estimate_from=ch.estimate_from,
                        reference_lines=tuple(ch.reference_lines),
                        z_index=_stack_z(obj),
                        group=obj.group,
                        rotation=rot,
                    )
                )
            elif obj.kind == "table" and obj.table is not None:
                tb = obj.table
                vis_rows = min(len(tb.rows), max(1, state.get("row_count", len(tb.rows))))
                vis_cols = min(len(tb.headers), max(1, state.get("col_count", len(tb.headers))))
                placed_tables.append(
                    PlacedTable(
                        id=obj.id,
                        title=tb.title,
                        rect=rect,
                        headers=list(tb.headers),
                        rows=[list(r) for r in tb.rows],
                        visible_rows=vis_rows,
                        visible_cols=vis_cols,
                        highlight_cols=tuple(tb.highlight_cols),
                        highlight_rows=tuple(tb.highlight_rows),
                        target_rows=tuple(tb.target_rows),
                        cell_tones=tuple(tuple(r) for r in tb.cell_tones),
                        merges=tuple(
                            (m.row, m.col, m.row_span, m.col_span) for m in tb.merges
                        ),
                        opacity=opacity,
                        z_index=_stack_z(obj),
                        group=obj.group,
                        rotation=rot,
                    )
                )
        for conn in scene.connectors:
            if conn.from_id not in connector_rects or conn.to_id not in connector_rects:
                continue
            rf = connector_rects[conn.from_id]
            rt = connector_rects[conn.to_id]
            c_op = (
                1.0
                if (focus_ids is None or (conn.from_id in focus_ids and conn.to_id in focus_ids))
                else 0.42
            )
            lrect: BoxRect | None = None
            if conn.label:
                mx = (rf.cx + rt.cx) / 2.0
                my = (rf.cy + rt.cy) / 2.0 - 20.0
                lw = max(84.0, _text_units(conn.label) * 14.0)
                lrect = BoxRect(mx - lw / 2.0, my - 16.0, lw, 30.0)
            placed_edges.append(
                PlacedEdge(
                    id=conn.id,
                    from_id=conn.from_id,
                    to_id=conn.to_id,
                    label=conn.label,
                    label_rect=lrect,
                    style=conn.style,
                    opacity=c_op,
                )
            )

        resolved_frames.append(
            ResolvedFrame(
                scene_id=scene.id,
                frame_index=f_idx,
                title=scene.title,
                subtitle=frame.subtitle if frame.subtitle is not None else scene.subtitle,
                title_rect=title_rect,
                subtitle_rect=subtitle_rect if (frame.subtitle or scene.subtitle) else None,
                boxes=placed_boxes,
                edges=placed_edges,
                region_frames=[rf for rf in region_frames if rf.id in active_regions],
                charts=placed_charts,
                tables=placed_tables,
                shapes=placed_shapes,
                images=placed_images,
                textboxes=placed_textboxes,
                palette=scene.palette_overrides,
                notes=frame.notes,
                grouping=frame.grouping,
                depth=1 if f_idx == 0 else 2,
            )
        )

    return resolved_frames


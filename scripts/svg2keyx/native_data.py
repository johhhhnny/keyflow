"""Native Table and Chart conversion from ppt-master inline JSON metadata."""

from __future__ import annotations

import json
from typing import Any

from creator_studio_doc_format.core import (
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
    ChartLegend,
    ChartSeries,
    ChartValueAxis,
    Color,
    ColumnChart,
    ColumnHeader,
    Constituent,
    DonutChart,
    Fill,
    Geometry,
    HeaderFooterStrokeProperties,
    Label,
    Line,
    LineChart,
    OverallProperties,
    Paragraph,
    ParagraphProperties,
    Pattern,
    PieChart,
    PlotDirection,
    Position,
    Rect,
    Row,
    ScatterChart,
    SeriesValueLabelPosition,
    Shape,
    Size,
    SlideObject,
    SourceKind,
    StackedBarChart,
    StackedColumnChart,
    Stroke,
    Table,
    TableColumnHeaderKind,
    TableColumnHeaderVisibilityState,
    TableRowKind,
    TableRowVisibilityState,
    Text,
    TextRun,
    VerticalAlignmentType,
    VisualProperties,
)
from creator_studio_doc_format.core import Path as ShapePath

from .paint import NS, color_obj, get_attr, parse_color, parse_style, solid_fill, stroke_obj
from .transforms import Matrix, apply_point

_DEFAULT_PALETTE = [
    "#2563EB",
    "#0EA5E9",
    "#10B981",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6",
    "#EC4899",
    "#14B8A6",
]

_ALIGN_MAP = {
    "l": AlignmentType.LEFT,
    "left": AlignmentType.LEFT,
    "ctr": AlignmentType.CENTER,
    "center": AlignmentType.CENTER,
    "r": AlignmentType.RIGHT,
    "right": AlignmentType.RIGHT,
}

_VALIGN_MAP = {
    "top": VerticalAlignmentType.TOP,
    "middle": VerticalAlignmentType.CENTER,
    "center": VerticalAlignmentType.CENTER,
    "bottom": VerticalAlignmentType.BOTTOM,
}


def extract_json_metadata(group_el: Any) -> dict[str, Any] | None:
    """Read the direct <metadata type='application/json'> child of a replacement group."""
    for child in list(group_el):
        tag = child.tag[len(NS) :] if child.tag.startswith(NS) else child.tag
        if tag == "metadata" and (child.get("type") or "").strip().lower() == "application/json":
            raw = "".join(child.itertext()).strip()
            if not raw:
                return None
            try:
                data = json.loads(raw)
                return data if isinstance(data, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _resolve_bounds(group_el: Any, payload: dict[str, Any], matrix: Matrix) -> tuple[float, float, float, float] | None:
    def _f(v: Any) -> float | None:
        if v is None:
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    # 0 是有效坐标（贴页边），不能用 or 串联——falsy 会误落到 data 属性。
    def _pick(payload_key: str, data_key: str) -> float | None:
        v = _f(payload.get(payload_key))
        return v if v is not None else _f(group_el.get(data_key))

    x = _pick("x", "data-pptx-x")
    y = _pick("y", "data-pptx-y")
    w = _pick("width", "data-pptx-width")
    h = _pick("height", "data-pptx-height")
    if x is None or y is None or w is None or h is None or w <= 0 or h <= 0:
        return None
    # 旋转/错切下两对角点不够：四角变换后求 AABB。
    corners = [
        apply_point(matrix, cx, cy)
        for cx, cy in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))
    ]
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    return (min(xs), min(ys), max(1.0, max(xs) - min(xs)), max(1.0, max(ys) - min(ys)))


def _axis_bound(value: Any) -> ChartDataValue | None:
    """Wrap a ppt-master axis bound (``axes.value.minimum/maximum``) for .keyx.

    ppt-master emits plain numbers (e.g. ``0.0`` / ``1000.0``), but
    ``ChartValueAxis.min/max`` require ``ChartDataValue`` objects. Accept
    numbers and numeric strings; anything else (null, bool, non-finite,
    unparseable) means "no bound" and Keynote scales the axis itself.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, dict):
        value = value.get("number")
        if isinstance(value, bool) or value is None:
            return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return ChartDataValue(number=number)


def _cell_text(cell: Any) -> str:
    if isinstance(cell, str):
        return cell
    if isinstance(cell, (int, float)):
        return str(cell)
    if isinstance(cell, dict):
        if "text" in cell and cell["text"] is not None:
            return str(cell["text"])
        if isinstance(cell.get("paragraphs"), list):
            parts: list[str] = []
            for p in cell["paragraphs"]:
                if isinstance(p, str):
                    parts.append(p)
                elif isinstance(p, dict):
                    if "text" in p:
                        parts.append(str(p["text"]))
                    elif isinstance(p.get("runs"), list):
                        parts.append("".join(str(r.get("text", "")) for r in p["runs"] if isinstance(r, dict)))
            return "\n".join(parts)
    return ""


def convert_native_table(group_el: Any, payload: dict[str, Any], matrix: Matrix) -> SlideObject | None:
    """Convert <g data-pptx-replace-with='table'> JSON payload into a native .keyx Table."""
    bounds = _resolve_bounds(group_el, payload, matrix)
    if bounds is None:
        return None
    x, y, w, h = bounds

    columns = payload.get("columns") or []
    body_rows = payload.get("rows") or []
    all_rows: list[tuple[bool, list[Any]]] = []
    if columns:
        all_rows.append((True, list(columns)))
    for r in body_rows:
        if isinstance(r, list):
            all_rows.append((False, r))
    if not all_rows:
        return None

    n_cols = max(len(r) for _, r in all_rows)
    n_rows = len(all_rows)
    if n_cols <= 0 or n_rows <= 0:
        return None

    col_weights = payload.get("column_widths") or [1.0] * n_cols
    if len(col_weights) < n_cols:
        col_weights = list(col_weights) + [1.0] * (n_cols - len(col_weights))
    total_cw = sum(float(v) for v in col_weights[:n_cols]) or float(n_cols)
    col_widths = [round(w * float(v) / total_cw, 2) for v in col_weights[:n_cols]]

    row_weights = payload.get("row_heights") or [1.0] * n_rows
    if len(row_weights) < n_rows:
        row_weights = list(row_weights) + [1.0] * (n_rows - len(row_weights))
    total_rw = sum(float(v) for v in row_weights[:n_rows]) or float(n_rows)
    row_heights = [round(h * float(v) / total_rw, 2) for v in row_weights[:n_rows]]

    defaults = payload.get("defaults") or {}
    default_cell = defaults.get("cell") or {}
    cell_styles = payload.get("cell_styles") or {}

    grid_line = Stroke(
        line=Line(
            color=color_obj((0.82, 0.85, 0.90, 1.0)),
            width=0.75,
            pattern=Pattern.SOLID,
        )
    )
    default_header_fill = solid_fill((0.15, 0.23, 0.36, 1.0))
    default_body_fill = solid_fill((1.0, 1.0, 1.0, 1.0))

    col_headers = [
        ColumnHeader(
            title=_cell_text(columns[c]) if c < len(columns) else "",
            column_width=col_widths[c],
            visibility_state=TableColumnHeaderVisibilityState.VISIBLE,
            kind=TableColumnHeaderKind(body=True),
        )
        for c in range(n_cols)
    ]

    content_rows: list[Row] = []
    for r_idx, (is_hdr, raw_row) in enumerate(all_rows):
        cells: list[Cell] = []
        for c_idx in range(n_cols):
            raw_cell = raw_row[c_idx] if c_idx < len(raw_row) else ""
            if isinstance(raw_cell, dict) and raw_cell.get("merge_continuation"):
                cells.append(Cell(value="", column_index=c_idx))
                continue

            merged_style: dict[str, Any] = dict(default_cell)
            if isinstance(raw_cell, dict):
                style_ref = raw_cell.get("style")
                if isinstance(style_ref, str) and isinstance(cell_styles.get(style_ref), dict):
                    merged_style.update(cell_styles[style_ref])
                merged_style.update(raw_cell)

            fill_rgba = parse_color(merged_style.get("fill"))
            cell_fill = solid_fill(fill_rgba) if fill_rgba else (default_header_fill if is_hdr else default_body_fill)

            text_rgba = parse_color(merged_style.get("color"))
            if text_rgba is None:
                text_rgba = (1.0, 1.0, 1.0, 1.0) if is_hdr else (0.12, 0.14, 0.18, 1.0)

            fs = float(merged_style.get("font_size") or (14.0 if is_hdr else 12.0))
            bold = bool(merged_style.get("bold", is_hdr))
            align = _ALIGN_MAP.get(str(merged_style.get("align") or ("ctr" if is_hdr else "l")).lower(), AlignmentType.LEFT)
            valign = _VALIGN_MAP.get(str(merged_style.get("valign") or "middle").lower(), VerticalAlignmentType.CENTER)

            cells.append(
                Cell(
                    value=_cell_text(raw_cell),
                    column_index=c_idx,
                    cell_properties=CellProperties(
                        fill=cell_fill,
                        vertical_alignment=valign,
                    ),
                    text_properties=ParagraphProperties(
                        alignment=align,
                        character_properties=CharacterProperties(
                            font_name="PingFang SC",
                            font_size=round(fs, 2),
                            bold=bold,
                            character_fill=solid_fill(text_rgba),
                        ),
                    ),
                )
            )
        content_rows.append(
            Row(
                row_index=r_idx,
                row_height=row_heights[r_idx],
                visibility_state=TableRowVisibilityState.VISIBLE,
                kind=TableRowKind(body=True),
                cells=cells,
            )
        )

    tbl = Table(
        geometry=Geometry(position=Position(x=round(x, 2), y=round(y, 2)), size=Size(width=round(w, 2), height=round(h, 2))),
        number_of_columns=n_cols,
        number_of_rows=n_rows,
        number_of_header_rows=1 if columns else 0,
        default_column_width=round(w / n_cols, 2),
        default_row_height=round(h / n_rows, 2),
        visual_properties=VisualProperties(
            overall_properties=OverallProperties(has_alternating_rows=False, auto_resize=False),
            header_row_cell_properties=CellProperties(fill=default_header_fill, vertical_alignment=VerticalAlignmentType.CENTER),
            header_row_stroke_properties=HeaderFooterStrokeProperties(
                border_stroke=grid_line,
                separator_stroke=grid_line,
                horizontal_stroke=grid_line,
                vertical_stroke=grid_line,
                separator_visible=True,
                across_strokes_visible=True,
            ),
            body_cell_properties=CellProperties(fill=default_body_fill, vertical_alignment=VerticalAlignmentType.CENTER),
            body_stroke_properties=BodyStrokeProperties(
                horizontal_stroke=grid_line,
                vertical_stroke=grid_line,
                horizontal_border_stroke=grid_line,
                vertical_border_stroke=grid_line,
                border_strokes_visible=True,
                horizontal_strokes_visible=True,
                vertical_strokes_visible=True,
            ),
        ),
        column_headers=col_headers,
        content=content_rows,
    )
    return SlideObject(source_kind=SourceKind.USER, object=CanvasObject(table=tbl))


def _extract_chart_bg_shape(
    group_el: Any, x: float, y: float, w: float, h: float
) -> SlideObject | None:
    """Preserve a full-frame background <rect> from the SVG chart fallback, if present."""
    for child in list(group_el):
        tag = child.tag[len(NS) :] if child.tag.startswith(NS) else child.tag
        if tag != "rect":
            continue
        try:
            rx_pos = float(child.get("x") or 0)
            ry_pos = float(child.get("y") or 0)
            rw = float(child.get("width") or 0)
            rh = float(child.get("height") or 0)
        except ValueError:
            continue
        if abs(rw - w) > 4.0 or abs(rh - h) > 4.0:
            continue
        st = parse_style(child)
        f_rgba = parse_color(get_attr(child, "fill", st))
        s_rgba = parse_color(get_attr(child, "stroke", st))
        if f_rgba is None and s_rgba is None:
            return None
        sw = float(get_attr(child, "stroke-width", st, "1.0") or 1.0)
        cr = float(child.get("rx") or child.get("ry") or 0.0)
        k = 0.5522847498307936
        if cr > 0:
            cr = min(cr, rw / 2, rh / 2)
            kr = cr * k
            path_d = (
                f"M {cr:.2f} 0 L {rw - cr:.2f} 0 "
                f"C {rw - cr + kr:.2f} 0 {rw:.2f} {cr - kr:.2f} {rw:.2f} {cr:.2f} "
                f"L {rw:.2f} {rh - cr:.2f} "
                f"C {rw:.2f} {rh - cr + kr:.2f} {rw - cr + kr:.2f} {rh:.2f} {rw - cr:.2f} {rh:.2f} "
                f"L {cr:.2f} {rh:.2f} "
                f"C {cr - kr:.2f} {rh:.2f} 0 {rh - cr + kr:.2f} 0 {rh - cr:.2f} "
                f"L 0 {cr:.2f} "
                f"C 0 {cr - kr:.2f} {cr - kr:.2f} 0 {cr:.2f} 0 Z"
            )
        else:
            path_d = f"M 0 0 L {rw:.2f} 0 L {rw:.2f} {rh:.2f} L 0 {rh:.2f} Z"
        return SlideObject(
            source_kind=SourceKind.USER,
            object=CanvasObject(
                shape=Shape(
                    geometry=Geometry(
                        position=Position(x=round(x, 2), y=round(y, 2)),
                        size=Size(width=round(rw, 2), height=round(rh, 2)),
                    ),
                    fill=solid_fill(f_rgba),
                    stroke=stroke_obj(s_rgba, sw) if s_rgba else Stroke(empty=True),
                    path=ShapePath(
                        bezier=BezierPath(
                            path=path_d,
                            space=Rect(position=Position(x=0, y=0), size=Size(width=rw, height=rh)),
                        )
                    ),
                )
            ),
        )
    return None


def _has_rounded_bar_fallback(group_el: Any, w: float, h: float) -> bool:
    """Return True if the SVG fallback draws rounded-corner bars (rx/ry > 0) inside the chart."""
    for child in group_el.iter():
        tag = child.tag[len(NS) :] if child.tag.startswith(NS) else child.tag
        if tag != "rect":
            continue
        try:
            rw = float(child.get("width") or 0)
            rh = float(child.get("height") or 0)
            rx = float(child.get("rx") or child.get("ry") or 0)
        except ValueError:
            continue
        # Ignore the outer full-frame background card
        if abs(rw - w) <= 4.0 and abs(rh - h) <= 4.0:
            continue
        if rx > 0.5 and rw > 0 and rh > 0:
            return True
    return False


def convert_native_chart(group_el: Any, payload: dict[str, Any], matrix: Matrix) -> list[SlideObject] | None:
    """Convert <g data-pptx-replace-with='chart'> JSON payload into native .keyx Chart (+ optional bg card).

    Prioritizes SVG visual fidelity: returns None (falling back to SVG vector shapes)
    when the SVG design uses features native .keyx charts cannot faithfully reproduce
    (e.g. rounded bars, or per-bar point_colors combined with outside data labels),
    unless ``keyx_mode="native"`` is explicitly requested.
    """
    bounds = _resolve_bounds(group_el, payload, matrix)
    if bounds is None:
        return None
    x, y, w, h = bounds

    mode = str(payload.get("keyx_mode") or group_el.get("data-keyx-mode") or "auto").strip().lower()
    if mode == "vector":
        return None

    raw_type = str(payload.get("type") or "column").strip().lower()
    grouping = str(payload.get("grouping") or "").strip().lower()
    if raw_type == "column" and grouping == "stacked":
        chart_kind = "stacked_column"
    elif raw_type == "bar" and grouping == "stacked":
        chart_kind = "stacked_bar"
    elif raw_type == "doughnut":
        chart_kind = "donut"
    else:
        chart_kind = raw_type

    model_map: dict[str, tuple[str, Any]] = {
        "column": ("column", ColumnChart),
        "bar": ("bar", BarChart),
        "stacked_column": ("stacked_column", StackedColumnChart),
        "stacked_bar": ("stacked_bar", StackedBarChart),
        "line": ("line", LineChart),
        "area": ("area", AreaChart),
        "pie": ("pie", PieChart),
        "donut": ("donut", DonutChart),
        "scatter": ("scatter", ScatterChart),
    }
    if chart_kind not in model_map:
        return None

    field_name, model_cls = model_map[chart_kind]
    categories = [str(c) for c in (payload.get("categories") or [])]
    series_list = [s for s in (payload.get("series") or []) if isinstance(s, dict)]
    if not series_list:
        return None

    style_cfg = payload.get("style") if isinstance(payload.get("style"), dict) else {}
    palette_hex = list(style_cfg.get("colors") or _DEFAULT_PALETTE)
    palette = [parse_color(c) or (0.15, 0.39, 0.92, 1.0) for c in palette_hex]

    show_legend = bool(payload.get("show_legend", len(series_list) > 1 or chart_kind in ("pie", "donut")))
    title_str = str(payload.get("title") or "").strip()
    title_style = ParagraphProperties(
        alignment=AlignmentType.CENTER,
        character_properties=CharacterProperties(
            font_name="PingFang SC",
            font_size=15.0,
            bold=True,
            character_fill=solid_fill((0.06, 0.09, 0.16, 1.0)),
        ),
    )
    title = (
        Label(
            text=Text(
                paragraphs=[
                    Paragraph(
                        style=title_style,
                        contents=[Constituent(run=TextRun(string=title_str, style=title_style.character_properties))],
                    )
                ]
            ),
            paragraph_properties=title_style,
            is_visible=True,
        )
        if title_str
        else None
    )
    dl_raw = payload.get("data_labels", False)
    if isinstance(dl_raw, dict):
        show_labels = bool(dl_raw.get("show", dl_raw.get("enabled", True)))
        dl_pos_str = str(dl_raw.get("position") or "outside_top").strip().lower()
    else:
        show_labels = bool(dl_raw)
        dl_pos_str = str(payload.get("data_labels_position") or "outside_top").strip().lower()

    _pos_map = {
        "outside": SeriesValueLabelPosition.OUTSIDE,
        "outside_end": SeriesValueLabelPosition.OUTSIDE_TOP,
        "outside_top": SeriesValueLabelPosition.OUTSIDE_TOP,
        "top": SeriesValueLabelPosition.OUTSIDE_TOP,
        "inside": SeriesValueLabelPosition.INSIDE,
        "inside_end": SeriesValueLabelPosition.INSIDE_TOP,
        "inside_top": SeriesValueLabelPosition.INSIDE_TOP,
        "center": SeriesValueLabelPosition.CENTER,
        "inside_base": SeriesValueLabelPosition.INSIDE_BOTTOM,
    }
    val_label_pos = (
        SeriesValueLabelPosition.INSIDE
        if chart_kind in ("pie", "donut") and dl_pos_str == "outside_top"
        else _pos_map.get(dl_pos_str, SeriesValueLabelPosition.OUTSIDE_TOP)
    )

    axes_cfg = payload.get("axes") if isinstance(payload.get("axes"), dict) else {}
    val_axis_cfg = axes_cfg.get("value") if isinstance(axes_cfg.get("value"), dict) else {}
    cat_axis_cfg = axes_cfg.get("category") if isinstance(axes_cfg.get("category"), dict) else {}
    show_val_grid = bool(payload.get("gridlines", val_axis_cfg.get("gridlines", False)))
    show_cat_grid = bool(cat_axis_cfg.get("gridlines", False))
    show_val_labels = bool(val_axis_cfg.get("show_labels", True))
    show_val_ticks = bool(val_axis_cfg.get("show_major_tickmarks", show_val_labels))
    show_cat_labels = bool(cat_axis_cfg.get("show_labels", True))
    show_cat_ticks = bool(cat_axis_cfg.get("show_major_tickmarks", show_cat_labels))
    val_min = _axis_bound(val_axis_cfg.get("minimum"))
    val_max = _axis_bound(val_axis_cfg.get("maximum"))
    if val_min is not None and val_max is not None and val_min.number >= val_max.number:
        # An inverted/empty range is invalid in Keynote; let it auto-scale.
        val_min = val_max = None

    # Support per-bar point_colors on single-series column/bar by splitting into stacked series
    has_distinct_point_colors = False
    if chart_kind in ("column", "bar") and len(series_list) == 1:
        raw_pc = series_list[0].get("point_colors") or payload.get("point_colors")
        if isinstance(raw_pc, list) and len(raw_pc) >= 2:
            norm_pc = [str(c).strip() if c else "" for c in raw_pc]
            distinct = list(dict.fromkeys(c for c in norm_pc if c))
            if len(distinct) > 1:
                has_distinct_point_colors = True
                orig_vals = list(series_list[0].get("values") or [])
                base_name = str(series_list[0].get("name") or "Series 1")
                new_series: list[dict[str, Any]] = []
                for idx_c, col_hex in enumerate(distinct):
                    s_vals = [
                        orig_vals[i] if (i < len(orig_vals) and i < len(norm_pc) and norm_pc[i] == col_hex) else None
                        for i in range(max(len(categories), len(orig_vals)))
                    ]
                    new_series.append({"name": f"{base_name}_{idx_c + 1}", "values": s_vals, "color": col_hex})
                series_list = new_series
                chart_kind = "stacked_column" if chart_kind == "column" else "stacked_bar"
                field_name, model_cls = model_map[chart_kind]
                show_legend = bool(payload.get("show_legend", False))

    # Visual-fidelity-first guard: fall back to SVG vector graphics when native .keyx
    # cannot reproduce key visual design features in the SVG.
    if mode != "native":
        if chart_kind in ("column", "bar", "stacked_column", "stacked_bar") and _has_rounded_bar_fallback(group_el, w, h):
            return None
        if has_distinct_point_colors and show_labels and val_label_pos in (
            SeriesValueLabelPosition.OUTSIDE,
            SeriesValueLabelPosition.OUTSIDE_TOP,
        ):
            return None
    val_label_style = ParagraphProperties(
        character_properties=CharacterProperties(
            font_name="PingFang SC",
            font_size=12.0,
            bold=True,
            character_fill=solid_fill((1.0, 1.0, 1.0, 1.0)),
        )
    )
    val_outside_style = ParagraphProperties(
        character_properties=CharacterProperties(
            font_name="PingFang SC",
            font_size=12.0,
            bold=True,
            character_fill=solid_fill((0.20, 0.25, 0.33, 1.0)),
        )
    )
    axis_label_style = ParagraphProperties(
        character_properties=CharacterProperties(
            font_name="PingFang SC",
            font_size=12.0,
            character_fill=solid_fill((0.28, 0.33, 0.41, 1.0)),
        )
    )

    # Keynote's Chart.geometry is the inner plot area; inset from outer SVG frame
    # so title, legend, and axis labels stay inside the intended bounds.
    top_inset = (56.0 if title_str else 16.0) + (28.0 if show_legend else 0.0)
    bottom_inset = 14.0 if chart_kind in ("pie", "donut") else (36.0 if show_cat_labels else 18.0)
    left_inset = 18.0 if chart_kind in ("pie", "donut") else (46.0 if show_val_labels else 22.0)
    right_inset = 18.0
    plot_x = x + left_inset
    plot_y = y + top_inset
    plot_w = max(80.0, w - left_inset - right_inset)
    plot_h = max(80.0, h - top_inset - bottom_inset)

    if chart_kind in ("pie", "donut"):
        sr0 = series_list[0]
        vals = sr0.get("values") or []
        cat_count = max(len(categories), len(vals))
        row_vals = [
            ChartDataValue(number=float(vals[i])) if i < len(vals) and vals[i] is not None else ChartDataValue(empty=True)
            for i in range(cat_count)
        ]
        data = ChartData(
            chart_data_source=ChartDataSource.CHART_DATA_GRID,
            plot_direction=PlotDirection.COLUMNS_AS_SERIES,
            column_labels=categories or [f"Item {i + 1}" for i in range(cat_count)],
            row_labels=[str(sr0.get("name") or "Series 1")],
            rows=[ChartDataRow(values=row_vals)],
        )
        series_models = [
            ChartSeries(
                series_index=i,
                show_value_labels=show_labels,
                value_label_position=val_label_pos,
                value_label_text_style=val_label_style,
                value_label_outside_text_style=val_outside_style,
                fill=solid_fill(palette[i % len(palette)]),
            )
            for i in range(max(1, cat_count))
        ]
    else:
        cat_count = max(len(categories), max((len(s.get("values") or []) for s in series_list), default=0))
        data_rows: list[ChartDataRow] = []
        for c_idx in range(cat_count):
            row_vals = []
            for sr in series_list:
                vals = sr.get("values") or []
                v = vals[c_idx] if c_idx < len(vals) else None
                row_vals.append(ChartDataValue(number=float(v)) if v is not None else ChartDataValue(empty=True))
            data_rows.append(ChartDataRow(values=row_vals))
        data = ChartData(
            chart_data_source=ChartDataSource.CHART_DATA_GRID,
            plot_direction=PlotDirection.COLUMNS_AS_SERIES,
            column_labels=[str(s.get("name") or f"Series {i + 1}") for i, s in enumerate(series_list)],
            row_labels=categories or [f"Cat {i + 1}" for i in range(cat_count)],
            rows=data_rows,
        )
        series_models = []
        for s_idx, sr in enumerate(series_list):
            col_rgba = parse_color(sr.get("color")) or palette[s_idx % len(palette)]
            s_fill = solid_fill(col_rgba)
            s_stroke = (
                Stroke(line=Line(color=color_obj(col_rgba), width=2.5, pattern=Pattern.SOLID))
                if chart_kind in ("line", "area")
                else None
            )
            series_models.append(
                ChartSeries(
                    series_index=s_idx,
                    show_value_labels=show_labels,
                    value_label_position=val_label_pos,
                    value_label_text_style=val_label_style,
                    value_label_outside_text_style=val_outside_style,
                    fill=s_fill,
                    stroke=s_stroke,
                    symbol_fill=s_fill,
                )
            )

    kwargs: dict[str, Any] = {
        "geometry": Geometry(
            position=Position(x=round(plot_x, 2), y=round(plot_y, 2)),
            size=Size(width=round(plot_w, 2), height=round(plot_h, 2)),
        ),
        "title": title,
        "data": data,
        "show_legend": show_legend,
        "legend": ChartLegend(label_text_style=axis_label_style) if show_legend else None,
        "series": series_models,
    }
    if chart_kind in ("pie", "donut"):
        kwargs["chart_colors"] = [
            ChartColor(fill=solid_fill(palette[i % len(palette)])) for i in range(max(1, len(categories)))
        ]
    elif chart_kind == "scatter":
        kwargs["value_axis_x"] = ChartValueAxis(
            label_text_style=axis_label_style,
            show_axis=True,
            show_labels=show_cat_labels,
            show_major_tickmarks=show_cat_ticks,
            show_major_gridlines=show_cat_grid,
        )
        kwargs["value_axis_y"] = ChartValueAxis(
            label_text_style=axis_label_style,
            show_axis=True,
            show_labels=show_val_labels,
            show_major_tickmarks=show_val_ticks,
            show_major_gridlines=show_val_grid,
            min=val_min,
            max=val_max,
        )
    else:
        kwargs["category_axis"] = ChartCategoryAxis(
            label_text_style=axis_label_style,
            show_axis=True,
            show_labels=show_cat_labels,
            show_major_tickmarks=show_cat_ticks,
            show_major_gridlines=show_cat_grid,
        )
        kwargs["value_axis"] = ChartValueAxis(
            label_text_style=axis_label_style,
            show_axis=True,
            show_labels=show_val_labels,
            show_major_tickmarks=show_val_ticks,
            show_major_gridlines=show_val_grid,
            min=val_min,
            max=val_max,
        )

    inner_chart = model_cls(**kwargs)
    chart_obj = SlideObject(source_kind=SourceKind.USER, object=CanvasObject(chart=Chart(**{field_name: inner_chart})))
    bg_shape = _extract_chart_bg_shape(group_el, x, y, w, h)
    return [bg_shape, chart_obj] if bg_shape is not None else [chart_obj]

"""Per-frame geometry, bounds, overlap, contrast, and text-overflow checks."""

from __future__ import annotations

from dataclasses import dataclass

from keyflow.audit.report import AuditFinding
from keyflow.layouts import BoxRect, PlacedBox, ResolvedFrame
from keyflow.objects.helpers import compute_box_text_layout
from keyflow.themes import ThemePreset, contrast_ratio, hex_to_rgb_float
from keyflow.tokens import (
    CHART_BAR_SLOT_STEP_PT,
    CHART_GROUP_PAD_PT,
    CHART_MIN_CATEGORY_WIDTH_PT,
    MIN_CONTRAST_RATIO,
    MIN_READABLE_SCALE,
    MUTED_CARD_ALPHA,
    OVERLAP_TOLERANCE_PT,
)


def _text_units(text: str) -> float:
    return sum(1.8 if ord(ch) > 127 else 1.0 for ch in text)


def _overlap_area(a: BoxRect, b: BoxRect, tol: float = OVERLAP_TOLERANCE_PT) -> bool:
    ox = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    oy = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    return ox > tol and oy > tol


def _max_rect_delta(a: BoxRect, b: BoxRect) -> float:
    return max(abs(a.x - b.x), abs(a.y - b.y), abs(a.w - b.w), abs(a.h - b.h))


def _max_point_delta(a: tuple[float, float], b: tuple[float, float]) -> float:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


@dataclass(slots=True)
class _FrameAudit:
    """Per-frame finding sink carrying the context every check would otherwise repeat.

    Each check needs the slide number, scene id and frame index of the frame it
    inspects; threading those through every call site produced nine-line finding
    literals. They live on the sink instead, so a check reads as one line.
    """

    findings: list[AuditFinding]
    slide_num: int
    slide_w: int
    slide_h: int
    scene_id: str
    frame_index: int

    def add(
        self,
        severity: str,
        category: str,
        message: str,
        *,
        suggestion: str | None = None,
        target_id: str | None = None,
        suggested_action: str | None = None,
    ) -> None:
        self.findings.append(
            AuditFinding(
                severity=severity,
                category=category,
                slide_num=self.slide_num,
                scene_id=self.scene_id,
                frame_index=self.frame_index,
                message=message,
                suggestion=suggestion,
                target_id=target_id,
                suggested_action=suggested_action,
            )
        )

    def bounds(
        self,
        rect: BoxRect,
        label: str,
        target_id: str | None = None,
        *,
        margin_x: float = 16.0,
        margin_y: float = 14.0,
    ) -> None:
        """Report a rect that leaves the canvas, or sits closer to the edge than the margin allows."""
        if rect.x < 0.0 or rect.y < 0.0 or rect.x + rect.w > self.slide_w or rect.y + rect.h > self.slide_h:
            self.add(
                "error",
                "out_of_bounds",
                f"{label} extends outside canvas ({rect.x:.1f}, {rect.y:.1f}, {rect.w:.1f}x{rect.h:.1f}).",
                suggestion=f"Reduce node count, switch children to child_layout='grid', or split scene '{self.scene_id}'.",
                target_id=target_id,
                suggested_action="reduce_nodes_or_split_scene",
            )
        elif (
            rect.x < margin_x
            or rect.y < margin_y
            or rect.x + rect.w > self.slide_w - margin_x
            or rect.y + rect.h > self.slide_h - margin_y
        ):
            self.add(
                "warning",
                "out_of_bounds",
                f"{label} sits very close to canvas edge ({rect.x:.1f}, {rect.y:.1f}).",
                suggestion=f"Shorten labels or split scene '{self.scene_id}' for healthier breathing room.",
                target_id=target_id,
                suggested_action="shorten_label_or_split_scene",
            )


def _audit_frame(
    frame: ResolvedFrame,
    *,
    slide_num: int,
    slide_w: int,
    slide_h: int,
    findings: list[AuditFinding],
    theme: ThemePreset | None = None,
) -> None:
    # Every check below reports through this sink, which carries the frame context.
    ctx = _FrameAudit(findings, slide_num, slide_w, slide_h, frame.scene_id, frame.frame_index)

    # 1. Scale check
    if frame.scale < MIN_READABLE_SCALE:
        ctx.add(
            "warning",
            "cramped_scale",
            f"Scene '{frame.scene_id}' scaled down to {frame.scale:.2f}; typography may feel cramped.",
            suggestion="Limit each scene to <= 4-5 top-level nodes, use child_layout='grid', or split into two scenes.",
            target_id=frame.scene_id,
            suggested_action="use_grid_or_split_scene",
        )

    # 2. Canvas bounds for title, subtitle, pinned_flow, boxes, labels, proportion_bar, matrix
    if frame.title_rect is not None:
        ctx.bounds(frame.title_rect, "Title", target_id="title")
    if frame.subtitle and frame.subtitle_rect is not None:
        ctx.bounds(frame.subtitle_rect, "Subtitle", target_id="subtitle")

    pf_bottom = 0.0
    if frame.pinned_flow is not None:
        for pn in frame.pinned_flow.nodes:
            pf_bottom = max(pf_bottom, pn.rect.y + pn.rect.h)
            ctx.bounds(pn.rect, f"pinned_flow node '{pn.id}'", target_id=pn.id)
        for pg in frame.pinned_flow.groups:
            pf_bottom = max(pf_bottom, pg.rect.y + pg.rect.h)
            ctx.bounds(pg.rect, f"pinned_flow group '{pg.id}'", target_id=pg.id, margin_y=8.0)
            ctx.bounds(
                pg.legend_rect,
                f"pinned_flow legend '{pg.id}'",
                target_id=pg.id,
                margin_y=6.0,
            )

    solid_cards: list[PlacedBox] = []
    top_cards: list[PlacedBox] = []
    dashed_groups: list[PlacedBox] = []

    for box in frame.boxes:
        ctx.bounds(box.rect, f"Box '{box.id}'", target_id=box.id)
        if box.caption and box.caption_rect:
            ctx.bounds(box.caption_rect, f"Group caption '{box.id}'", target_id=box.id)

        if box.kind == "group_dashed":
            dashed_groups.append(box)
        else:
            solid_cards.append(box)
            if box.kind in ("card", "callout"):
                top_cards.append(box)
            # Estimate text wrap fit inside solid cards
            font_scale = max(0.74, frame.scale)
            base_size = 29.0 if box.kind == "subcard" else 34.0
            main_size = round(base_size * font_scale, 1)
            usable_w = max(box.rect.w - 28.0, 40.0)
            est_line_w = _text_units(box.label) * main_size * 0.56
            if est_line_w > usable_w * 2.25:
                ctx.add(
                    "warning",
                    "text_overflow",
                    f"Card '{box.id}' label '{box.label}' may wrap excessively inside {box.rect.w:.0f}px width.",
                    suggestion=f"Shorten '{box.id}' label to 1-4 words (<= 12 CJK chars) and move details to 'note'.",
                    target_id=box.id,
                    suggested_action="shorten_label",
                )

    # 3. Pairwise overlap checks (excluding intentional parent group <-> own subcard nesting and distinct z_index layers)
    for i, a in enumerate(solid_cards):
        for b in solid_cards[i + 1 :]:
            if getattr(a, "z_index", 0) != getattr(b, "z_index", 0):
                continue
            if _overlap_area(a.rect, b.rect):
                ctx.add(
                    "error",
                    "overlap",
                    f"Cards '{a.id}' and '{b.id}' overlap.",
                    suggestion="Adjust node count/layout mode or report layout collision.",
                    target_id=f"{a.id},{b.id}",
                    suggested_action="adjust_layout_or_split_scene",
                )

    for i, ga in enumerate(dashed_groups):
        for gb in dashed_groups[i + 1 :]:
            if _overlap_area(ga.rect, gb.rect):
                ctx.add(
                    "error",
                    "overlap",
                    f"Dashed groups '{ga.id}' and '{gb.id}' overlap.",
                    suggestion="Switch children to 'grid' or split modules across scenes.",
                    target_id=f"{ga.id},{gb.id}",
                    suggested_action="use_grid_children_or_split_scene",
                )
        for card in top_cards:
            if _overlap_area(ga.rect, card.rect):
                ctx.add(
                    "error",
                    "overlap",
                    f"Dashed group '{ga.id}' overlaps top-level card '{card.id}'.",
                    suggestion="Reduce children density or split into separate scenes.",
                    target_id=ga.id,
                    suggested_action="reduce_children_or_split_scene",
                )

    # Edge label collisions against cards
    for edge in frame.edges:
        if not edge.label or edge.label_rect is None:
            continue
        ctx.bounds(edge.label_rect, f"Edge label '{edge.id}'", target_id=edge.id)
        for card in solid_cards:
            if _overlap_area(edge.label_rect, card.rect, tol=6.0):
                ctx.add(
                    "warning",
                    "overlap",
                    f"Edge '{edge.id}' label '{edge.label}' collides with card '{card.id}'.",
                    suggestion=f"Shorten edge '{edge.id}' label or omit redundant edge text.",
                    target_id=edge.id,
                    suggested_action="shorten_edge_label",
                )

    # Pinned top flow collision with scene header / content
    if frame.pinned_flow is not None and not frame.pinned_flow.is_centered and pf_bottom > 0.0:
        header_bottom = pf_bottom
        pf_top = min(
            [n.rect.y for n in frame.pinned_flow.nodes]
            + [g.rect.y for g in frame.pinned_flow.groups]
            + [g.legend_rect.y for g in frame.pinned_flow.groups]
        )
        title_bottom = 0.0
        if frame.title_rect is not None:
            title_bottom = max(title_bottom, frame.title_rect.y + frame.title_rect.h)
        if frame.subtitle and frame.subtitle_rect is not None:
            title_bottom = max(title_bottom, frame.subtitle_rect.y + frame.subtitle_rect.h)
        if title_bottom > pf_top + 4.0:
            ctx.add(
                "error",
                "overlap",
                "Docked pinned_flow overlaps scene title area.",
                suggestion="Reserve higher top offset when pinned_flow is active.",
                target_id="title",
                suggested_action="reserve_pinned_flow_margin",
            )
        for box in frame.boxes:
            if box.rect.y < header_bottom - 4.0:
                ctx.add(
                    "error",
                    "overlap",
                    f"Docked pinned_flow overlaps box '{box.id}'.",
                    suggestion=f"Reduce vertical complexity in scene '{frame.scene_id}' so cards fit below pinned_flow.",
                    target_id=box.id,
                    suggested_action="reduce_scene_height",
                )

    # Proportion bar callouts & tiny segments
    if frame.proportion_bar is not None:
        pb = frame.proportion_bar
        vis_labels: list[tuple[str, BoxRect]] = []
        if pb.summary_box:
            ctx.bounds(
                pb.summary_box,
                "proportion_bar summary_box",
                target_id="proportion_bar.summary",
            )
        for item in pb.items:
            if not item.visible:
                continue
            ctx.bounds(item.label_rect, f"proportion_bar callout '{item.id}'", target_id=item.id)
            if item.seg_rect.w < 10.0:
                ctx.add(
                    "warning",
                    "crowded_proportion",
                    f"Proportion segment '{item.id}' is very narrow ({item.seg_rect.w:.1f}px).",
                    suggestion="Merge tiny tail segments into an 'Other' bucket or narrow axis_min..axis_max range.",
                    target_id=item.id,
                    suggested_action="merge_small_segments",
                )
            for prev_id, prev_rect in vis_labels:
                if _overlap_area(prev_rect, item.label_rect, tol=2.0):
                    ctx.add(
                        "warning",
                        "overlap",
                        f"proportion_bar callouts '{prev_id}' and '{item.id}' overlap.",
                        suggestion="Shorten proportion item labels or merge adjacent tiny segments.",
                        target_id=f"{prev_id},{item.id}",
                        suggested_action="shorten_or_merge_labels",
                    )
            vis_labels.append((item.id, item.label_rect))

    # Comparison matrix column & formula checks
    if frame.comparison_matrix is not None:
        mx = frame.comparison_matrix
        if mx.formula_rect is not None:
            ctx.bounds(
                mx.formula_rect,
                "comparison_matrix formula",
                target_id="comparison_matrix.formula",
            )
        cols = mx.columns
        for idx, col in enumerate(cols):
            ctx.bounds(col.box_rect, f"matrix column '{col.id}'", target_id=col.id)
            if mx.formula_rect is not None and _overlap_area(mx.formula_rect, col.box_rect):
                ctx.add(
                    "warning",
                    "overlap",
                    f"comparison_matrix formula overlaps column '{col.id}'.",
                    suggestion="Shorten formula text or reduce rows inside matrix columns.",
                    target_id=col.id,
                    suggested_action="shorten_formula_or_rows",
                )
            for other in cols[idx + 1 :]:
                if _overlap_area(col.box_rect, other.box_rect):
                    ctx.add(
                        "error",
                        "overlap",
                        f"comparison_matrix columns '{col.id}' and '{other.id}' overlap.",
                        suggestion="Keep comparison_matrix to <= 3 columns with concise cell values.",
                        target_id=f"{col.id},{other.id}",
                        suggested_action="reduce_matrix_columns",
                    )

    # Freeform canvas objects: region frames, charts, tables, shapes, textboxes, contrast & collisions
    canvas_rects: list[tuple[str, BoxRect]] = [(b.id, b.rect) for b in top_cards]
    for ga in dashed_groups:
        canvas_rects.append((ga.id, ga.rect))

    for rf in frame.region_frames:
        ctx.bounds(rf.rect, f"Region '{rf.id}'", target_id=rf.id)

    for ch in frame.charts:
        ctx.bounds(ch.rect, f"Chart '{ch.id}'", target_id=ch.id)
        canvas_rects.append((ch.id, ch.rect))
        all_vals = [v for sr in ch.series for v in sr.values if v is not None]
        if ch.chart_type in ("pie", "donut"):
            if any(v < 0 for v in all_vals):
                ctx.add(
                    "error",
                    "invalid_chart_data",
                    f"{ch.chart_type} chart '{ch.id}' contains negative values.",
                    suggestion="Use non-negative values for pie/donut charts or switch to column/bar chart.",
                    target_id=ch.id,
                    suggested_action="fix_chart_values",
                )
            elif all_vals and sum(all_vals) <= 0:
                ctx.add(
                    "warning",
                    "invalid_chart_data",
                    f"{ch.chart_type} chart '{ch.id}' sums to zero.",
                    suggestion="Ensure at least one positive slice value.",
                    target_id=ch.id,
                    suggested_action="fix_chart_values",
                )
        if ch.chart_type in ("column", "stacked_column", "line", "area", "waterfall"):
            min_cat_w = (
                max(CHART_MIN_CATEGORY_WIDTH_PT, len(ch.series) * CHART_BAR_SLOT_STEP_PT + CHART_GROUP_PAD_PT)
                if ch.chart_type == "column"
                else CHART_MIN_CATEGORY_WIDTH_PT
            )
            if len(ch.categories) * min_cat_w > ch.rect.w:
                ctx.add(
                    "warning",
                    "chart_crowded",
                    f"Chart '{ch.id}' has {len(ch.categories)} categories ({len(ch.series)} series) inside {ch.rect.w:.0f}px width.",
                    suggestion="Widen the chart region, group tail categories, or switch to horizontal bar chart.",
                    target_id=ch.id,
                    suggested_action="widen_chart_or_reduce_categories",
                )

    for tbl in frame.tables:
        ctx.bounds(tbl.rect, f"Table '{tbl.id}'", target_id=tbl.id)
        canvas_rects.append((tbl.id, tbl.rect))
        n_cols = max(1, len(tbl.headers))
        n_rows = 1 + len(tbl.rows)
        col_w = tbl.rect.w / n_cols
        row_h = tbl.rect.h / n_rows
        if col_w < 85.0 or row_h < 34.0:
            ctx.add(
                "warning",
                "table_crowded",
                f"Table '{tbl.id}' cells are tight ({col_w:.0f}x{row_h:.0f}px).",
                suggestion="Give the table a wider/taller region or reduce columns/rows.",
                target_id=tbl.id,
                suggested_action="reduce_table_density",
            )

    for sh in frame.shapes:
        ctx.bounds(sh.rect, f"Shape '{sh.id}'", target_id=sh.id)
        canvas_rects.append((sh.id, sh.rect))
        if theme is not None and sh.label and (sh.fill_hex or sh.color_hex or frame.palette):
            fg = hex_to_rgb_float(sh.color_hex) if sh.color_hex else theme.text_rgb
            bg_rgb = hex_to_rgb_float(sh.fill_hex) if sh.fill_hex else theme.card_fill_rgb
            ratio = contrast_ratio(fg, bg_rgb)
            if ratio < MIN_CONTRAST_RATIO:
                ctx.add(
                    "error",
                    "low_contrast",
                    f"Shape '{sh.id}' text contrast ratio {ratio:.2f} is below {MIN_CONTRAST_RATIO:.1f}.",
                    suggestion="Adjust fill_hex or color_hex so text remains clearly legible.",
                    target_id=sh.id,
                    suggested_action="adjust_contrast",
                )

    for tb in frame.textboxes:
        ctx.bounds(tb.rect, f"Textbox '{tb.id}'", target_id=tb.id)
        canvas_rects.append((tb.id, tb.rect))
        est_w = _text_units(tb.text) * tb.font_size * 0.56
        lines = max(1.0, est_w / max(tb.rect.w - 16.0, 40.0))
        if lines * tb.font_size * 1.35 > tb.rect.h * 1.15:
            ctx.add(
                "warning",
                "text_overflow",
                f"Textbox '{tb.id}' may overflow {tb.rect.w:.0f}x{tb.rect.h:.0f}px bounds.",
                suggestion="Shorten text, lower font_size, or give this region more height.",
                target_id=tb.id,
                suggested_action="shorten_text_or_expand_region",
            )
        if theme is not None and (tb.color_hex or tb.fill_hex or frame.palette):
            fg = hex_to_rgb_float(tb.color_hex) if tb.color_hex else theme.text_rgb
            bg_rgb = (
                hex_to_rgb_float(tb.fill_hex)
                if tb.fill_hex
                else (theme.bg_rgb[0] / 255.0, theme.bg_rgb[1] / 255.0, theme.bg_rgb[2] / 255.0)
            )
            ratio = contrast_ratio(fg, bg_rgb)
            if ratio < MIN_CONTRAST_RATIO:
                ctx.add(
                    "error",
                    "low_contrast",
                    f"Textbox '{tb.id}' contrast ratio {ratio:.2f} is below {MIN_CONTRAST_RATIO:.1f}.",
                    suggestion="Adjust color_hex/fill_hex or palette bg_hex for higher contrast.",
                    target_id=tb.id,
                    suggested_action="adjust_contrast",
                )

    if theme is not None:
        slide_bg = tuple(c / 255.0 for c in theme.bg_rgb)
        for box in top_cards:
            box_surface = getattr(box, "surface", "filled")
            if box.fill_hex or box.color_hex or frame.palette or box_surface in ("ghost", "borderless"):
                fg = hex_to_rgb_float(box.color_hex) if box.color_hex else theme.text_rgb
                if box_surface in ("ghost", "borderless") and not box.fill_hex:
                    bg_rgb = slide_bg
                else:
                    bg_rgb = hex_to_rgb_float(box.fill_hex) if box.fill_hex else theme.card_fill_rgb
                    if not box.fill_hex and box.variant == "muted":
                        # Muted cards use MUTED_CARD_ALPHA over the slide background.
                        a = MUTED_CARD_ALPHA
                        bg_rgb = (
                            bg_rgb[0] * a + slide_bg[0] * (1.0 - a),
                            bg_rgb[1] * a + slide_bg[1] * (1.0 - a),
                            bg_rgb[2] * a + slide_bg[2] * (1.0 - a),
                        )
                ratio = contrast_ratio(fg, bg_rgb)
                if ratio < MIN_CONTRAST_RATIO:
                    ctx.add(
                        "error",
                        "low_contrast",
                        f"Card '{box.id}' text contrast ratio {ratio:.2f} is below {MIN_CONTRAST_RATIO:.1f}.",
                        suggestion=f"Adjust fill_hex or color_hex to meet >= {MIN_CONTRAST_RATIO:.1f} contrast.",
                        target_id=box.id,
                        suggested_action="adjust_contrast",
                    )
        for box in top_cards:
            if "__" in box.id and box.font_scale is not None and box.font_scale < 0.58:
                ctx.add(
                    "warning",
                    "cramped_scale",
                    f"Inline diagram node '{box.id}' shrunk to scale {box.font_scale:.2f} (< 0.58).",
                    suggestion="Reduce nodes inside the inline diagram, shorten labels, or widen its region.",
                    target_id=box.id,
                    suggested_action="reduce_diagram_nodes_or_widen_region",
                )

    # Check collisions between heterogeneous freeform objects on the same z_index layer
    z_map: dict[str, int] = {}
    for o in (*frame.boxes, *frame.shapes, *frame.charts, *frame.tables, *frame.textboxes):
        z_map[o.id] = getattr(o, "z_index", 0)
    box_ids = {b.id for b in top_cards} | {g.id for g in dashed_groups}
    for i, (id_a, rect_a) in enumerate(canvas_rects):
        for id_b, rect_b in canvas_rects[i + 1 :]:
            if id_a in box_ids and id_b in box_ids:
                continue  # Already checked in box/group section above
            if z_map.get(id_a, 0) != z_map.get(id_b, 0):
                continue  # Intentional z-index layering
            if _overlap_area(rect_a, rect_b):
                ctx.add(
                    "error",
                    "overlap",
                    f"Canvas objects '{id_a}' and '{id_b}' overlap.",
                    suggestion="Assign objects to non-overlapping grid regions or let region arrange='stack'/'row'.",
                    target_id=f"{id_a},{id_b}",
                    suggested_action="adjust_regions_or_split_scene",
                )

    # Audit compiled per-line Textbox stack geometry for every card/callout/subcard
    for box in frame.boxes:
        if box.kind == "group_dashed":
            continue
        tb_items = compute_box_text_layout(box, scale=frame.scale)
        for idx_a, (suf_a, _, _, _, _, rect_a) in enumerate(tb_items):
            ctx.bounds(rect_a, f"Card '{box.id}' textbox '{suf_a}'", target_id=box.id)
            if (
                getattr(box, "surface", "filled") != "borderless"
                and (rect_a.y < box.rect.y - 1.0 or rect_a.y + rect_a.h > box.rect.y + box.rect.h + 2.0)
            ):
                ctx.add(
                    "warning",
                    "text_overflow",
                    f"Card '{box.id}' stacked textbox '{suf_a}' "
                            f"(y={rect_a.y:.1f}..{rect_a.y + rect_a.h:.1f}) overflows container height "
                            f"(y={box.rect.y:.1f}..{box.rect.y + box.rect.h:.1f}).",
                    suggestion="Shorten card copy, remove extra text layers, or increase region height.",
                    target_id=box.id,
                    suggested_action="shorten_label",
                )
            for suf_b, _, _, _, _, rect_b in tb_items[idx_a + 1 :]:
                if _overlap_area(rect_a, rect_b, tol=1.0):
                    ctx.add(
                        "error",
                        "overlap",
                        f"Card '{box.id}' textboxes '{suf_a}' and '{suf_b}' overlap.",
                        suggestion="Shorten card copy or increase container size.",
                        target_id=box.id,
                        suggested_action="shorten_label",
                    )


def _audit_theme_aesthetics(
    theme: ThemePreset,
    *,
    scene_id: str,
    slide_num: int,
    findings: list[AuditFinding],
) -> None:
    """Check surface separation, card border visibility, and chart series distinguishability."""
    sub_ratio = contrast_ratio(theme.subcard_fill_rgb, theme.card_fill_rgb)
    if sub_ratio < 1.05:
        findings.append(
            AuditFinding(
                severity="warning",
                category="surface_separation",
                slide_num=slide_num,
                scene_id=scene_id,
                frame_index=0,
                message=f"Subcard fill and card fill have near-zero separation (contrast {sub_ratio:.2f} < 1.05).",
                suggestion="Offset subcard_fill_rgb from card_fill_rgb by elevation_surface_delta (±0.035).",
                suggested_action="adjust_palette_elevation",
            )
        )

    border_ratio = contrast_ratio(theme.card_border_rgb, theme.card_fill_rgb)
    if border_ratio < 2.2:
        findings.append(
            AuditFinding(
                severity="warning",
                category="border_visibility",
                slide_num=slide_num,
                scene_id=scene_id,
                frame_index=0,
                message=f"Card border contrast {border_ratio:.2f} vs card fill is below 2.2.",
                suggestion="Increase card_border_rgb contrast against card_fill_rgb (>= 3.0 recommended).",
                suggested_action="adjust_card_border",
            )
        )

    for idx in range(len(theme.segment_palette) - 1):
        pair_ratio = contrast_ratio(theme.segment_palette[idx], theme.segment_palette[idx + 1])
        if pair_ratio < 1.35:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="series_distinguishability",
                    slide_num=slide_num,
                    scene_id=scene_id,
                    frame_index=0,
                    message=(
                        f"Adjacent segment_palette[{idx}] and [{idx + 1}] have contrast "
                        f"{pair_ratio:.2f} (< 1.35)."
                    ),
                    suggestion="Reorder or space series_colors into a luminance ladder with adjacent contrast >= 1.35.",
                    suggested_action="adjust_series_colors",
                )
            )



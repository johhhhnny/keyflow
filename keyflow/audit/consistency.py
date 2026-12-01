"""Cross-page visual consistency checks across scenes in a deck."""

from __future__ import annotations

from collections import Counter

from keyflow.audit.report import AuditFinding
from keyflow.layouts import ResolvedFrame
from keyflow.schema import DeckSpec


def _final_element_count(frame: ResolvedFrame) -> int:
    top_boxes = sum(1 for b in frame.boxes if b.kind in ("card", "callout"))
    return top_boxes + len(frame.charts) + len(frame.tables) + len(frame.shapes) + len(frame.textboxes)


def _audit_intent_form_alignment(
    deck: DeckSpec,
    scene_frames: list[tuple[str, int, list[ResolvedFrame]]],
    findings: list[AuditFinding],
) -> None:
    """Emit non-blocking critique hints only when a legacy string visual_intent diverges from its idiom."""
    for sc_idx, sc in enumerate(deck.scenes):
        intent = getattr(sc, "visual_intent", None)
        if not intent or isinstance(intent, dict):
            continue
        first_slide = scene_frames[sc_idx][1] if sc_idx < len(scene_frames) else 1
        chart_types = {o.chart.chart_type for o in sc.objects if o.kind == "chart" and o.chart is not None}
        has_connectors = bool(getattr(sc, "connectors", None))
        has_table = any(o.kind == "table" for o in sc.objects)
        has_hero_tb = any(o.kind == "textbox" and (o.font_size or 0.0) >= 60.0 for o in sc.objects)
        has_borderless_metric = any(o.kind in ("card", "callout") and o.surface == "borderless" and o.metric for o in sc.objects)

        mismatch_msg: str | None = None
        suggestion = ""
        if intent == "profit_bridge" and "waterfall" not in chart_types:
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='profit_bridge' without a 'waterfall' chart."
            suggestion = "Verify whether your chosen visual form expresses profit formation clearly, or switch to an open-ended visual_intent object."
        elif intent == "decay_trajectory" and not ({"line", "area"} & chart_types):
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='decay_trajectory' without a 'line' or 'area' chart."
            suggestion = "Verify whether your chosen visual form shows multi-period trajectory clearly, or switch to an open-ended visual_intent object."
        elif intent == "price_value_gap" and not (has_hero_tb or has_borderless_metric or "football_field" in chart_types):
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='price_value_gap' without hero typography or a range scale."
            suggestion = "Consider hero typography (>=60pt), a borderless metric, or a football_field chart if it sharpens the contrast."
        elif intent == "methodology_tradeoff" and not has_table:
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='methodology_tradeoff' without a table of dimensions."
            suggestion = "Consider whether a table plus column cards makes the trade-off easier to scan."
        elif intent == "tension_radiation" and not has_connectors:
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='tension_radiation' without connectors between objects."
            suggestion = "Add connectors from the core object to the surrounding cards to convey forces around the thesis."
        elif intent == "nonlinear_loop" and not has_connectors:
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='nonlinear_loop' without connectors expressing the loop."
            suggestion = "Express feedback/retry paths with explicit connectors between cards."
        elif intent == "proportion_share" and not ({"pie", "donut", "stacked_bar", "stacked_column", "progress_bars"} & chart_types):
            mismatch_msg = f"Scene '{sc.id}' declares legacy visual_intent='proportion_share' without a share chart."
            suggestion = "Verify whether part-to-whole proportions are immediately visible."

        if mismatch_msg:
            findings.append(
                AuditFinding(
                    severity="warning",
                    tier="critique",
                    category="intent_form_alignment",
                    slide_num=first_slide,
                    scene_id=sc.id,
                    frame_index=0,
                    target_id=sc.id,
                    message=mismatch_msg,
                    suggestion=suggestion,
                    suggested_action="review_intent_visual_fit",
                )
            )


def _audit_design_critique(
    deck: DeckSpec,
    scene_frames: list[tuple[str, int, list[ResolvedFrame]]],
    findings: list[AuditFinding],
) -> None:
    """Emit non-blocking design_critique signals for uncrafted fallback stacks, unmarked forecasts, and flat dense tables."""
    import re

    est_cat_re = re.compile(r"^(?:FY)?\d{2,4}E$|^Y\d+E$", re.IGNORECASE)
    for sc_idx, sc in enumerate(deck.scenes):
        if sc.layout != "canvas":
            continue
        first_slide = scene_frames[sc_idx][1] if sc_idx < len(scene_frames) else 1
        has_spatial = any(o.geometry is not None or o.anchor is not None for o in sc.objects)
        if len(sc.objects) >= 4 and not sc.regions and not has_spatial:
            findings.append(
                AuditFinding(
                    severity="warning",
                    tier="critique",
                    category="design_critique",
                    slide_num=first_slide,
                    scene_id=sc.id,
                    frame_index=0,
                    target_id=sc.id,
                    message=(
                        f"Scene '{sc.id}' places {len(sc.objects)} objects into the implicit fallback 'main' vertical stack "
                        "without 'regions', 'geometry', or 'anchor'."
                    ),
                    suggestion="Consider composing intentional spatial relationships (geometry/anchor/z_index or explicit regions) instead of relying on the default stack.",
                    suggested_action="design_spatial_composition",
                )
            )

        for obj in sc.objects:
            if obj.kind == "chart" and obj.chart is not None and obj.chart.estimate_from is None:
                cats = obj.chart.categories
                est_indices = [i for i, c in enumerate(cats) if est_cat_re.match(c.strip())]
                if est_indices and 0 < est_indices[0] < len(cats):
                    findings.append(
                        AuditFinding(
                            severity="warning",
                            tier="critique",
                            category="design_critique",
                            slide_num=first_slide,
                            scene_id=sc.id,
                            frame_index=0,
                            target_id=obj.id,
                            message=f"Chart '{obj.id}' mixes historical and forecast ('{cats[est_indices[0]]}') categories without 'estimate_from'.",
                            suggestion=f"Consider setting estimate_from={est_indices[0]} so forecast periods are visually distinguished.",
                            suggested_action="consider_estimate_from",
                        )
                    )
            elif obj.kind == "table" and obj.table is not None:
                tb = obj.table
                if (
                    len(tb.rows) >= 4
                    and len(tb.headers) >= 4
                    and not tb.cell_tones
                    and not tb.target_rows
                    and not tb.highlight_rows
                    and not tb.highlight_cols
                ):
                    findings.append(
                        AuditFinding(
                            severity="warning",
                            tier="critique",
                            category="design_critique",
                            slide_num=first_slide,
                            scene_id=sc.id,
                            frame_index=0,
                            target_id=obj.id,
                            message=f"Dense table '{obj.id}' ({len(tb.rows)}x{len(tb.headers)}) has no visual hierarchy markers.",
                            suggestion="Consider highlighting the focal row/column via target_rows, cell_tones, highlight_rows, or highlight_cols.",
                            suggested_action="consider_table_hierarchy",
                        )
                    )


# Badges are eyebrows ("成本", "2023", "PROFIT CENTER"); epistemic status is a property
# of a story claim, and printing it on the slide spends a line to tell the audience
# something about our own reasoning instead of about the subject.
EPISTEMIC_BADGES = (
    "FACT", "THESIS", "INFERENCE", "CLAIM", "HYPOTHESIS", "COUNTER", "EVIDENCE", "OPINION",
    "SPECULATION", "ESTIMATE",
    "事实", "已证实", "推论", "推断", "论点", "假设", "推测", "反证", "估计",
    # framing words: they classify the sentence instead of naming its subject
    "范式", "取舍", "洞察", "结论", "主张", "观点", "风险", "机会", "要点", "核心",
)


def _badge_is_epistemic(badge: str | None) -> bool:
    if not badge:
        return False
    upper = badge.strip().upper()
    return any(upper.startswith(token) for token in EPISTEMIC_BADGES)


def _audit_cross_page_consistency(
    deck: DeckSpec,
    scene_frames: list[tuple[str, int, list[ResolvedFrame]]],
    findings: list[AuditFinding],
) -> None:
    """Detect abrupt cross-scene density jumps, variant drift, visual monotony, and card text bloat."""
    _audit_intent_form_alignment(deck, scene_frames, findings)
    _audit_design_critique(deck, scene_frames, findings)
    # 0. Card & Callout text-layer bloat check (per-object)
    for sc_idx, sc in enumerate(deck.scenes):
        if sc.layout != "canvas":
            continue
        first_slide = scene_frames[sc_idx][1] if sc_idx < len(scene_frames) else 1
        for obj in sc.objects:
            badge_value = getattr(obj, "badge", None)
            if obj.kind == "callout" and badge_value:
                # A callout is a claim plus its evidence. The kicker above it only ever
                # repeated the genre ("范式", "论点", "取舍", "HERO"), so it is redundant by
                # construction rather than by wording — every callout badge is noise.
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="callout_badge",
                        slide_num=first_slide,
                        scene_id=sc.id,
                        frame_index=0,
                        target_id=obj.id,
                        message=f"Callout '{obj.id}' carries the kicker '{badge_value}'.",
                        suggestion=(
                            "Drop it: a callout already reads as the page's conclusion. Put the "
                            "claim in 'label' and the support in 'sublabel' if the kicker was "
                            "carrying content."
                        ),
                        suggested_action="drop_callout_badge",
                    )
                )
            if obj.kind in ("card", "callout") and _badge_is_epistemic(badge_value):
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="epistemic_badge",
                        slide_num=first_slide,
                        scene_id=sc.id,
                        frame_index=0,
                        message=(
                            f"'{obj.id}' prints epistemic status '{badge_value}' on the slide."
                        ),
                        suggestion=(
                            "Drop the badge: the claim type already lives in story_model.claims[].type "
                            "and is checked by audit. A badge should name the subject (a unit, a year, a "
                            "segment), not tell the audience whether we are sure."
                        ),
                        target_id=obj.id,
                        suggested_action="drop_epistemic_badge",
                    )
                )

            layers = [name for name in ("badge", "metric", "label", "sublabel") if getattr(obj, name, None)]
            if obj.kind == "card" and obj.surface != "borderless" and len(layers) >= 3:
                # A metric card used to be exempt, which made "number + name + caption"
                # the sanctioned shape and every KPI strip three lines tall. The card's
                # default is one line; two (metric + name) is the KPI form. The third
                # line belongs in presenter notes.
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="card_text_bloat",
                        slide_num=first_slide,
                        scene_id=sc.id,
                        frame_index=0,
                        target_id=obj.id,
                        message=(
                            f"Card '{obj.id}' stacks {len(layers)} text layers "
                            f"({', '.join(layers)}); a card carries one line, a KPI two."
                        ),
                        suggestion=(
                            "Drop 'sublabel' (move the text into 'note' / presenter notes) or "
                            "split the card; keep 'badge + metric + label' for the one card that "
                            "needs a unit and a name."
                        ),
                        suggested_action="move_sublabel_to_note",
                    )
                )
            elif (
                obj.kind == "callout"
                and obj.surface != "borderless"
                and not obj.metric
                and obj.badge
                and obj.label
                and obj.sublabel
                and len(obj.sublabel.strip()) > 28
            ):
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="callout_text_bloat",
                        slide_num=first_slide,
                        scene_id=sc.id,
                        frame_index=0,
                        target_id=obj.id,
                        message=f"Callout '{obj.id}' packs 3 text layers with long sublabel prose ({len(obj.sublabel.strip())} chars).",
                        suggestion="Move explanatory context into 'note' and keep 'sublabel' concise.",
                        suggested_action="move_sublabel_to_note",
                    )
                )

    if len(scene_frames) < 2:
        return

    # 1. Adjacent-scene density jump check
    prev_sid, _, prev_list = scene_frames[0]
    prev_count = _final_element_count(prev_list[-1]) if prev_list else 0
    for sid, first_slide, frames in scene_frames[1:]:
        cur_count = _final_element_count(frames[-1]) if frames else 0
        if prev_count == 1 and cur_count >= 7:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="cross_page_consistency",
                    slide_num=first_slide + max(0, len(frames) - 1),
                    scene_id=sid,
                    frame_index=max(0, len(frames) - 1),
                    message=(
                        f"Abrupt visual density jump from scene '{prev_sid}' ({prev_count} element) "
                        f"to '{sid}' ({cur_count} elements)."
                    ),
                    suggestion="Consider splitting dense scenes or adding an intermediate transition frame.",
                    suggested_action="balance_scene_density",
                )
            )
        prev_sid, prev_count = sid, cur_count

    # 2. Same-ID element variant continuity across scenes
    seen_variants: dict[str, tuple[str, str]] = {}
    for sid, first_slide, frames in scene_frames:
        if not frames:
            continue
        last_frame = frames[-1]
        for box in last_frame.boxes:
            if box.kind not in ("card", "callout") or "__" in box.id:
                continue
            prev = seen_variants.get(box.id)
            if prev is None:
                seen_variants[box.id] = (box.variant, sid)
            elif prev[0] != box.variant:
                findings.append(
                    AuditFinding(
                        severity="warning",
                        category="cross_page_consistency",
                        slide_num=first_slide + len(frames) - 1,
                        scene_id=sid,
                        frame_index=len(frames) - 1,
                        target_id=box.id,
                        message=(
                            f"Object '{box.id}' changed variant from '{prev[0]}' (scene '{prev[1]}') "
                            f"to '{box.variant}' (scene '{sid}')."
                        ),
                        suggestion="Keep semantic variants consistent for recurring objects across scenes.",
                        suggested_action="align_recurring_variant",
                    )
                )

    # 3. Fragmented scene background overrides check
    if len(deck.scenes) >= 3:
        bg_override_count = sum(
            1 for sc in deck.scenes if sc.palette_overrides and "bg_hex" in sc.palette_overrides
        )
        if bg_override_count > len(deck.scenes) / 2.0:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="cross_page_consistency",
                    slide_num=1,
                    scene_id=deck.scenes[0].id,
                    frame_index=0,
                    message=(
                        f"{bg_override_count}/{len(deck.scenes)} scenes override 'palette.bg_hex', "
                        "which may fragment deck-wide visual continuity."
                    ),
                    suggestion="Use a single deck-level theme or palette and reserve bg_hex overrides for key chapter dividers.",
                    suggested_action="unify_deck_palette",
                )
            )

    # 4. Visual monotony checks: >= 3 consecutive identical layouts or 100% filled-card decks
    if len(deck.scenes) >= 3:
        streak = 1
        for i in range(1, len(deck.scenes)):
            cur_sc = deck.scenes[i]
            prev_sc = deck.scenes[i - 1]
            same_layout = cur_sc.layout == prev_sc.layout
            if same_layout and cur_sc.layout == "canvas":
                cur_regions = tuple((r.col, r.row, r.col_span, r.row_span) for r in cur_sc.regions)
                prev_regions = tuple((r.col, r.row, r.col_span, r.row_span) for r in prev_sc.regions)
                cur_sig = (
                    cur_regions,
                    tuple(sorted(o.kind for o in cur_sc.objects)),
                    getattr(cur_sc, "show_title", True),
                )
                prev_sig = (
                    prev_regions,
                    tuple(sorted(o.kind for o in prev_sc.objects)),
                    getattr(prev_sc, "show_title", True),
                )
                same_layout = cur_sig == prev_sig
            if same_layout:
                streak += 1
                if streak == 3:
                    first_slide = scene_frames[i][1]
                    findings.append(
                        AuditFinding(
                            severity="warning",
                            tier="critique",
                            category="visual_monotony",
                            slide_num=first_slide,
                            scene_id=cur_sc.id,
                            frame_index=0,
                            message=f"3+ consecutive scenes share identical '{cur_sc.layout}' structure ending at '{cur_sc.id}'.",
                            suggestion="Review whether identical structure aids horizontal comparison (keep it intentionally if so); otherwise vary composition to reflect narrative shift.",
                            suggested_action="review_rhythm_necessity",
                        )
                    )
            else:
                streak = 1

        # Per-scene / contiguous-run check so 1 chart cannot mask 15 filled-card slides
        monotone_card_total = 0
        monotone_scene_ids: list[str] = []
        monotone_first_slide = 1
        for sc_id, first_slide, frames in scene_frames:
            if not frames:
                continue
            lf = frames[-1]
            scene_has_rich = bool(lf.charts or lf.tables or lf.edges)
            scene_cards = [b for b in lf.boxes if b.kind in ("card", "callout") and "__" not in b.id]
            scene_filled = sum(1 for b in scene_cards if getattr(b, "surface", "filled") == "filled")
            if scene_cards and scene_filled == len(scene_cards) and not scene_has_rich:
                if not monotone_scene_ids:
                    monotone_first_slide = first_slide
                monotone_card_total += scene_filled
                monotone_scene_ids.append(sc_id)
            else:
                if len(monotone_scene_ids) >= 3 and monotone_card_total >= 6:
                    findings.append(
                        AuditFinding(
                            severity="warning",
                            tier="critique",
                            category="visual_monotony",
                            slide_num=monotone_first_slide,
                            scene_id=monotone_scene_ids[0],
                            frame_index=0,
                            message=(
                                f"All {monotone_card_total} cards across {len(monotone_scene_ids)} consecutive scenes "
                                f"({', '.join(monotone_scene_ids)}) use 'surface=filled' with no charts, diagrams, or borderless typography."
                            ),
                            suggestion="Consider whether borderless typography, accent_bar cards, ghost frames, or diagrams would clarify hierarchy better than uniform filled boxes.",
                            suggested_action="review_surface_variety",
                        )
                    )
                monotone_card_total = 0
                monotone_scene_ids = []
        if len(monotone_scene_ids) >= 3 and monotone_card_total >= 6:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="visual_monotony",
                    slide_num=monotone_first_slide,
                    scene_id=monotone_scene_ids[0],
                    frame_index=0,
                    message=(
                        f"All {monotone_card_total} cards across {len(monotone_scene_ids)} consecutive scenes "
                        f"({', '.join(monotone_scene_ids)}) use 'surface=filled' with no charts, diagrams, or borderless typography."
                    ),
                    suggestion="Use surface='borderless' for hero numbers/thesis statements, surface='ghost' for lightweight groups, or add nonlinear diagrams/charts.",
                    suggested_action="reduce_filled_card_monotony",
                )
            )

        # 4b. Primitive monotony: a deck can vary surfaces forever and still be 100% cards.
        card_only_ids: list[str] = []
        card_only_slides: list[int] = []
        for sc_id, first_slide, frames in scene_frames:
            if not frames:
                continue
            lf = frames[-1]
            structural = bool(lf.charts or lf.tables or lf.images or lf.edges)
            boxish = [b for b in lf.boxes if b.kind in ("card", "callout") and "__" not in b.id]
            prose = [t for t in lf.textboxes if t.text.strip()]
            if boxish and not structural and len(boxish) >= len(prose):
                if not card_only_ids:
                    card_only_slides = [first_slide]
                card_only_ids.append(sc_id)
            else:
                if len(card_only_ids) >= 3:
                    findings.append(
                        AuditFinding(
                            severity="warning",
                            tier="critique",
                            category="primitive_monotony",
                            slide_num=card_only_slides[0] if card_only_slides else 1,
                            scene_id=card_only_ids[0],
                            frame_index=0,
                            message=(
                                f"{len(card_only_ids)} consecutive scenes ({', '.join(card_only_ids)}) are "
                                "built only from cards and text; no chart, table, image or diagram."
                            ),
                            suggestion=(
                                "Answer the same point with the primitive that fits it: a table for "
                                "enumerated rows, a chart for a magnitude, an image for a subject, "
                                "text typography for a single claim. Cards are for discrete items "
                                "that need a frame, not the default container."
                            ),
                            suggested_action="vary_primitives",
                        )
                    )
                card_only_ids = []
                card_only_slides = []
        if len(card_only_ids) >= 3:
            findings.append(
                AuditFinding(
                    severity="warning",
                    tier="critique",
                    category="primitive_monotony",
                    slide_num=card_only_slides[0] if card_only_slides else 1,
                    scene_id=card_only_ids[0],
                    frame_index=0,
                    message=(
                        f"{len(card_only_ids)} consecutive scenes ({', '.join(card_only_ids)}) are "
                        "built only from cards and text."
                    ),
                    suggestion="Swap at least one for a table, chart, image or plain typography page.",
                    suggested_action="vary_primitives",
                )
            )

        # 4b-2. Chart monotony: "has a chart" is not variety — the form has to change too.
        chart_types = [
            str(obj.chart.chart_type)
            for sc in deck.scenes
            if sc.layout == "canvas"
            for obj in sc.objects
            if obj.kind == "chart" and obj.chart is not None
        ]
        if len(chart_types) >= 3:
            counts = Counter(chart_types)
            dominant, hits = counts.most_common(1)[0]
            if hits / len(chart_types) >= 0.7:
                first_chart_slide = next(
                    (first for _sid, first, frames in scene_frames if frames and frames[-1].charts),
                    1,
                )
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="chart_monotony",
                        slide_num=first_chart_slide,
                        scene_id=str(getattr(deck.scenes[0], "id", "")),
                        frame_index=0,
                        message=(
                            f"{hits} of {len(chart_types)} charts are '{dominant}'; the deck answers "
                            "every data question with the same form."
                        ),
                        suggestion=(
                            "Match the form to the question: a trend is 'line'/'area', a step-by-step "
                            "build is 'waterfall', a range or target band is 'football_field', progress "
                            "against a goal is 'progress_bars', a profile across dimensions is 'radar', "
                            "part-to-whole is 'pie'/'donut' or 'stacked_*', correlation is 'scatter'."
                        ),
                        suggested_action="vary_chart_forms",
                    )
                )

        # 4c. Deck-level: a long deck that never uses a structural primitive is a
        # slide-deck-shaped document, not a designed deck.
        canvas_scenes_all = [sc for sc in deck.scenes if sc.layout == "canvas"]
        if len(canvas_scenes_all) >= 5:
            kinds_used = {
                o.kind for sc in canvas_scenes_all for o in sc.objects if getattr(o, "kind", "")
            }
            if not kinds_used & {"chart", "table", "image"}:
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="no_structural_primitive",
                        slide_num=scene_frames[0][1] if scene_frames else 1,
                        scene_id=str(getattr(canvas_scenes_all[0], "id", "")),
                        frame_index=0,
                        message=(
                            f"{len(canvas_scenes_all)} canvas scenes and none uses a chart, table or "
                            "image; every page is cards and text."
                        ),
                        suggestion=(
                            "Pick the two or three pages whose point is a magnitude, a set of rows or a "
                            "subject and give them the primitive that carries it."
                        ),
                        suggested_action="vary_primitives",
                    )
                )

        # Deck-level header-skeleton monotony check: all >=3 canvas scenes locking to top header
        canvas_scenes = [sc for sc in deck.scenes if sc.layout == "canvas"]
        if len(canvas_scenes) >= 3 and all(getattr(sc, "show_title", True) for sc in canvas_scenes):
            has_hero_tb = any(
                o.kind == "textbox" and (o.font_size or 0.0) >= 60.0
                for sc in canvas_scenes
                for o in sc.objects
            )
            if not has_hero_tb:
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="visual_monotony",
                        slide_num=1,
                        scene_id=canvas_scenes[0].id,
                        frame_index=0,
                        message=(
                            f"All {len(canvas_scenes)} canvas scenes use the default top header bar (show_title=true) "
                            "with no bespoke full-canvas or hero-typography composition."
                        ),
                        suggestion="Use show_title=false with geometry/anchor spatial composition or hero textbox (>=60pt) on key slides.",
                        suggested_action="vary_header_composition",
                    )
                )

        # Deck-level visual idiom diversity check (>=4 scenes with canvas relying solely on basic cards/column/table)
        if len(deck.scenes) >= 4 and any(sc.layout == "canvas" for sc in deck.scenes):
            idioms: set[str] = set()
            for sc in deck.scenes:
                for o in sc.objects:
                    if o.kind == "chart" and o.chart is not None:
                        idioms.add(f"chart:{o.chart.chart_type}")
                    elif o.kind == "textbox" and (o.font_size or 0.0) >= 60.0:
                        idioms.add("hero_textbox")
                    elif o.kind == "table":
                        idioms.add("table")
                    elif o.kind in ("card", "callout"):
                        idioms.add(f"{o.kind}:{o.surface}")
            rich_idioms = {
                "chart:waterfall",
                "chart:line",
                "chart:area",
                "chart:pie",
                "chart:donut",
                "chart:scatter",
                "chart:stacked_column",
                "chart:stacked_bar",
                "hero_textbox",
            }
            if len(idioms) <= 2 and not (idioms & rich_idioms):
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier="critique",
                        category="visual_monotony",
                        slide_num=1,
                        scene_id=deck.scenes[0].id,
                        frame_index=0,
                        message=f"Deck has {len(deck.scenes)} scenes but uses only {len(idioms)} basic visual idioms ({', '.join(sorted(idioms))}).",
                        suggestion="Diagnostic note: verify whether this uniform visual vocabulary is intentional for consistent comparison, or if richer visual metaphors would help.",
                        suggested_action="review_visual_idiom_range",
                    )
                )

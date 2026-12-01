"""Modular visual, anchor-stability, story-fidelity, and cross-page consistency audit engine."""

from __future__ import annotations

from typing import Any

from keyflow.audit.consistency import _audit_cross_page_consistency
from keyflow.audit.geometry import (
    _audit_frame,
    _audit_theme_aesthetics,
    _overlap_area,
    _text_units,
)
from keyflow.audit.report import AuditFinding, AuditReport, Severity, select_review_slides
from keyflow.audit.story_fidelity import _audit_story_fidelity, _badge_is_factual
from keyflow.audit.style import _audit_style_conformance
from keyflow.layouts import ResolvedFrame, resolve_scene
from keyflow.pace import pace_deck
from keyflow.palettes import apply_palette_overrides, get_palette
from keyflow.schema import DeckSpec, parse_deck, validate_deck


def audit_deck(
    deck_or_raw: DeckSpec | dict[str, Any],
    *,
    strict: bool = False,
) -> AuditReport:
    """Run Tier 1 deterministic geometry, stability, contrast, and consistency audit on a deck."""
    schema_warnings: list[AuditFinding] = []
    if isinstance(deck_or_raw, dict):
        validation = validate_deck(deck_or_raw)
        if not validation.valid:
            findings = [
                AuditFinding(
                    severity="error",
                    category="schema_invalid",
                    slide_num=1,
                    scene_id="",
                    frame_index=0,
                    message=err,
                    suggestion="Fix schema validation errors reported by `keyflow validate` first.",
                    suggested_action="fix_schema",
                )
                for err in validation.errors
            ]
            return AuditReport(slide_count=0, errors=findings, review_slides=[])
        materialized = pace_deck(deck_or_raw, overwrite_existing=False)
        deck = parse_deck(materialized)
        schema_warnings = [
            AuditFinding(
                severity="warning",
                category="schema_warning",
                slide_num=1,
                scene_id="",
                frame_index=0,
                message=warn,
                suggestion="Address the schema warning reported by `keyflow validate`; "
                "it usually means a field has no effect here.",
                suggested_action="fix_schema_warning",
            )
            for warn in validation.warnings
        ]
    else:
        deck = deck_or_raw

    base_theme = apply_palette_overrides(get_palette(deck.palette_id), deck.palette_overrides)
    all_findings: list[AuditFinding] = list(schema_warnings)
    _audit_theme_aesthetics(base_theme, scene_id=deck.scenes[0].id if deck.scenes else "", slide_num=1, findings=all_findings)
    all_frames: list[ResolvedFrame] = []
    scene_ranges: list[tuple[str, int, int]] = []
    scene_frames_meta: list[tuple[str, int, list[ResolvedFrame]]] = []
    has_cover = bool(deck.cover is not None and deck.cover.enabled)
    slide_num = 2 if has_cover else 1
    min_scale = 1.0

    for scene in deck.scenes:
        scene_base = get_palette(scene.palette_id) if scene.palette_id else base_theme
        scene_theme = apply_palette_overrides(scene_base, scene.palette_overrides)
        if scene.palette_overrides:
            _audit_theme_aesthetics(scene_theme, scene_id=scene.id, slide_num=slide_num, findings=all_findings)
        resolved = resolve_scene(
            scene,
            deck.slide_width,
            deck.slide_height,
        )
        first_slide = slide_num
        scene_ranges.append((scene.id, first_slide, len(resolved)))
        scene_frames_meta.append((scene.id, first_slide, resolved))
        all_frames.extend(resolved)
        for frame in resolved:
            min_scale = min(min_scale, frame.scale)
            _audit_frame(
                frame,
                slide_num=slide_num,
                slide_w=deck.slide_width,
                slide_h=deck.slide_height,
                findings=all_findings,
                theme=scene_theme,
            )
            slide_num += 1

    _audit_story_fidelity(deck, scene_ranges, all_findings)
    if deck.style:
        from keyflow.styles import STYLES

        style_spec = STYLES.get(deck.style)
        if style_spec is not None:
            _audit_style_conformance(style_spec, deck, scene_ranges, all_findings)
    _audit_cross_page_consistency(deck, scene_frames_meta, all_findings)

    errors: list[AuditFinding] = []
    warnings: list[AuditFinding] = []
    for item in all_findings:
        if item.severity == "error" or (strict and item.tier != "critique"):
            errors.append(item)
        else:
            warnings.append(item)

    review_slides = select_review_slides(scene_ranges, all_findings)
    return AuditReport(
        slide_count=slide_num - 1,
        errors=errors,
        warnings=warnings,
        review_slides=review_slides,
        min_scale=min_scale,
    )


__all__ = [
    "Severity",
    "AuditFinding",
    "AuditReport",
    "select_review_slides",
    "audit_deck",
]

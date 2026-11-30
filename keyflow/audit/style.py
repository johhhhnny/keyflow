"""Style-conformance audit: does this deck actually follow the design system it names?

`keyflow validate` answers "is this document well formed". This module answers a
different question -- "is this document still the style it claims to be" -- and
it is the part that used to live only in prose: an off-scale font size, a
primitive the visual direction cannot carry, or a slide that quietly grew past
the density the style allows.
"""

from __future__ import annotations

from keyflow.audit.report import AuditFinding
from keyflow.schema import DeckSpec
from keyflow.styles import StyleSpec

_WARNING_TIER = "engineering"


def _fmt_scale(style: StyleSpec) -> str:
    return ", ".join(f"{size:g}" for size in style.type_scale)


def _is_hero(scene: object, style: StyleSpec) -> bool:
    """A hero slide is full-bleed and carries a display-size headline."""
    if getattr(scene, "show_title", True):
        return False
    return any(
        getattr(obj, "kind", "") == "textbox"
        and float(getattr(obj, "font_size", 0.0) or 0.0) >= style.density.hero_font_size
        for obj in getattr(scene, "objects", ())
    )


def _audit_style_conformance(
    style: StyleSpec,
    deck: DeckSpec,
    scene_ranges: list[tuple[str, int, int]],
    findings: list[AuditFinding],
) -> None:
    """Flag scenes that drift from the named style rather than from readability floors."""
    scale = _fmt_scale(style)
    for idx, scene in enumerate(deck.scenes):
        slide_num = scene_ranges[idx][1] if idx < len(scene_ranges) else 1
        objects = list(getattr(scene, "objects", ()) or ())
        if not objects:
            continue

        hero = _is_hero(scene, style)
        object_limit = style.density.hero_max_objects if hero else style.density.max_objects
        if len(objects) > object_limit:
            findings.append(
                AuditFinding(
                    severity="warning",
                    tier=_WARNING_TIER,
                    category="style_density",
                    slide_num=slide_num,
                    scene_id=str(getattr(scene, "id", "")),
                    frame_index=0,
                    message=(
                        f"Scene '{getattr(scene, 'id', '')}' holds {len(objects)} objects; "
                        f"style '{style.id}' keeps {'hero ' if hero else ''}slides at {object_limit} or fewer."
                    ),
                    suggestion=(
                        "Split the scene, or promote the remaining points to their own frame "
                        "with a step so the slide stays scannable."
                    ),
                    target_id=str(getattr(scene, "id", "")),
                    suggested_action="split_scene_or_reduce_objects",
                )
            )

        cards = sum(1 for obj in objects if getattr(obj, "kind", "") in ("card", "callout"))
        if cards > style.density.max_cards:
            findings.append(
                AuditFinding(
                    severity="warning",
                    tier=_WARNING_TIER,
                    category="style_density",
                    slide_num=slide_num,
                    scene_id=str(getattr(scene, "id", "")),
                    frame_index=0,
                    message=(
                        f"Scene '{getattr(scene, 'id', '')}' uses {cards} cards; "
                        f"style '{style.id}' allows {style.density.max_cards}."
                    ),
                    suggestion="Merge related cards or move detail into presenter notes.",
                    target_id=str(getattr(scene, "id", "")),
                    suggested_action="reduce_cards",
                )
            )

        for obj in objects:
            oid = str(getattr(obj, "id", ""))
            kind = str(getattr(obj, "kind", ""))
            if style.allowed_kinds and kind and kind not in style.allowed_kinds:
                findings.append(
                    AuditFinding(
                        severity="warning",
                        tier=_WARNING_TIER,
                        category="style_primitive",
                        slide_num=slide_num,
                        scene_id=str(getattr(scene, "id", "")),
                        frame_index=0,
                        message=(
                            f"Object '{oid}' uses '{kind}', which style '{style.id}' does not carry "
                            f"(allowed: {', '.join(sorted(style.allowed_kinds))})."
                        ),
                        suggestion=f"Rebuild '{oid}' with an allowed primitive or drop the scene style.",
                        target_id=oid,
                        suggested_action="use_allowed_primitive",
                    )
                )

            if kind == "textbox":
                size = float(getattr(obj, "font_size", 0.0) or 0.0)
                if size and not style.on_scale(size):
                    findings.append(
                        AuditFinding(
                            severity="warning",
                            tier=_WARNING_TIER,
                            category="style_type_scale",
                            slide_num=slide_num,
                            scene_id=str(getattr(scene, "id", "")),
                            frame_index=0,
                            message=(
                                f"Textbox '{oid}' sets {size:g}pt, off the '{style.id}' type scale ({scale})."
                            ),
                            suggestion=f"Snap '{oid}' to {scale} so the deck keeps one typographic rhythm.",
                            target_id=oid,
                            suggested_action="snap_to_type_scale",
                        )
                    )

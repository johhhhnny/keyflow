"""Story-model epistemic alignment, source grounding, and metric-scope checks."""

from __future__ import annotations

from collections.abc import Sequence

from keyflow.audit.report import AuditFinding
from keyflow.schema import DeckSpec, SceneSpec

_FACTUAL_BADGES = ("FACT", "REPORTED", "VERIFIED", "DATA", "事实", "已证实")


def _badge_is_factual(badge: str | None) -> bool:
    if not badge:
        return False
    upper = badge.strip().upper()
    return any(upper.startswith(prefix) for prefix in _FACTUAL_BADGES)


def _clip(text: str, limit: int = 56) -> str:
    """Shorten a claim for a one-line finding message."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def _audit_story_fidelity(
    deck: DeckSpec,
    scene_ranges: list[tuple[str, int, int]],
    findings: list[AuditFinding],
) -> None:
    """Verify Stage 0 story_model alignment: source quotes, epistemic tags, metric-scope purity, and zero dropped claims."""
    sm = deck.story_model
    if sm is None or not sm.claims:
        return

    claims_by_id = {c.id: c for c in sm.claims}
    referenced_ids: set[str] = set()

    def _inspect_refs(
        target_id: str,
        refs: Sequence[str],
        badge: str | None = None,
        *,
        scene: SceneSpec,
        first_slide: int,
        scopes: set[str],
    ) -> None:
        """Flag a badge that claims fact while citing inference, and collect scopes."""
        for cid in refs:
            referenced_ids.add(cid)
            cl = claims_by_id.get(cid)
            if cl is None:
                continue
            if cl.metric_scope:
                scopes.add(cl.metric_scope)
            if badge and _badge_is_factual(badge) and cl.type in ("inference", "thesis", "example"):
                findings.append(
                    AuditFinding(
                        severity="error",
                        category="epistemic_mismatch",
                        slide_num=first_slide,
                        scene_id=scene.id,
                        frame_index=0,
                        message=f"Element '{target_id}' carries factual badge '{badge}' while referencing {cl.type} claim '{cid}'.",
                        suggestion=(
                            f"Remove the factual badge from '{target_id}' — claim type belongs in "
                            f"story_model ('{cid}' is {cl.type}) — or reference a verified 'fact' claim."
                        ),
                        target_id=target_id,
                        suggested_action="mark_as_inference_or_thesis",
                    )
                )

    for scene, (_, first_slide, _) in zip(deck.scenes, scene_ranges, strict=True):
        scene_scopes: set[str] = set()
        if scene.metric_scope:
            scene_scopes.add(scene.metric_scope)
        _inspect_refs(scene.id, scene.evidence_refs, scene=scene, first_slide=first_slide, scopes=scene_scopes)
        for obj in scene.objects:
            _inspect_refs(
                obj.id, obj.evidence_refs, obj.badge,
                scene=scene, first_slide=first_slide, scopes=scene_scopes,
            )
        if len(scene_scopes) > 1:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="scope_mixing",
                    slide_num=first_slide,
                    scene_id=scene.id,
                    frame_index=0,
                    message=f"Scene '{scene.id}' mixes multiple metric scopes: {', '.join(sorted(scene_scopes))}.",
                    suggestion=f"Split distinct denominators/metric_scopes across separate scenes instead of mixing them in '{scene.id}'.",
                    target_id=scene.id,
                    suggested_action="split_metric_scopes",
                )
            )

    for cl in sm.claims:
        if cl.type == "fact" and not cl.source_quote and not cl.source_id:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="unsourced_fact",
                    slide_num=1,
                    scene_id="",
                    frame_index=0,
                    message=(
                        f"Fact claim '{cl.id}' ({_clip(cl.claim)!r}) is missing "
                        "'source_quote' or 'source_id'."
                    ),
                    suggestion=f"Attach a verbatim 'source_quote' or 'source_id' to fact claim '{cl.id}'.",
                    target_id=cl.id,
                    suggested_action="add_source_quote",
                )
            )

    for cl in sm.claims:
        if cl.type in ("thesis", "counter_evidence") and cl.id not in referenced_ids:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="dropped_story_claim",
                    slide_num=1,
                    scene_id="",
                    frame_index=0,
                    message=(
                        f"Critical {cl.type} claim '{cl.id}' ({_clip(cl.claim)!r}) "
                        "in story_model is not referenced by any scene."
                    ),
                    suggestion=f"Reference '{cl.id}' via 'evidence_refs' in a scene so Stage 0 key arguments are not dropped.",
                    target_id=cl.id,
                    suggested_action="reference_claim_in_scene",
                )
            )



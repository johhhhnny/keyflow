"""Stage 2 progressive pacing engine: expand full-state scene graphs into step-by-step frames."""

from __future__ import annotations

import copy
from typing import Any, Literal

from keyflow.objects.registry import OBJECT_PACERS
from keyflow.schema import compute_dag_layers

DensityMode = Literal["standard", "compact"]






















def _canvas_object_note(obj: dict[str, Any]) -> str:
    if obj.get("note"):
        return str(obj["note"])
    kind = obj.get("kind", "")
    if kind in ("card", "callout", "shape"):
        parts = [str(obj.get("label") or obj["id"])]
        if obj.get("metric"):
            parts.insert(0, str(obj["metric"]))
        if obj.get("sublabel"):
            parts.append(str(obj["sublabel"]))
        return " · ".join(parts)
    if kind == "chart":
        ch = obj.get("chart") or {}
        return str(ch.get("title") or obj["id"])
    if kind == "table":
        tb = obj.get("table") or {}
        return str(tb.get("title") or obj["id"])
    if kind == "textbox":
        return str(obj.get("text") or obj["id"])
    return str(obj["id"])


def _step_counts(total: int, max_steps: int = 4) -> list[int]:
    """Return strictly increasing cumulative counts ending at total, capped at max_steps."""
    if total <= 1:
        return [total] if total == 1 else []
    if total <= max_steps:
        return list(range(1, total + 1))
    counts: list[int] = []
    for i in range(1, max_steps + 1):
        c = max(1, round(total * i / max_steps))
        if not counts or c > counts[-1]:
            counts.append(c)
    if counts[-1] != total:
        counts[-1] = total
    return counts


def _pace_canvas(scene: dict[str, Any], density: DensityMode) -> list[dict[str, Any]]:
    """Expand a freeform canvas scene deterministically by object step and chart/table/diagram reveal rules."""
    objects: list[dict[str, Any]] = scene.get("objects", [])
    if not objects:
        return [{"visible_objects": [], "notes": str(scene.get("intro_note") or scene.get("title", ""))}]

    if density == "compact":
        has_progressive_sub = any(
            (o.get("kind") == "chart" and (o.get("chart") or {}).get("reveal", "whole") != "whole")
            or (o.get("kind") == "table" and (o.get("table") or {}).get("reveal", "whole") != "whole")
            for o in objects
        )
        if not has_progressive_sub and len({int(o.get("step", 1)) for o in objects}) <= 1:
            return [
                {
                    "visible_objects": [str(o["id"]) for o in objects],
                    "notes": "；".join(_canvas_object_note(o) for o in objects),
                }
            ]

    frames: list[dict[str, Any]] = []
    step_values = sorted({int(o.get("step", 1)) for o in objects})
    intro_note = str(scene["intro_note"]).strip() if scene.get("intro_note") else ""

    visible: list[str] = []
    committed_states: dict[str, dict[str, Any]] = {}

    for step_num in step_values:
        batch = [o for o in objects if int(o.get("step", 1)) == step_num]
        batch_ids = [str(o["id"]) for o in batch]
        visible.extend(batch_ids)

        # Expand progressive sub-stages via registered object pacers
        sub_stages: list[tuple[dict[str, dict[str, Any]], str]] = []
        prog_oids: set[str] = set()
        if density == "standard":
            for obj in batch:
                oid = str(obj["id"])
                kind = str(obj.get("kind") or "")
                pacer_fn = OBJECT_PACERS.get(kind)
                if pacer_fn is None:
                    continue
                obj_stages, final_state = pacer_fn(
                    obj,
                    _canvas_object_note(obj),
                    expand_frames_fn=expand_scene_frames,
                )
                if obj_stages:
                    prog_oids.add(oid)
                    sub_stages.extend(obj_stages)
                if final_state is not None:
                    committed_states[oid] = final_state

        if not sub_stages:
            frame_obj: dict[str, Any] = {
                "visible_objects": list(visible),
                "notes": "；".join(_canvas_object_note(o) for o in batch),
            }
            if committed_states:
                frame_obj["object_states"] = copy.deepcopy(committed_states)
            frames.append(frame_obj)
        else:
            base_states = copy.deepcopy(committed_states)
            for oid in batch_ids:
                base_states.pop(oid, None)
            non_prog_notes = [_canvas_object_note(o) for o in batch if str(o["id"]) not in prog_oids]
            running_batch_states: dict[str, dict[str, Any]] = {}
            for idx, (delta_state, sub_note) in enumerate(sub_stages):
                merged = copy.deepcopy(base_states)
                for r_id, r_st in running_batch_states.items():
                    merged[r_id] = copy.deepcopy(r_st)
                for k_id, k_st in delta_state.items():
                    merged[k_id] = copy.deepcopy(k_st)
                    running_batch_states[k_id] = copy.deepcopy(k_st)
                note_txt = sub_note
                if idx == 0 and non_prog_notes:
                    note_txt = "；".join([*non_prog_notes, sub_note]) if sub_note else "；".join(non_prog_notes)
                frame_obj = {
                    "visible_objects": list(visible),
                    "notes": note_txt,
                }
                if merged:
                    frame_obj["object_states"] = merged
                frames.append(frame_obj)

    if intro_note and frames:
        first_note = str(frames[0].get("notes") or "")
        if intro_note not in first_note:
            frames[0]["notes"] = f"{intro_note}；{first_note}" if first_note else intro_note

    return frames or [{"visible_objects": [], "notes": str(scene.get("title", ""))}]


_PACERS = {"canvas": _pace_canvas}


from keyflow.schema.models import resolve_scene_layout


def expand_scene_frames(scene: dict[str, Any], *, density: DensityMode = "standard") -> list[dict[str, Any]]:
    """Deterministically expand a Stage 1 full-state scene dict into progressive frames."""
    layout = resolve_scene_layout(scene)
    pacer = _PACERS.get(layout)
    if pacer is None:
        raise ValueError(f"Unsupported layout {layout!r} in scene {scene.get('id', '<unknown>')!r}.")
    return pacer(scene, density)


def pace_deck(
    raw_deck: dict[str, Any],
    *,
    density: DensityMode | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Return a copy of raw_deck with progressive 'frames' materialized for auto-paced scenes."""
    deck = copy.deepcopy(raw_deck)
    for scene in deck.get("scenes", []):
        has_frames = bool(scene.get("frames"))
        scene_pacing = scene.get("pacing", "manual" if has_frames else "auto")
        if overwrite_existing or not has_frames or scene_pacing in ("auto", "compact"):
            if not overwrite_existing and has_frames and scene_pacing == "manual":
                continue
            eff_density: DensityMode = density or ("compact" if scene_pacing == "compact" else "standard")
            scene["frames"] = expand_scene_frames(scene, density=eff_density)
            scene["pacing"] = "manual"
    return deck

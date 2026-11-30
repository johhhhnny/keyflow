"""Top-level storyboard validation: deck, story model, canvas scenes and frames."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from keyflow.schema.models import ValidationResult, resolve_scene_layout
from keyflow.schema.references import (
    _as_float,
    _check_allowed_keys,
    _check_evidence_refs,
    _validate_palette,
    _validate_style_config,
)
from keyflow.schema.canvas import _validate_canvas_scene
from keyflow.themes import THEMES, is_valid_hex_color, load_theme_file


def validate_deck(raw: dict[str, Any]) -> ValidationResult:
    """Validate structural integrity, references, and visual density rules."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(raw, dict):
        return ValidationResult(valid=False, errors=["Top-level JSON must be an object."])

    _check_allowed_keys(raw, "deck", "deck", errors)

    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("Missing or invalid top-level 'title'.")

    theme = raw.get("theme", "slate_dark")
    if not isinstance(theme, str):
        errors.append(f"Unknown theme '{theme}'. Valid options: {', '.join(sorted(THEMES))} (or .json file path).")
    elif theme not in THEMES:
        if theme.lower().endswith(".json") or Path(theme).exists():
            try:
                load_theme_file(theme)
            except Exception as exc:
                errors.append(f"Invalid theme file '{theme}': {exc}")
        else:
            errors.append(f"Unknown theme '{theme}'. Valid options: {', '.join(sorted(THEMES))} (or .json file path).")

    if raw.get("palette") is not None:
        _validate_palette(raw["palette"], "deck.palette", errors)
    if raw.get("style_config") is not None:
        _validate_style_config(raw["style_config"], "deck.style_config", errors)

    if raw.get("slide_size") is not None:
        ss = raw["slide_size"]
        if not isinstance(ss, dict):
            errors.append("'slide_size' must be an object.")
        else:
            _check_allowed_keys(ss, "slide_size", "slide_size", errors)
            for dim in ("width", "height"):
                if dim in ss and _as_float(ss[dim]) is None:
                    errors.append(f"slide_size.{dim} must be numeric.")

    claim_ids: set[str] = set()
    valid_claim_types = {"thesis", "fact", "relation", "inference", "counter_evidence", "conclusion", "example"}
    valid_confidence = {"high", "medium", "low"}
    if raw.get("story_model") is not None:
        sm = raw["story_model"]
        if not isinstance(sm, dict):
            errors.append("'story_model' must be an object.")
        else:
            _check_allowed_keys(sm, "story_model", "story_model", errors)
            if sm.get("core_question") is not None and not isinstance(sm.get("core_question"), str):
                errors.append("story_model.core_question must be a string.")
            claims = sm.get("claims")
            if not isinstance(claims, list) or not claims:
                errors.append("story_model.claims must be a non-empty list.")
            else:
                for cl_idx, cl in enumerate(claims):
                    if not isinstance(cl, dict):
                        errors.append(f"story_model.claims[{cl_idx}]: must be an object.")
                        continue
                    _check_allowed_keys(cl, "story_claim", f"story_model.claims[{cl_idx}]", errors)
                    cid = cl.get("id")
                    if not isinstance(cid, str) or not cid:
                        errors.append(f"story_model.claims[{cl_idx}]: missing 'id'.")
                    elif cid in claim_ids:
                        errors.append(f"story_model: duplicate claim id '{cid}'.")
                    else:
                        claim_ids.add(cid)
                    ctype = cl.get("type")
                    if not isinstance(ctype, str) or ctype not in valid_claim_types:
                        errors.append(f"story_model.claims['{cid}']: invalid type '{ctype}'.")
                    ctext = cl.get("claim")
                    if not isinstance(ctext, str) or not ctext.strip():
                        errors.append(f"story_model.claims['{cid}']: missing 'claim'.")
                    conf = cl.get("confidence")
                    if conf is not None and (not isinstance(conf, str) or conf not in valid_confidence):
                        errors.append(f"story_model.claims['{cid}']: invalid confidence '{conf}'.")

    raw_scenes = raw.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        errors.append("'scenes' must be a non-empty list.")
        return ValidationResult(valid=False, errors=errors, warnings=warnings)

    valid_pacing = {"auto", "compact", "manual"}
    scene_ids: set[str] = set()

    for s_idx, s in enumerate(raw_scenes):
        prefix = f"scenes[{s_idx}]"
        if not isinstance(s, dict):
            errors.append(f"{prefix}: scene entry must be an object.")
            continue
        _check_allowed_keys(s, "scene", prefix, errors)
        _check_evidence_refs(s, claim_ids, prefix, errors)

        sid = s.get("id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"{prefix}: missing or invalid 'id'.")
        elif sid in scene_ids:
            errors.append(f"{prefix}: duplicate scene id '{sid}'.")
        else:
            scene_ids.add(sid)

        stitle = s.get("title")
        if not isinstance(stitle, str) or not stitle:
            errors.append(f"{prefix}: missing or invalid 'title'.")

        try:
            layout = resolve_scene_layout(s)
        except ValueError:
            layout = None
            errors.append(
                f"{prefix}: preset layouts were removed; author this scene as a freeform canvas."
            )
        if s.get("palette") is not None:
            _validate_palette(s["palette"], f"{prefix}.palette", errors)
        if s.get("style_config") is not None:
            _validate_style_config(s["style_config"], f"{prefix}.style_config", errors)

        if s.get("show_title") is not None and not isinstance(s["show_title"], bool):
            errors.append(f"{prefix}.show_title: must be a boolean.")

        has_frames = "frames" in s and s["frames"] is not None
        pacing = s.get("pacing", "manual" if has_frames else "auto")
        if not isinstance(pacing, str) or pacing not in valid_pacing:
            errors.append(f"{prefix}: invalid pacing '{pacing}'.")

        object_ids: set[str] = set()
        canvas_object_map: dict[str, dict[str, Any]] = {}
        if layout == "canvas":
            object_ids, canvas_object_map = _validate_canvas_scene(
                s,
                prefix=prefix,
                claim_ids=claim_ids,
                errors=errors,
                warnings=warnings,
            )

        frames = s.get("frames")
        if frames is None:
            if pacing == "manual":
                errors.append(f"{prefix}: pacing='manual' requires a non-empty 'frames' list.")
            continue

        if not isinstance(frames, list) or not frames:
            errors.append(f"{prefix}: 'frames' must be a non-empty list when provided.")
            continue

        grouped_members: dict[str, set[str]] = {}
        for obj in s.get("objects") or []:
            if isinstance(obj, dict) and isinstance(obj.get("parent"), str):
                pid = obj["parent"]
                grouped_members.setdefault(pid, {pid}).add(str(obj.get("id")))

        for f_idx, f in enumerate(frames):
            if not isinstance(f, dict):
                errors.append(f"{prefix}.frames[{f_idx}]: frame entry must be an object.")
                continue
            _check_allowed_keys(f, "frame", f"{prefix}.frames[{f_idx}]", errors)
            grouping = f.get("grouping", "auto")
            if not isinstance(grouping, str) or grouping not in ("auto", "grouped", "split"):
                errors.append(
                    f"{prefix}.frames[{f_idx}].grouping: invalid value {grouping!r} "
                    "(expected 'auto', 'grouped' or 'split')."
                )
            if grouping in ("grouped", "split") and not grouped_members:
                warnings.append(
                    f"{prefix}.frames[{f_idx}].grouping: no object in this scene declares 'parent', "
                    f"so grouping='{grouping}' has no effect."
                )
            if f.get("grouping") == "grouped":
                visible_now = {str(x) for x in (f.get("visible_objects") or [])}
                for pid, members in grouped_members.items():
                    if members & visible_now and not members <= visible_now:
                        missing = ", ".join(sorted(members - visible_now))
                        errors.append(
                            f"{prefix}.frames[{f_idx}]: grouping='grouped' needs the whole cluster of "
                            f"'{pid}' on this frame; missing: {missing}. Use grouping='split' to keep "
                            "them as separate objects here."
                        )

            for list_field, valid_pool in (
                ("visible_objects", object_ids),
                ("focus_objects", object_ids),
            ):
                field_val = f.get(list_field)
                if field_val is not None:
                    if not isinstance(field_val, list):
                        errors.append(f"{prefix}.frames[{f_idx}]: '{list_field}' must be a list.")
                    else:
                        for item_id in field_val:
                            if not isinstance(item_id, str) or item_id not in valid_pool:
                                errors.append(f"{prefix}.frames[{f_idx}]: unknown {list_field} id '{item_id}'.")

            obj_states = f.get("object_states")
            if obj_states is not None:
                if not isinstance(obj_states, dict):
                    errors.append(f"{prefix}.frames[{f_idx}]: 'object_states' must be an object.")
                else:
                    for oid, st_val in obj_states.items():
                        if oid not in object_ids:
                            errors.append(f"{prefix}.frames[{f_idx}].object_states: unknown object '{oid}'.")
                        elif not isinstance(st_val, dict):
                            errors.append(f"{prefix}.frames[{f_idx}].object_states['{oid}']: must be an object.")
                        else:
                            _check_allowed_keys(st_val, "object_state", f"{prefix}.frames[{f_idx}].object_states['{oid}']", errors)
                            for count_key in ("series_count", "category_count", "row_count", "col_count"):
                                if count_key in st_val:
                                    cval = st_val[count_key]
                                    if isinstance(cval, bool) or not isinstance(cval, int) or cval < 1:
                                        errors.append(
                                            f"{prefix}.frames[{f_idx}].object_states['{oid}'].{count_key}: must be an integer >= 1."
                                        )

            if not f.get("notes"):
                warnings.append(
                    f"{prefix}.frames[{f_idx}]: empty 'notes'; put article explanations in presenter notes to keep the slide minimal."
                )

    return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings)

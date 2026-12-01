"""Picking a subset of slides from a paced deck.

Sampling happens on *frames*, not scenes: pacing expands one scene into several
progressive states, so "review page 5" means the fifth compiled slide, not the
fifth scene. The chosen frames are spliced back into their scenes, which keeps
every picked slide in exactly the state it has in the full deck.
"""

from __future__ import annotations

from typing import Any


def parse_slide_list(text: str) -> list[int]:
    """Parse ``"2,5,9"`` into ``[2, 5, 9]``; raise on anything that is not a number."""
    wanted: list[int] = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if not part.lstrip("+").isdigit():
            raise ValueError(f"'{part}' is not a slide number.")
        wanted.append(int(part))
    return wanted


def flatten_slides(materialized: dict[str, Any]) -> list[tuple[int, int | None]]:
    """Every compiled slide as ``(scene_index, frame_index)``; no frames means one slide."""
    flat: list[tuple[int, int | None]] = []
    for index, scene in enumerate(materialized.get("scenes") or []):
        frames = scene.get("frames") or []
        if frames:
            flat.extend((index, frame) for frame in range(len(frames)))
        else:
            flat.append((index, None))
    return flat


def keep_slides(materialized: dict[str, Any], chosen: list[tuple[int, int | None]]) -> dict[str, Any]:
    """Rebuild the deck so it contains exactly the chosen slides, in deck order."""
    by_scene: dict[int, list[int]] = {}
    for scene_index, frame_index in chosen:
        by_scene.setdefault(scene_index, [])
        if frame_index is not None:
            by_scene[scene_index].append(frame_index)

    scenes = []
    for scene_index in sorted(by_scene):
        scene = materialized["scenes"][scene_index]
        frames = scene.get("frames") or []
        if frames:
            scene = {**scene, "frames": [frames[i] for i in by_scene[scene_index]]}
        scenes.append(scene)
    return {**materialized, "scenes": scenes}


def select_slides(
    materialized: dict[str, Any],
    *,
    count: int | None = None,
    slides: str | list[int] | None = None,
) -> tuple[dict[str, Any], list[int], int]:
    """Return ``(deck_with_only_those_slides, chosen_numbers, total_slides)``.

    ``slides`` wins over ``count``. Out-of-range numbers raise ``ValueError`` with
    the real slide count, so a typo fails loudly instead of producing a deck with
    holes.
    """
    flat = flatten_slides(materialized)
    total = len(flat)

    if slides:
        wanted = parse_slide_list(slides) if isinstance(slides, str) else [int(n) for n in slides]
        if not wanted:
            raise ValueError("Provide at least one slide number.")
        bad = [str(n) for n in wanted if n < 1 or n > total]
        if bad:
            raise ValueError(f"Slide {', '.join(bad)} out of range; this deck has {total} slides.")
        chosen_numbers = sorted(set(wanted))
    else:
        budget = max(1, int(count if count is not None else 3))
        chosen_numbers = list(range(1, min(budget, total) + 1))

    chosen = [flat[n - 1] for n in chosen_numbers]
    return keep_slides(materialized, chosen), chosen_numbers, total

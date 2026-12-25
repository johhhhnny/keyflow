"""Magic Move frame expansion (mode A: grouped reveal).

.keyx 1.0 carries no transitions or builds, so animation is expressed
spatially: one slide becomes a sequence of frame slides and the user adds
Keynote's Magic Move transition, which interpolates matched objects across
frames. Verified behaviour this module relies on (2026-12-25):

- position / size / Geometry.angle / opacity interpolate smoothly;
- frames sharing one path definition (BezierPath.space) scale corner
  radii proportionally instead of snapping;
- objects present-but-invisible in the earlier frame tween in, which
  looks better than relying on the unmatched-object fade alone.

The first top-level unit (background / first group) stays constant;
each later frame reveals one more unit. Not-yet-revealed units are
present in every frame in a hidden state: opacity 0, plus a 24pt
downward offset for the ``rise`` style. Objects without an opacity
field (native tables/charts) hide below the slide instead and slide
in as a whole group -- no data tweening.
"""

from __future__ import annotations

import copy
from typing import Any

RISE_OFFSET = 24.0
_OBJECT_KINDS = (
    "shape",
    "textbox",
    "image",
    "table",
    "chart",
    "group",
    "connectionLine",
    "movie",
    "audio",
)


def _inner(obj: Any) -> Any | None:
    """The concrete canvas object inside a SlideObject (chart unions unwrapped)."""
    co = obj.object
    for kind in _OBJECT_KINDS:
        inner = getattr(co, kind, None)
        if inner is None:
            continue
        if kind == "chart":
            # Chart is a tagged union; geometry/identifier live on the case.
            for case in vars(inner).values():
                if case is not None and hasattr(case, "geometry"):
                    return case
            return inner
        return inner
    return None


def _hide(obj: Any, style: str, slide_height: float) -> None:
    inner = _inner(obj)
    if inner is None:
        return
    geo = getattr(inner, "geometry", None)
    if hasattr(inner, "opacity"):
        inner.opacity = 0.0
        if style == "rise" and geo is not None:
            geo.position.y = round(geo.position.y + RISE_OFFSET, 2)
    elif geo is not None:
        # No opacity to tween (native table/chart): park below the slide
        # so Magic Move slides the whole group in.
        geo.position.y = round(geo.position.y + slide_height + RISE_OFFSET, 2)


def _reveal_steps(unit_count: int, max_frames: int) -> list[int]:
    """Cumulative revealed-unit counts per frame, merging steps over the cap.

    Frame 0 shows unit 0 only; the last frame shows every unit. When the
    natural frame count exceeds ``max_frames``, adjacent reveal steps are
    merged so several units appear together.
    """
    if unit_count <= 1:
        return [unit_count]
    frames = min(unit_count, max(1, max_frames))
    if frames == 1:
        return [unit_count]
    # Reveal units 1..unit_count-1 across frames-1 steps, as evenly as possible.
    steps = [1]
    reveal = unit_count - 1
    slots = frames - 1
    done = 0
    for i in range(slots):
        take = reveal // slots + (1 if i < reveal % slots else 0)
        done += take
        steps.append(1 + done)
    return steps


def expand_frames(
    contents: list[Any],
    units: list[tuple[int, int]],
    *,
    style: str = "rise",
    max_frames: int = 12,
    slide_height: float = 720.0,
) -> tuple[list[list[Any]], bool]:
    """Expand one page's objects into Magic Move frame object lists.

    ``units`` are (start, end) index ranges into ``contents``, one per
    top-level SVG element/group, in document order. Returns
    (frames, merged) where ``merged`` says steps were combined to fit
    ``max_frames``. Every frame holds deep copies, so the shared path
    definition + space, angle and opacity tween across frames; object
    identifiers get a per-frame suffix to stay document-unique.
    """
    units = [(s, e) for s, e in units if e > s]
    if len(units) <= 1:
        return [contents], False
    steps = _reveal_steps(len(units), max_frames)
    merged = len(steps) < len(units)
    unit_of = [0] * len(contents)
    for ui, (s, e) in enumerate(units):
        for i in range(s, e):
            unit_of[i] = ui
    frames: list[list[Any]] = []
    for fi, revealed in enumerate(steps):
        frame: list[Any] = []
        for i, obj in enumerate(contents):
            clone = copy.deepcopy(obj)
            inner = _inner(clone)
            if inner is not None and getattr(inner, "identifier", None):
                inner.identifier = f"{inner.identifier}-f{fi}"
            if unit_of[i] >= revealed:
                _hide(clone, style, slide_height)
            frame.append(clone)
        frames.append(frame)
    return frames, merged

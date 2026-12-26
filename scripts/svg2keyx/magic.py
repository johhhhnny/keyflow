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

Reveal planning borrows ppt-master's animation conventions (independent
implementation): structural/chrome units (full-bleed background,
``data-pptx-layer`` / ``data-pptx-role`` markers, chrome id tokens such
as header/footer/logo) stay constant from the first frame instead of
wasting reveal steps; entrance style follows id semantics in ``auto``
mode; and a project-root ``animations.json`` sidecar, when present,
overrides order / static / same-beat grouping per group id.

Not-yet-revealed units are present in every frame in a hidden state:
opacity 0, plus a 24pt downward offset for the ``rise`` style. Objects
without an opacity field (native tables/charts) hide below the slide
instead and slide in as a whole group -- no data tweening.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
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

# Id tokens that mark page chrome (never a reveal step). Borrowed
# vocabulary from ppt-master's chrome heuristic.
_CHROME_TOKENS = {
    "bg", "background", "header", "footer", "decor", "decoration",
    "decorations", "chrome", "nav", "watermark", "logo", "pagenumber",
    "pagenum", "slidenumber", "slidenum", "rule",
}
# Id tokens whose entrance stays restrained (fade, no travel) in auto mode.
_FADE_TOKENS = {
    "title", "cover", "takeaway", "quote", "chart", "table", "timeline",
}
_RISE_TOKENS = {"card", "step", "pillar", "item"}
_TOKEN_SPLIT = re.compile(r"[^a-z0-9]+")


def _tokens(unit_id: str | None) -> set[str]:
    if not unit_id:
        return set()
    return {t for t in _TOKEN_SPLIT.split(unit_id.lower()) if t}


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


# ---------------------------------------------------------------- sidecar

def load_sidecar(project_root: str | Path) -> tuple[dict[str, Any] | None, str | None]:
    """Read <project>/animations.json (ppt-master sidecar).

    Returns (data, error). Missing file is (None, None); a malformed
    file is (None, message) so the caller can report without crashing.
    """
    path = Path(project_root) / "animations.json"
    if not path.is_file():
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"animations.json 解析失败，已忽略：{exc}"
    if not isinstance(data, dict) or not isinstance(data.get("slides", {}), dict):
        return None, "animations.json 结构不符合预期（缺 slides 对象），已忽略"
    return data, None


def _sidecar_groups(sidecar: dict[str, Any] | None, stem: str) -> dict[str, dict[str, Any]]:
    """Normalise one slide's group rows: legacy object or effects[] form.

    Only the entrance row matters for reveal planning: the first
    ``entrance_*`` row, else the first row. ``effect: none`` marks the
    group static.
    """
    if not sidecar:
        return {}
    slide = (sidecar.get("slides") or {}).get(stem)
    if not isinstance(slide, dict):
        return {}
    groups = slide.get("groups")
    if not isinstance(groups, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for gid, spec in groups.items():
        if not isinstance(spec, dict) or not spec:
            continue
        rows = spec.get("effects")
        if isinstance(rows, list) and rows:
            row = next(
                (r for r in rows if isinstance(r, dict)
                 and str(r.get("effect", "")).startswith("entrance")),
                rows[0] if isinstance(rows[0], dict) else None,
            )
            if row is None:
                continue
            out[gid] = dict(row)
        elif "effect" in spec or "order" in spec or "trigger" in spec:
            out[gid] = {k: spec[k] for k in ("effect", "order", "trigger", "delay")
                        if k in spec}
    return out


# ---------------------------------------------------------------- planning

def _static_reason(meta: dict[str, Any], page_w: float, page_h: float) -> str | None:
    if meta.get("layer"):
        return "data-pptx-layer"
    if meta.get("role") or meta.get("placeholder"):
        return "data-pptx-role"
    bounds = meta.get("bounds")
    if bounds and page_w > 0 and page_h > 0:
        x, y, w, h = bounds
        if w >= 0.95 * page_w and h >= 0.95 * page_h and x <= 0.03 * page_w and y <= 0.03 * page_h:
            return "full-bleed"
    if _tokens(meta.get("id")) & _CHROME_TOKENS:
        return "chrome-id"
    return None


def _auto_style(meta: dict[str, Any]) -> str:
    toks = _tokens(meta.get("id"))
    if toks & _RISE_TOKENS:
        return "rise"
    # fade tokens and unknown semantics: restrained fade, no travel.
    # (A complex diagram floating up 24pt rarely matches its intent;
    # the sidecar can still override per group.)
    return "fade"


def _sidecar_style(effect: str | None) -> str | None:
    if not effect:
        return None
    e = effect.lower()
    if any(k in e for k in ("fade", "dissolve", "wipe", "zoom", "appear")):
        return "fade"
    if any(k in e for k in ("fly", "rise", "float", "ascend")):
        return "rise"
    return None


def plan_units(
    metas: list[dict[str, Any]],
    *,
    page_w: float,
    page_h: float,
    style: str = "auto",
    sidecar: dict[str, Any] | None = None,
    stem: str = "",
) -> dict[str, Any]:
    """Plan one page's reveal: static units, ordered steps, per-unit info.

    ``metas`` describe top-level units in document order (id/tag/layer/
    role/placeholder/bounds). Returns {"steps": [[unit indices], ...],
    "units": [info...], "sidecar": bool}. Frame 0 shows the static
    units (plus the first step when nothing is static, so the page
    never opens blank); each later frame adds one step.
    """
    groups = _sidecar_groups(sidecar, stem)
    infos: list[dict[str, Any]] = []
    for i, meta in enumerate(metas):
        spec = groups.get(meta.get("id") or "")
        reason = _static_reason(meta, page_w, page_h)
        static = reason is not None
        if spec is not None:
            # Explicit sidecar rows override the chrome heuristics.
            if str(spec.get("effect", "")).lower() == "none":
                static, reason = True, "sidecar-none"
            elif spec.get("effect"):
                static, reason = False, None
        if style in ("fade", "rise"):
            unit_style = style
        else:
            unit_style = _sidecar_style(spec.get("effect") if spec else None) \
                or _auto_style(meta)
        infos.append({
            "index": i,
            "id": meta.get("id"),
            "static": static,
            "reason": reason,
            "style": None if static else unit_style,
            "order": spec.get("order") if spec else None,
            "trigger": spec.get("trigger") if spec else None,
            "delay": spec.get("delay") if spec else None,
            "sidecar": spec is not None,
        })

    reveal = [u for u in infos if not u["static"]]
    if groups:
        # ppt-master order rule: an unlisted group inherits the order of
        # the nearest listed group before it in document order (0 when
        # none precedes); ties keep document order.
        inherited = 0
        for u in infos:
            if u["order"] is not None:
                inherited = u["order"]
            elif not u["static"]:
                u["order"] = inherited
        reveal.sort(key=lambda u: (u["order"] or 0, u["delay"] or 0, u["index"]))

    steps: list[list[int]] = []
    prev: dict[str, Any] | None = None
    for u in reveal:
        same_beat = False
        if prev is not None and u["trigger"] == "with-previous":
            # Stagger is animation, not grouping: a with-previous unit
            # delayed past its predecessor gets its own frame so the
            # cascade survives as frame-by-frame reveals. Only a true
            # same-beat unit (equal delay, typically 0) shares a frame.
            same_beat = (u["delay"] or 0) == (prev["delay"] or 0)
        if same_beat and steps:
            steps[-1].append(u["index"])
        else:
            steps.append([u["index"]])
        prev = u
    return {"steps": steps, "units": infos, "sidecar": bool(groups)}


def _merge_steps(steps: list[list[int]], max_steps: int) -> tuple[list[list[int]], bool]:
    if len(steps) <= max_steps:
        return steps, False
    if max_steps <= 0:
        return [ [i for s in steps for i in s] ], True
    merged: list[list[int]] = []
    per, extra = divmod(len(steps), max_steps)
    pos = 0
    for k in range(max_steps):
        take = per + (1 if k < extra else 0)
        merged.append([i for s in steps[pos:pos + take] for i in s])
        pos += take
    return merged, True


def expand_frames(
    contents: list[Any],
    units: list[tuple[int, int]],
    *,
    style: str = "auto",
    max_frames: int = 12,
    slide_height: float = 720.0,
    plan: dict[str, Any] | None = None,
) -> tuple[list[list[Any]], bool]:
    """Expand one page's objects into Magic Move frame object lists.

    ``units`` are (start, end) index ranges into ``contents``, one per
    top-level SVG element/group, in document order. ``plan`` comes from
    :func:`plan_units`; without it, unit 0 stays constant and the rest
    reveal in order (legacy behaviour). Returns (frames, merged) where
    ``merged`` says steps were combined to fit ``max_frames``. Every
    frame holds deep copies, so the shared path definition + space,
    angle and opacity tween across frames; object identifiers get a
    per-frame suffix to stay document-unique.
    """
    units = [(s, e) for s, e in units if e > s]
    if len(units) <= 1:
        return [contents], False
    if plan is None:
        plan = {
            "steps": [[i] for i in range(1, len(units))],
            "units": [
                {"index": i, "static": i == 0,
                 "style": None if i == 0 else (style if style in ("fade", "rise") else "rise")}
                for i in range(len(units))
            ],
        }
    if max_frames <= 1:
        return [contents], bool(plan["steps"])
    steps = [list(s) for s in plan["steps"] if s]
    has_static = any(u["static"] for u in plan["units"])
    # Frame 0 is the static frame when anything is static; otherwise it
    # already carries the first reveal step.
    frame_budget = max(1, max_frames) - (1 if has_static else 0)
    steps, merged = _merge_steps(steps, max(1, frame_budget)) if steps else (steps, False)
    if not steps:
        return [contents], False
    unit_of = [0] * len(contents)
    for ui, (s, e) in enumerate(units):
        for i in range(s, e):
            unit_of[i] = ui
    styles = {u["index"]: (u.get("style") or "rise") for u in plan["units"]}
    # revealed_before[fi]: unit indices visible in frame fi.
    frame_steps: list[list[int]] = ([[]] + steps) if has_static else steps
    frames: list[list[Any]] = []
    visible: set[int] = {u["index"] for u in plan["units"] if u["static"]}
    for fi, step in enumerate(frame_steps):
        visible = visible | set(step)
        frame: list[Any] = []
        for i, obj in enumerate(contents):
            clone = copy.deepcopy(obj)
            inner = _inner(clone)
            if inner is not None and getattr(inner, "identifier", None):
                inner.identifier = f"{inner.identifier}-f{fi}"
            if unit_of[i] not in visible:
                _hide(clone, styles.get(unit_of[i], "rise"), slide_height)
            frame.append(clone)
        frames.append(frame)
    return frames, merged

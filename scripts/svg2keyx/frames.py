"""把「终帧」拆成一组渐进帧，供 Keynote 的神奇移动（Magic Move）逐级呈现。

为什么这么做
------------
`.keyx` **不表达转场和动画**：官方 242 个 schema 里没有 `transition` /
`animation`，`creator-studio-doc-format` 也没有对应字段。但神奇移动是**转场**，
它只关心「两张幻灯片之间有什么变化」。所以唯一能纯靠文件表达的「逐步展示」是：

    把一张终帧拆成 N 张「内容只增不减」的帧，帧间用神奇移动。

三条硬约束（实测，不是推测）
----------------------------
1. **转场要在 Keynote 里手动加一次**：选中这一组的第一张 → 右侧「动画效果」→
   神奇移动，整组一起应用（导航器里 `⌘A` 全选可一次应用到全部）。
2. **`identifier` 必须全文档唯一**，官方 validator 会拒绝重复。所以每帧都要重写
   identifier（`s02-o007@f03`）。这也意味着**不能**靠 identifier 让 Keynote 认出
   「两帧里是同一个对象」——配对只能交给它自己的启发式（类型 + 位置 + 内容）。
3. **`depth` 决定导航器缩进**：schema 原文 "A slide indented deeper than the one
   before it becomes its child"。第一帧 `depth=1`、后续 `depth=2`，整组折成一条。

第 2 条有个好消息：累积式拆帧时两帧的共有区域**像素完全相同**，即使 Keynote
完全不做配对、直接整页交叉溶解，共有部分的结果也是 `0.5·A + 0.5·A = A`，
不会闪。新对象淡入，观感就是干净的逐步展示。

两种模式
--------
- `cumulative`（默认）：第 k 帧只放前 k 步的对象。稳，不依赖配对。
- `fade`：所有帧都保留全部对象，未到步骤的对象 `opacity=0`。观感更平滑，但依赖
  Keynote 把两帧的对象认成同一个；`Group` 没有 `opacity` 字段，含 group 的页会
  自动退回 cumulative。
"""

from __future__ import annotations

import json
from typing import Any, Iterable

from creator_studio_doc_format.core import Slide, SlideObject

#: 画布尺寸未知时的兜底（ppt-master 固定 1280×720）
DEFAULT_W, DEFAULT_H = 1280.0, 720.0

#: 一页最多拆几帧（auto 模式用；计划模式不限制）
DEFAULT_MAX_STEPS = 4

_OBJ_KINDS = (
    "shape", "textbox", "image", "table", "chart", "group",
    "connectionLine", "movie", "audio",
)


# ---------------------------------------------------------------- 读对象
def _inner(obj: SlideObject) -> tuple[str, Any]:
    """返回 (kind, 具体模型)。`CanvasObject` 是 oneOf，只有一个字段有值。"""
    canvas = obj.object
    for kind in _OBJ_KINDS:
        model = getattr(canvas, kind, None)
        if model is not None:
            return kind, model
    return "unknown", None


def _unwrap(value: Any) -> Any:
    """`CharacterProperties` 的字段是 Override 包装（区分未设置 / null / 值）。"""
    if getattr(value, "is_value", False):
        return value._value
    return None


def object_id(obj: SlideObject) -> str | None:
    _, model = _inner(obj)
    return getattr(model, "identifier", None) if model is not None else None


def object_text(obj: SlideObject) -> str:
    """把对象里的文字拼成一串，给排顺序时判断语义用。"""
    _, model = _inner(obj)
    text = getattr(model, "text", None)
    if text is None:
        return ""
    if getattr(text, "string", None):
        return text.string
    parts: list[str] = []
    for para in getattr(text, "paragraphs", None) or []:
        for item in getattr(para, "contents", None) or []:
            run = getattr(item, "run", None)
            if run is not None and getattr(run, "string", None):
                parts.append(run.string)
    if not parts:
        for run in getattr(text, "text_runs", None) or []:
            if getattr(run, "string", None):
                parts.append(run.string)
    return "".join(parts)


def object_bbox(obj: SlideObject) -> dict[str, float] | None:
    _, model = _inner(obj)
    geom = getattr(model, "geometry", None)
    if geom is None or geom.position is None or geom.size is None:
        return None
    return {
        "x": round(geom.position.x, 1),
        "y": round(geom.position.y, 1),
        "w": round(geom.size.width, 1),
        "h": round(geom.size.height, 1),
    }


def object_font_sizes(obj: SlideObject) -> list[float]:
    """对象里出现的所有字号，用来判断层级（标题 / 正文 / 注释）。"""
    _, model = _inner(obj)
    text = getattr(model, "text", None)
    if text is None:
        return []
    sizes: list[float] = []
    for para in getattr(text, "paragraphs", None) or []:
        for item in getattr(para, "contents", None) or []:
            run = getattr(item, "run", None)
            style = getattr(run, "style", None) if run is not None else None
            if style is not None:
                size = _unwrap(getattr(style, "font_size", None))
                if isinstance(size, (int, float)):
                    sizes.append(float(size))
    for run in getattr(text, "text_runs", None) or []:
        style = getattr(run, "style", None)
        if style is not None:
            size = _unwrap(getattr(style, "font_size", None))
            if isinstance(size, (int, float)):
                sizes.append(float(size))
    return sizes


# ---------------------------------------------------------------- 结构导出
def slide_structure(slides: Iterable[Slide], *, max_text: int = 120) -> dict[str, Any]:
    """导出每页对象清单，供 agent 写拆帧计划（id / 类型 / 字号 / 位置 / 文字）。"""
    out: list[dict[str, Any]] = []
    for index, slide in enumerate(slides, 1):
        items = []
        for obj in slide.contents or []:
            kind, _ = _inner(obj)
            items.append({
                "id": object_id(obj),
                "kind": kind,
                "text": object_text(obj)[:max_text],
                "font_sizes": sorted({round(v, 1) for v in object_font_sizes(obj)}, reverse=True),
                "bbox": object_bbox(obj),
            })
        out.append({
            "index": index,
            "identifier": slide.identifier,
            "objects": items,
        })
    return {"slides": out}


# ---------------------------------------------------------------- 计划解析
def _id_pattern(ref: str) -> bool:
    return (len(ref) > 3 and ref[0] == "s" and ref[1:3].isdigit()
            and "-o" in ref)


def resolve_steps(
    slide_index: int,
    contents: list[SlideObject],
    plan: dict[str, Any],
) -> list[list[SlideObject]] | None:
    """把计划里的一页规则解析成 [[第1步的对象], [第2步的对象], ...]。

    `objects` 里每项可以是对象 id（`s02-o007`），也可以是文字片段（前缀 `~`，
    在对象文字里做子串匹配），方便按内容写计划而不用记 id。`"*"` 表示本页剩余全部。
    """
    rules = (plan.get("slides") or {}).get(str(slide_index))
    if not rules:
        return None
    raw_steps = rules.get("steps") or []
    if not raw_steps:
        return None

    by_id = {object_id(o): o for o in contents if object_id(o)}
    assigned: dict[str, int] = {}
    steps: list[list[SlideObject]] = []

    def lookup(ref: str) -> SlideObject | None:
        if ref in by_id:
            return by_id[ref]
        if ref.startswith("~"):
            needle = ref[1:].strip()
            for oid, obj in by_id.items():
                if oid not in assigned and needle and needle in object_text(obj):
                    return obj
        return None

    for step_no, step in enumerate(raw_steps, 1):
        bucket: list[SlideObject] = []
        for ref in step.get("objects") or []:
            if ref == "*":
                continue
            obj = lookup(ref)
            oid = object_id(obj) if obj is not None else None
            if obj is None or oid is None:
                continue
            bucket.append(obj)
            assigned[oid] = step_no
        steps.append(bucket)

    for step_no, step in enumerate(raw_steps, 1):
        if "*" in (step.get("objects") or []):
            for obj in contents:
                oid = object_id(obj)
                if oid and oid not in assigned:
                    steps[step_no - 1].append(obj)
                    assigned[oid] = step_no

    rest = [o for o in contents if object_id(o) not in assigned]
    if rest:
        if plan.get("default") == "first":
            steps[0].extend(rest)
        else:
            steps[-1].extend(rest)
    return [s for s in steps if s] or None


def auto_steps(
    contents: list[SlideObject],
    *,
    max_steps: int = DEFAULT_MAX_STEPS,
    width: float = DEFAULT_W,
    height: float = DEFAULT_H,
) -> list[list[SlideObject]]:
    """启发式顺序（没有计划时的兜底）。

    规则：满版背景永远第一步 → 按字号分层（大→小，同层按上→下、左→右）→
    层数超过 `max_steps` 就把「合并后对象最少」的相邻两层并起来，保住标题独立。
    """
    page_area = max(width * height, 1.0)

    def area(obj: SlideObject) -> float:
        box = object_bbox(obj) or {}
        return box.get("w", 0.0) * box.get("h", 0.0)

    def size(obj: SlideObject) -> float:
        sizes = object_font_sizes(obj)
        return max(sizes) if sizes else 0.0

    background = [o for o in contents if area(o) >= 0.5 * page_area]
    rest = [o for o in contents if o not in background]

    def key(obj: SlideObject) -> tuple[float, float, float]:
        box = object_bbox(obj) or {"x": 0.0, "y": 0.0}
        return (-round(size(obj)), round(box.get("y", 0.0)), round(box.get("x", 0.0)))

    tiers: list[list[SlideObject]] = []
    current: int | None = None
    for obj in sorted(rest, key=key):
        tier = round(size(obj))
        if current is None or tier != current:
            tiers.append([])
            current = tier
        tiers[-1].append(obj)

    limit = max(int(max_steps), 1)
    while len(tiers) > limit:
        best_index, best_cost = 0, None
        for i in range(len(tiers) - 1):
            cost = len(tiers[i]) + len(tiers[i + 1])
            if best_cost is None or cost < best_cost:
                best_index, best_cost = i, cost
        tiers[best_index:best_index + 2] = [tiers[best_index] + tiers[best_index + 1]]

    return ([background] if background else []) + tiers


# ---------------------------------------------------------------- 拆帧
def _set_opacity(obj: SlideObject, value: float) -> bool:
    kind, model = _inner(obj)
    if model is None or kind == "group":
        return False
    if hasattr(model, "opacity"):
        model.opacity = value
        return True
    return False


def _reidentify(slide: Slide, suffix: str) -> None:
    """identifier 必须全文档唯一，每帧重写一遍。"""
    for obj in slide.contents or []:
        _, model = _inner(obj)
        if model is None:
            continue
        base = getattr(model, "identifier", None)
        if not base or "@" in base:
            continue
        model.identifier = f"{base}@{suffix}"


def _has_group(contents: list[SlideObject]) -> bool:
    return any(_inner(o)[0] == "group" for o in contents)


def split_slide(
    slide: Slide,
    slide_index: int,
    steps: list[list[SlideObject]],
    *,
    mode: str = "cumulative",
) -> list[Slide]:
    """把一页按 steps 拆成一组帧。最后一帧 == 原页。"""
    if len(steps) <= 1:
        return [slide]

    effective = "cumulative" if (mode == "fade" and _has_group(slide.contents or [])) else mode
    frames: list[Slide] = []
    base_id = slide.identifier or f"slide-{slide_index}"

    for k in range(1, len(steps) + 1):
        frame = slide.model_copy(deep=True)
        frame.identifier = f"{base_id}-f{k:02d}"
        # 第一帧 depth=1、其余 depth=2：导航器里整组折成一条
        frame.depth = 1 if k == 1 else 2
        # 演讲者备注只留在第一帧（进入这一组时就能看到）
        if k > 1:
            frame.note = None

        shown = {object_id(o) for step in steps[:k] for o in step}
        if effective == "fade":
            for obj in frame.contents or []:
                _set_opacity(obj, 1.0 if object_id(obj) in shown else 0.0)
        else:
            frame.contents = [o for o in (frame.contents or []) if object_id(o) in shown]
        _reidentify(frame, f"f{k:02d}")
        frames.append(frame)
    return frames


def split_for_magic_move(
    slides: list[Slide],
    *,
    plan: dict[str, Any] | None = None,
    auto: bool = False,
    mode: str = "cumulative",
    max_steps: int = DEFAULT_MAX_STEPS,
    width: float = DEFAULT_W,
    height: float = DEFAULT_H,
) -> tuple[list[Slide], list[dict[str, Any]]]:
    """整套文稿拆帧。返回 (新 slides, 每页报告)。

    没有计划也没有 `auto` 时原样返回，方便在 CLI 里无条件调用。
    """
    if not plan and not auto:
        return slides, []

    out: list[Slide] = []
    report: list[dict[str, Any]] = []

    for index, slide in enumerate(slides, 1):
        contents = list(slide.contents or [])
        steps = None
        if plan:
            steps = resolve_steps(index, contents, plan)
        if steps is None and auto:
            steps = auto_steps(contents, max_steps=max_steps, width=width, height=height)

        if not steps or len(steps) <= 1:
            out.append(slide)
            continue

        frames = split_slide(slide, index, steps, mode=mode)
        out.extend(frames)
        report.append({
            "slide": index,
            "frames": len(frames),
            "mode": "cumulative" if (mode == "fade" and _has_group(contents)) else mode,
            "steps": [len(s) for s in steps],
        })

    return out, report


def load_plan(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        plan = json.load(handle)
    if not isinstance(plan, dict) or "slides" not in plan:
        raise ValueError("拆帧计划必须是 {'slides': {'<页号>': {'steps': [...]}}} 结构")
    return plan

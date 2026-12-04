"""Tests for 神奇移动拆帧 (scripts/svg2keyx/frames.py)."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from svg2keyx import ConvertContext, convert_deck, convert_page  # noqa: E402
from svg2keyx.frames import (  # noqa: E402
    auto_steps,
    object_id,
    resolve_steps,
    slide_structure,
    split_for_magic_move,
    split_slide,
)


def _page(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">'
        + body
        + "</svg>",
        encoding="utf-8",
    )
    return path


_THREE_BLOCKS = """
  <rect id="bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#0B1220"/>
  <text x="80" y="120" font-size="48" fill="#FFFFFF">标题</text>
  <text x="80" y="300" font-size="20" fill="#CCCCCC">第一条</text>
  <text x="80" y="360" font-size="20" fill="#CCCCCC">第二条</text>
"""


def _slides(tmp_path: Path, body: str = _THREE_BLOCKS):
    svg = _page(tmp_path, "01_a.svg", body)
    ctx = ConvertContext()
    _, _, contents, bg = convert_page(ctx, svg, 1)
    from creator_studio_doc_format.core import Slide, SlideBackground

    return [
        Slide(
            identifier="slide-1",
            contents=contents,
            background=SlideBackground(standard=bg) if bg else None,
        )
    ]


def _ids(slide) -> list[str]:
    return [object_id(o) for o in slide.contents or []]


def test_auto_steps_groups_by_font_size(tmp_path: Path):
    # 满版背景已合成为 Slide.background，不在 contents 里；剩下的按字号分层
    slides = _slides(tmp_path)
    steps = auto_steps(slides[0].contents, max_steps=3)
    assert [len(s) for s in steps] == [1, 2]      # 48pt 标题 / 20pt 正文两条
    assert object_id(steps[0][0]) == _ids(slides[0])[0]


def test_cumulative_split_is_progressive_and_last_frame_is_source(tmp_path: Path):
    slides = _slides(tmp_path)
    source_ids = _ids(slides[0])
    assert len(source_ids) == 3

    plan = {"slides": {"1": {"steps": [
        {"objects": [source_ids[0]]},
        {"objects": [source_ids[1]]},
        {"objects": [source_ids[2]]},
    ]}}}
    frames, report = split_for_magic_move(slides, plan=plan)

    assert len(frames) == 3
    assert report == [{"slide": 1, "frames": 3, "mode": "cumulative", "steps": [1, 1, 1]}]
    assert [len(f.contents) for f in frames] == [1, 2, 3]

    # 最后一帧必须和原页逐对象一致（顺序也一致）
    assert [_ids(frames[-1])[i].split("@")[0] for i in range(3)] == source_ids

    # 导航器缩进：第一帧 depth=1，其余 depth=2
    assert [f.depth for f in frames] == [1, 2, 2]

    # identifier 全文档唯一
    all_ids = [object_id(o) for f in frames for o in f.contents or []]
    assert len(all_ids) == len(set(all_ids))
    assert frames[0].identifier == "slide-1-f01"


def test_plan_accepts_text_substring_star_and_default(tmp_path: Path):
    slides = _slides(tmp_path)
    contents = slides[0].contents
    # ~第一条 用文字匹配；* 收剩余；没提到的按 default 归位
    steps = resolve_steps(1, contents, {"slides": {"1": {"steps": [
        {"objects": ["~标题"]},
        {"objects": ["~第一条", "*"]},
    ]}}})
    assert steps is not None
    assert [len(s) for s in steps] == [1, 2]
    assert "标题" in __import__("svg2keyx.frames", fromlist=["object_text"]).object_text(steps[0][0])

    steps_first = resolve_steps(1, contents, {
        "slides": {"1": {"steps": [{"objects": ["~标题"]}, {"objects": ["~第一条"]}]}},
        "default": "first",
    })
    assert [len(s) for s in steps_first] == [2, 1]


def test_unknown_refs_are_ignored_and_missing_plan_keeps_slide(tmp_path: Path):
    slides = _slides(tmp_path)
    steps = resolve_steps(1, slides[0].contents, {"slides": {"1": {"steps": [
        {"objects": ["s01-o999"]}, {"objects": ["*"]},
    ]}}})
    # 第一步全是无效引用 → 该步被丢掉，只剩一步 → 调用方视为不拆
    assert steps is not None and len(steps) == 1

    frames, report = split_for_magic_move(slides, plan={"slides": {}})
    assert len(frames) == 1 and report == []


def test_fade_mode_keeps_every_object_and_only_toggles_opacity(tmp_path: Path):
    slides = _slides(tmp_path)
    ids = _ids(slides[0])
    plan = {"slides": {"1": {"steps": [
        {"objects": [ids[0], ids[1]]},
        {"objects": [ids[2]]},
    ]}}}
    frames, report = split_for_magic_move(slides, plan=plan, mode="fade")

    assert report[0]["mode"] == "fade"
    # 每帧对象数都等于原页
    assert [len(f.contents) for f in frames] == [3, 3]

    def opacity(slide, target_id):
        for o in slide.contents or []:
            if object_id(o).split("@")[0] != target_id:
                continue
            for kind in ("shape", "textbox", "image"):
                model = getattr(o.object, kind, None)
                if model is not None:
                    return model.opacity
        raise AssertionError(target_id)

    assert opacity(frames[0], ids[2]) == 0.0
    assert opacity(frames[1], ids[2]) == 1.0


def test_group_pages_fall_back_to_cumulative(tmp_path: Path):
    """Group 没有 opacity 字段，fade 模式必须退回 cumulative。

    当前转换器把 `<g>` 展平成独立对象，所以这里直接构造一个带 Group 的页，
    测的是 frames.py 的兜底逻辑本身。
    """
    from creator_studio_doc_format.core import (
        CanvasObject, Geometry, Group, Position, Shape, Size, SlideObject,
    )

    slides = _slides(tmp_path)
    child = CanvasObject(shape=Shape(
        identifier="s01-o901",
        geometry=Geometry(position=Position(x=80, y=80), size=Size(width=200, height=100)),
    ))
    group = SlideObject(object=CanvasObject(group=Group(
        identifier="s01-o900",
        geometry=Geometry(position=Position(x=80, y=80), size=Size(width=200, height=100)),
        children=[child],
    )))
    slides[0].contents = list(slides[0].contents) + [group]
    ids = _ids(slides[0])
    plan = {"slides": {"1": {"steps": [
        {"objects": [ids[0]]}, {"objects": ["*"]},
    ]}}}
    frames, report = split_for_magic_move(slides, plan=plan, mode="fade")
    assert report[0]["mode"] == "cumulative"
    assert [len(f.contents) for f in frames] == [1, 4]


def test_slide_structure_dump_is_json_ready(tmp_path: Path):
    slides = _slides(tmp_path)
    dump = slide_structure(slides)
    json.dumps(dump)  # 必须可序列化
    entry = dump["slides"][0]
    assert entry["index"] == 1
    kinds = {o["kind"] for o in entry["objects"]}
    assert "textbox" in kinds
    assert entry["objects"][0]["font_sizes"] == [48.0]


def test_cli_magic_move_plan_end_to_end(tmp_path: Path):
    import subprocess

    svg = _page(tmp_path, "01_a.svg", _THREE_BLOCKS)
    out = tmp_path / "deck.keyx"
    struct = tmp_path / "structure.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(svg),
         "-o", str(out), "--dump-structure", str(struct)],
        capture_output=True, text=True, check=True,
    )
    assert "slides=1" in proc.stdout
    assert struct.is_file()

    ids = [o["id"] for o in json.loads(struct.read_text())["slides"][0]["objects"]]
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"slides": {"1": {"steps": [
        {"objects": [ids[0]]}, {"objects": [ids[1]]}, {"objects": ["*"]},
    ]}}}), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(svg),
         "-o", str(out), "--magic-move-plan", str(plan)],
        capture_output=True, text=True, check=True,
    )
    assert "slides=3" in proc.stdout

    main = json.loads(zipfile.ZipFile(out).read("main.json"))
    assert [len(s["contents"]) for s in main["slides"]] == [1, 2, 3]
    assert [s["depth"] for s in main["slides"]] == [1, 2, 2]

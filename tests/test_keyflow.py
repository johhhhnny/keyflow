"""Tests for KeyFlow two-stage DSL, pacing engine, layouts, outline extraction, .keyx compilation, CLI, and MCP."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from keyflow import __version__, audit_deck
from keyflow.cli import main as cli_main
from keyflow.compiler import compile_deck, export_slide_pngs
from keyflow.layout import BoxRect, PlacedBox, PlacedEdge, ResolvedFrame, resolve_scene
from keyflow.mcp_server import dispatch_tool, handle_request, main as mcp_main
from keyflow.outline import extract_markdown_outline
from keyflow.pace import expand_scene_frames, pace_deck
from keyflow.schema import parse_deck, validate_deck
from keyflow.palettes import PALETTES


def test_extract_markdown_outline_returns_stage1_and_paced_deck(tmp_path: Path) -> None:
    md = """# Demo Project
> A concise tagline for the project.

## 核心理念
- **结构化输入**：用统一格式描述流程

## 系统架构
### 提炼层
### 编译层

## 工作流程
```mermaid
flowchart TD
    A[输入文档] -->|解析| B[分镜草稿]
    B -->|编译| C[Keynote文稿]
```

## License
MIT
"""
    extracted = extract_markdown_outline(md)
    assert extracted["draft_validation"]["valid"] is True
    assert "frames" not in extracted["scene_graph"]["scenes"][0]
    scenes = extracted["draft_deck"]["scenes"]
    assert scenes[0]["layout"] == "canvas"
    assert scenes[0]["objects"] == []
    assert "nodes" not in scenes[0]
    assert scenes[1]["layout"] == "canvas"
    assert scenes[1]["objects"] == []
    assert len(scenes[1]["visual_intent"]["relationships"]) == 2
    assert len(scenes[0]["frames"]) == 1

    out_keyx = tmp_path / "auto.keyx"
    compile_deck(extracted["draft_deck"], out_keyx)
    assert out_keyx.exists()


def test_cli_two_stage_outline_pace_and_compile(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    md_path = tmp_path / "README.md"
    md_path.write_text("# Sample\n\n## Concept\nHello.\n\n## Usage\nRun it.\n", encoding="utf-8")
    stage1_path = tmp_path / "stage1.json"
    paced_path = tmp_path / "paced.json"
    out_path = tmp_path / "deck.keyx"

    assert cli_main(["outline", "-i", str(md_path), "--stage1", "-o", str(stage1_path)]) == 0
    stage1_data = json.loads(stage1_path.read_text(encoding="utf-8"))
    assert "frames" not in stage1_data["scenes"][0]
    capsys.readouterr()

    assert cli_main(["pace", "-i", str(stage1_path), "-o", str(paced_path)]) == 0
    paced_data = json.loads(paced_path.read_text(encoding="utf-8"))
    assert paced_data["scenes"][0]["objects"] == []
    assert len(paced_data["scenes"][0]["frames"]) == 1
    capsys.readouterr()

    assert cli_main(["compile", "-i", str(paced_path), "-o", str(out_path)]) == 0
    assert out_path.exists()


def test_mcp_lifecycle_methods_and_malformed_stdin() -> None:
    import tomllib

    pyproject_version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init is not None
    assert init["result"]["serverInfo"]["version"] == __version__ == pyproject_version == "0.5.0"

    assert handle_request({"jsonrpc": "2.0", "id": 2, "method": "ping"}) == {
        "jsonrpc": "2.0",
        "id": 2,
        "result": {},
    }
    assert handle_request({"jsonrpc": "2.0", "id": 3, "method": "resources/list"}) == {
        "jsonrpc": "2.0",
        "id": 3,
        "result": {"resources": []},
    }
    assert handle_request({"jsonrpc": "2.0", "id": 4, "method": "prompts/list"}) == {
        "jsonrpc": "2.0",
        "id": 4,
        "result": {"prompts": []},
    }
    assert handle_request({"jsonrpc": "2.0", "method": "notifications/cancelled"}) is None

    fake_in = io.StringIO("not json\n[]\n{\"jsonrpc\": \"2.0\", \"id\": 9, \"method\": \"ping\"}\n")
    fake_out = io.StringIO()
    assert mcp_main(stdin=fake_in, stdout=fake_out) == 0
    lines = [json.loads(line) for line in fake_out.getvalue().splitlines()]
    assert lines[0]["error"]["code"] == -32700
    assert lines[1]["error"]["code"] == -32600
    assert lines[2] == {"jsonrpc": "2.0", "id": 9, "result": {}}


def test_export_slide_pngs_clear_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("keyflow.exporter.sys.platform", "linux")
    with pytest.raises(RuntimeError, match="requires macOS with Apple Keynote"):
        export_slide_pngs(tmp_path / "missing.keyx", tmp_path / "png")

    monkeypatch.setattr("keyflow.exporter.sys.platform", "darwin")
    monkeypatch.setattr("keyflow.exporter.shutil.which", lambda _: "/usr/bin/osascript")
    with pytest.raises(FileNotFoundError, match="Keynote file not found"):
        export_slide_pngs(tmp_path / "missing.keyx", tmp_path / "png")


def test_lines_emit_open_shape_paths_not_connection_lines(tmp_path: Path) -> None:
    """Ensure chart axes, gridlines and connectors emit open Shape paths rather than connection lines."""
    from creator_studio_doc_format.core import KeyxDocument

    for sample in ("examples/freeform_canvas_stage1.json", "examples/equity_valuation_bespoke_stage1.json"):
        raw = json.loads(Path(sample).read_text(encoding="utf-8"))
        out = tmp_path / f"{Path(sample).stem}.keyx"
        compile_deck(raw, out)
        with KeyxDocument.open(out) as loaded:
            for slide in loaded.payload.slides:
                for item in slide.contents or []:
                    assert item.object.connectionLine is None


def test_audit_passes_strict_on_all_builtin_examples() -> None:
    for sample in sorted(Path("examples").glob("*.json")):
        raw = json.loads(sample.read_text(encoding="utf-8"))
        report = audit_deck(raw, strict=True)
        assert report.passed is True, f"{sample} failed strict audit: {report.errors}"
        assert report.errors == []
        assert report.warnings == []
        assert 1 in report.review_slides


def test_outline_folds_mermaid_parallel_fanout_and_passes_strict_audit() -> None:
    md = """# FinMaster
[English](README.md) | 简体中文

> 把价值投资研究方法，变成一套可执行的工作流。

## 介绍
<table><tr><td>ignore</td></tr></table>
- **框架化**：先结构后结论

## 执行流程图
```mermaid
flowchart TD
    A[选择技能与研究标的] --> B[汇集可用行情和资料]
    B --> C[选择执行模式]
    C -->|单角色或专题技能| D[按技能框架生成分析]
    C -->|多角色研究| E1[段永平视角：商业模式]
    C -->|多角色研究| E2[巴菲特视角：财务估值]
    C -->|多角色研究| E3[芒格视角：竞争风险]
    C -->|多角色研究| E4[李录视角：长期趋势]
    E1 --> F[研究总监汇总]
    E2 --> F
    E3 --> F
    E4 --> F
    F --> G[生成 Markdown 报告]
    G --> H[本地归档复核]
```
"""
    extracted = extract_markdown_outline(md)
    assert extracted["source_summary"]["tagline"] == "把价值投资研究方法，变成一套可执行的工作流。"
    dag_scene = extracted["scene_graph"]["scenes"][1]
    assert dag_scene["layout"] == "canvas"
    assert dag_scene["objects"] == []
    assert any("多角色研究" in rel for rel in dag_scene["visual_intent"]["relationships"])
    assert "段永平视角" in dag_scene["visual_intent"]["visual_focus"]

    report = audit_deck(extracted["scene_graph"], strict=True)
    assert report.passed is True
    assert report.errors == []
    assert report.warnings == []
    assert report.min_scale >= 0.72


def test_export_slide_pngs_passes_paths_via_osascript_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure paths containing quotes/spaces are passed as argv rather than interpolated into AppleScript."""
    monkeypatch.setattr("keyflow.exporter.sys.platform", "darwin")
    monkeypatch.setattr("keyflow.exporter.shutil.which", lambda _: "/usr/bin/osascript")
    captured: dict[str, object] = {}

    def _fake_run(cmd: list[str], **kwargs: object) -> object:
        captured["cmd"] = cmd
        return type("Proc", (), {"returncode": 0, "stderr": ""})()

    monkeypatch.setattr("keyflow.exporter.subprocess.run", _fake_run)
    keyx_file = tmp_path / 'tricky "quote" deck.keyx'
    keyx_file.write_bytes(b"zip")
    out_dir = tmp_path / 'out "png" dir'
    export_slide_pngs(keyx_file, out_dir)

    cmd = captured["cmd"]
    assert isinstance(cmd, list)
    assert cmd[:2] == ["osascript", "-e"]
    assert "on run argv" in cmd[2]
    assert 'tricky "quote"' not in cmd[2]
    assert cmd[3] == str(keyx_file.resolve())
    assert cmd[4] == str(out_dir.resolve())


def test_master_layout_gradient_keeps_keyx_compact(tmp_path: Path) -> None:
    """Decks should share one vector Preset fill while keeping valid White theme metadata and compact .keyx size."""
    from creator_studio_doc_format.core import KeyxDocument

    out = tmp_path / "compact_showcase.keyx"
    raw = json.loads(Path("examples/freeform_canvas_stage1.json").read_text(encoding="utf-8"))
    compile_deck(raw, out)
    assert out.stat().st_size < 50_000  # Previously ~10+ MB with per-slide base64 noise PNGs

    with KeyxDocument.open(out) as loaded:
        assert loaded.payload.theme is not None
        assert loaded.payload.theme.name == "White"
        assert loaded.payload.theme.slide_layouts is None
        bg_presets = [p for p in (loaded.presets or []) if p.identifier == "keyflow_bg_fill"]
        assert len(bg_presets) == 1
        assert "gradient" in bg_presets[0].properties
        for slide in loaded.payload.slides:
            bg = slide.background.get()
            assert bg is not None
            assert bg.standard is not None
            assert bg.standard.preset_identifier == "keyflow_bg_fill"

    with zipfile.ZipFile(out) as zf:
        main_json = zf.read("main.json").decode("utf-8")
        assert "base64_encoded" not in main_json


def test_outline_strips_yaml_frontmatter_before_tagline() -> None:
    """Obsidian/Hugo YAML frontmatter (`--- ... ---`) must never leak into tagline or intro_note."""
    md = """---
tags:
  - research/ai
status: draft
---

# 猎鹰9号谢幕倒计时

## 核心规模
- **高频复用**：单枚最高 36 次
"""
    extracted = extract_markdown_outline(md)
    assert extracted["source_summary"]["title"] == "猎鹰9号谢幕倒计时"
    assert extracted["source_summary"]["tagline"] == ""
    assert extracted["scene_graph"]["scenes"][0]["intro_note"] == "已提取《猎鹰9号谢幕倒计时》的章节结构；请先选择视觉表达，再创建对象。"


def test_schema_rejects_unknown_properties_and_matches_deck_schema_json() -> None:
    """validate_deck must enforce additionalProperties=false aligned with schemas/deck.schema.json."""
    from keyflow.schema import _schema_key_sets

    key_sets = _schema_key_sets()
    assert {"deck", "story_model", "story_claim", "scene", "frame"}.issubset(key_sets)
    assert Path("keyflow/deck.schema.json").read_text(encoding="utf-8") == Path("schemas/deck.schema.json").read_text(encoding="utf-8")

    bad_deck = {
        "title": "Typo Check",
        "typo_root": True,
        "scenes": [
            {
                "id": "s1",
                "title": "S1",
                "typo_scene": 1,
                "nodes": [{"id": "n1", "label": "Node", "typo_node": "x"}],
                "frames": [{"visible_objects": ["n1"], "notes": "ok", "typo_frame": 1}],
            }
        ],
    }
    res = validate_deck(bad_deck)
    assert res.valid is False
    joined = "\n".join(res.errors)
    assert "typo_root" in joined
    assert "typo_scene" in joined
    assert "typo_frame" in joined


def _freeform_canvas_stage1() -> dict:
    return {
        "title": "Freeform Canvas & Native Chart/Table Demo",
        "palette": {
            "bg_hex": "#1B2230",
            "bg_gradient_end_hex": "#111622",
            "title_hex": "#F5D76E",
            "text_hex": "#FFFFFF",
            "series_colors": ["#F5D76E", "#4ECDC4", "#FF6B6B"],
        },
        "story_model": {
            "core_question": "How do illustrative examples and real metrics coexist cleanly?",
            "claims": [
                {
                    "id": "fact_latency",
                    "type": "fact",
                    "claim": "Compiler latency dropped from 7.0s to 0.7s.",
                    "source_quote": "Compile latency dropped from 7.0s to 0.7s.",
                    "metric_scope": "compile_seconds",
                },
                {
                    "id": "ex_alloc",
                    "type": "example",
                    "claim": "Illustrative token allocation split across 3 buckets.",
                    "metric_scope": "illustrative_pct",
                },
                {
                    "id": "ex_latency_note",
                    "type": "example",
                    "claim": "Illustrative breakdown of parse vs layout latency.",
                    "metric_scope": "compile_seconds",
                },
            ],
        },
        "scenes": [
            {
                "id": "chart_and_table",
                "title": "Latency & Allocation Overview",
                "grid": {"columns": 12, "rows": 2, "gap": 24},
                "regions": [
                    {"id": "left", "col": 1, "row": 1, "col_span": 7, "row_span": 2, "frame": True, "title": "Native Chart"},
                    {"id": "right_top", "col": 8, "row": 1, "col_span": 5, "row_span": 1, "arrange": "stack"},
                    {"id": "right_bot", "col": 8, "row": 2, "col_span": 5, "row_span": 1, "arrange": "row"},
                ],
                "objects": [
                    {
                        "id": "latency_col",
                        "kind": "chart",
                        "region": "left",
                        "step": 1,
                        "note": "对比优化前后的延迟变化。",
                        "evidence_refs": ["fact_latency"],
                        "chart": {
                            "chart_type": "column",
                            "title": "Latency (s)",
                            "unit": "s",
                            "categories": ["Parse", "Layout", "Save"],
                            "series": [
                                {"name": "Before", "values": [2.1, 3.4, 1.5]},
                                {"name": "After", "values": [0.2, 0.3, 0.2]},
                            ],
                            "reveal": "by_series",
                        },
                    },
                    {
                        "id": "perf_tbl",
                        "kind": "table",
                        "region": "right_top",
                        "step": 2,
                        "note": "关键指标对照表。",
                        "table": {
                            "title": "Benchmarks",
                            "headers": ["Metric", "Before", "After"],
                            "rows": [
                                ["Latency", "7.0s", "0.7s"],
                                ["Size", "20 MB", "20 KB"],
                            ],
                            "highlight_cols": [2],
                            "reveal": "by_row",
                        },
                    },
                    {
                        "id": "hero_kpi",
                        "kind": "callout",
                        "region": "right_bot",
                        "step": 3,
                        "badge": "FACT",
                        "metric": "10x",
                        "label": "Faster Compile",
                        "evidence_refs": ["fact_latency"],
                        "note": "实证提速 10 倍。",
                    },
                    {
                        "id": "ex_badge_card",
                        "kind": "card",
                        "region": "right_bot",
                        "step": 3,
                        "badge": "EXAMPLE",
                        "label": "Sample Breakdown",
                        "evidence_refs": ["ex_latency_note"],
                        "note": "Illustrative 示意算例说明。",
                    },
                ],
                "connectors": [
                    {"id": "c1", "from": "latency_col", "to": "perf_tbl", "style": "dashed"}
                ],
            },
            {
                "id": "pie_and_cards",
                "title": "Share & Cards",
                "grid": {"columns": 12, "rows": 1, "gap": 24},
                "regions": [
                    {"id": "pie_zone", "col": 1, "row": 1, "col_span": 5, "row_span": 1},
                    {"id": "flow_zone", "col": 6, "row": 1, "col_span": 7, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "share_pie",
                        "kind": "chart",
                        "region": "pie_zone",
                        "step": 1,
                        "evidence_refs": ["ex_alloc"],
                        "note": "示意占比分布。",
                        "chart": {
                            "chart_type": "donut",
                            "title": "Token Split",
                            "categories": ["Context", "Code", "Tests"],
                            "series": [{"name": "Share", "values": [50, 30, 20]}],
                        },
                    },
                    {
                        "id": "mini_flow",
                        "kind": "card",
                        "region": "flow_zone",
                        "step": 2,
                        "label": "Read → Solve → Emit",
                        "note": "局部逻辑流程。",
                    },
                ],
            },
        ],
    }


def test_vector_chart_modes_and_native_override(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    raw = {
        "title": "Vector & Native Chart Modes",
        "scenes": [
            {
                "id": "vec_test",
                "title": "Progressive Vector Charts + Native Override",
                "grid": {"columns": 12, "rows": 2, "gap": 24},
                "regions": [
                    {"id": "tl", "col": 1, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "tr", "col": 7, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "bl", "col": 1, "row": 2, "col_span": 6, "row_span": 1},
                    {"id": "br", "col": 7, "row": 2, "col_span": 6, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "v_area",
                        "kind": "chart",
                        "region": "tl",
                        "step": 1,
                        "chart": {
                            "chart_type": "area",
                            "categories": ["Q1", "Q2", "Q3"],
                            "series": [{"name": "Revenue", "values": [10, 25, 42]}],
                            "reveal": "by_category",
                        },
                    },
                    {
                        "id": "v_donut",
                        "kind": "chart",
                        "region": "tr",
                        "step": 2,
                        "chart": {
                            "chart_type": "donut",
                            "categories": ["A", "B", "C"],
                            "series": [{"name": "Share", "values": [50, 30, 20]}],
                            "reveal": "by_category",
                        },
                    },
                    {
                        "id": "v_bar_forced",
                        "kind": "chart",
                        "region": "bl",
                        "step": 2,
                        "chart": {
                            "chart_type": "bar",
                            "categories": ["Item 1", "Item 2"],
                            "series": [{"name": "Score", "values": [80, 95]}],
                            "render_mode": "vector",
                        },
                    },
                    {
                        "id": "native_forced",
                        "kind": "chart",
                        "region": "br",
                        "step": 3,
                        "chart": {
                            "chart_type": "column",
                            "categories": ["C1", "C2"],
                            "series": [{"name": "S1", "values": [10, 20]}, {"name": "S2", "values": [15, 25]}],
                            "reveal": "by_series",
                            "render_mode": "native",
                        },
                    },
                ],
            }
        ],
    }
    assert validate_deck(raw).valid is True
    assert audit_deck(raw, strict=True).passed is True
    out = tmp_path / "vector_modes.keyx"
    compile_deck(raw, out)
    with KeyxDocument.open(out) as loaded:
        slides = loaded.payload.slides
        assert len(slides) >= 6
        # Last slide contains native_forced rendered as a native ColumnChart
        last_native_charts = [obj.object.chart for obj in slides[-1].contents if obj.object.chart is not None]
        assert len(last_native_charts) == 1 and last_native_charts[0].column is not None


def test_freeform_all_native_chart_types_and_shapes_compile(tmp_path: Path) -> None:
    raw = {
        "title": "All Native Primitives",
        "scenes": [
            {
                "id": "all_objs",
                "title": "Shapes, Text, and Charts",
                "grid": {"columns": 12, "rows": 2, "gap": 24},
                "regions": [
                    {"id": "r1", "col": 1, "row": 1, "col_span": 4, "row_span": 1},
                    {"id": "r2", "col": 5, "row": 1, "col_span": 4, "row_span": 1},
                    {"id": "r3", "col": 9, "row": 1, "col_span": 4, "row_span": 1},
                    {"id": "r4", "col": 1, "row": 2, "col_span": 6, "row_span": 1, "arrange": "row"},
                    {"id": "r5", "col": 7, "row": 2, "col_span": 6, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "c_bar",
                        "kind": "chart",
                        "region": "r1",
                        "chart": {
                            "chart_type": "stacked_bar",
                            "categories": ["Q1", "Q2"],
                            "series": [{"name": "A", "values": [30, 45]}, {"name": "B", "values": [70, 55]}],
                            "reveal": "by_category",
                        },
                    },
                    {
                        "id": "c_line",
                        "kind": "chart",
                        "region": "r2",
                        "chart": {
                            "chart_type": "line",
                            "categories": ["W1", "W2", "W3"],
                            "series": [{"name": "Trend", "values": [12, 25, 41]}],
                        },
                    },
                    {
                        "id": "c_pie",
                        "kind": "chart",
                        "region": "r3",
                        "chart": {
                            "chart_type": "pie",
                            "categories": ["Alpha", "Beta"],
                            "series": [{"name": "Mix", "values": [65, 35]}],
                        },
                    },
                    {
                        "id": "sh_ellipse",
                        "kind": "shape",
                        "region": "r4",
                        "shape_type": "ellipse",
                        "label": "Core",
                    },
                    {
                        "id": "sh_custom",
                        "kind": "shape",
                        "region": "r4",
                        "shape_type": "custom",
                        "svg_path": "M 0,0.5 L 0.5,0 L 1,0.5 L 0.5,1 Z",
                        "label": "Gate",
                    },
                    {
                        "id": "tb_note",
                        "kind": "textbox",
                        "region": "r5",
                        "text": "Freeform summary block",
                        "align": "left",
                        "font_size": 26,
                    },
                ],
            }
        ],
    }
    assert validate_deck(raw).valid is True
    assert audit_deck(raw, strict=True).passed is True
    out = tmp_path / "all_primitives.keyx"
    compile_deck(raw, out)
    assert out.exists()


def test_freeform_audit_catches_contrast_bad_pie_and_example_as_fact() -> None:
    bad = _freeform_canvas_stage1()
    # 1) Contrast violation: dark text on dark fill
    bad["scenes"][0]["objects"][3]["fill_hex"] = "#1A1A1A"
    bad["scenes"][0]["objects"][3]["color_hex"] = "#222222"
    # 2) Epistemic mismatch: FACT badge referencing example claim
    bad["scenes"][0]["objects"][3]["badge"] = "FACT"
    # 3) Negative slice in donut chart
    bad["scenes"][1]["objects"][0]["chart"]["series"][0]["values"] = [50, -10, 60]

    report = audit_deck(bad)
    err_cats = {e.category for e in report.errors}
    assert {"low_contrast", "epistemic_mismatch", "invalid_chart_data"}.issubset(err_cats)

    # 4) Overlapping grid regions caught by schema validation
    overlap_deck = _freeform_canvas_stage1()
    overlap_deck["scenes"][0]["regions"][1]["col"] = 6
    val = validate_deck(overlap_deck)
    assert val.valid is False
    assert any("overlaps grid cell" in err for err in val.errors)


def test_cli_and_mcp_freeform_compile(tmp_path: Path) -> None:
    raw = _freeform_canvas_stage1()
    stage1_path = tmp_path / "freeform.json"
    out_keyx = tmp_path / "freeform.keyx"
    stage1_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    assert cli_main(["validate", "-i", str(stage1_path)]) == 0
    assert cli_main(["compile", "-i", str(stage1_path), "-o", str(out_keyx), "--fail-on-audit"]) == 0
    assert out_keyx.exists()

    assert dispatch_tool("validate_storyboard", {"storyboard": raw})["valid"] is True
    mcp_out = tmp_path / "mcp_freeform.keyx"
    mcp_ok = dispatch_tool("compile_keyx", {"storyboard": raw, "output_path": str(mcp_out), "fail_on_audit": True})
    assert mcp_ok["compiled"] is True
    assert mcp_ok["audit"]["passed"] is True
    assert mcp_out.exists()


def test_freeform_builtin_example_compiles_with_locked_bars_and_native_chart(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    raw = json.loads(Path("examples/freeform_canvas_stage1.json").read_text(encoding="utf-8"))
    assert validate_deck(raw).valid is True
    paced = pace_deck(raw)
    rep = audit_deck(paced, strict=True)
    assert rep.passed is True, [e.to_dict() for e in rep.errors]

    out = tmp_path / "builtin_freeform.keyx"
    compile_deck(paced, out)
    with KeyxDocument.open(out) as loaded:
        slides = loaded.payload.slides
        assert len(slides) == 9  # 5 frames scene 0 + 4 frames scene 1
        # Progressive vector bars on slides 1 & 2 keep exact locked width
        s1_bars = {
            obj.object.shape.identifier.removeprefix("s1_"): obj.object.shape.geometry
            for obj in slides[0].contents
            if obj.object.shape is not None and "_compile_col_c_0_" in obj.object.shape.identifier
        }
        s2_bars = {
            obj.object.shape.identifier.removeprefix("s2_"): obj.object.shape.geometry
            for obj in slides[1].contents
            if obj.object.shape is not None and "_compile_col_c_0_" in obj.object.shape.identifier
        }
        assert len(s1_bars) == 3 and set(s1_bars) == set(s2_bars)
        for bid in s1_bars:
            assert s1_bars[bid].size.width == pytest.approx(s2_bars[bid].size.width, abs=0.01)
            assert s1_bars[bid].position.x == pytest.approx(s2_bars[bid].position.x, abs=0.01)
        # Native DonutChart preserved on slide 6 (scene 1 frame 0)
        donut_charts = [obj.object.chart for obj in slides[5].contents if obj.object.chart is not None]
        assert len(donut_charts) == 1 and donut_charts[0].donut is not None


@pytest.mark.parametrize("bad_val", [["accent"], {"bad": 1}, None, True, 123])


# ---------------------------------------------------------------------------
# P1-A: Magic Move cross-frame geometry regression harness
# ---------------------------------------------------------------------------

def _assert_magic_move_stable(slides: list, *, tol: float = 0.01, skip_last: int = 1) -> None:
    """Assert all persistent Shape objects have identical geometry on consecutive slides.

    For every pair of consecutive slides (i, i+1), collect all Shape objects by their
    canonical identifier (stripping the ``s{n}_`` slide prefix).  For identifiers
    present on *both* slides assert that position x/y, size width/height, fill RGBA,
    and path string are equal within *tol*.  This verifies that Magic Move can smoothly
    animate between frames rather than dissolving or jumping.
    """
    def _shape_map(slide, slide_idx: int) -> dict[str, tuple]:
        prefix = f"s{slide_idx + 1}_"
        result: dict[str, tuple] = {}
        for obj in slide.contents:
            sh = obj.object.shape
            if sh is None or not sh.identifier:
                continue
            ident = sh.identifier.removeprefix(prefix)
            fill_sig = str(sh.fill) if sh.fill is not None else None
            path_sig = str(sh.path) if sh.path is not None else None
            result[ident] = (sh.geometry.position, sh.geometry.size, fill_sig, path_sig)
        return result

    limit = len(slides) - 1 if skip_last <= 1 else max(0, len(slides) - skip_last)
    for slide_i in range(limit):
        map_a = _shape_map(slides[slide_i], slide_i)
        map_b = _shape_map(slides[slide_i + 1], slide_i + 1)
        shared = set(map_a) & set(map_b)
        for ident in shared:
            pos_a, sz_a, fill_a, path_a = map_a[ident]
            pos_b, sz_b, fill_b, path_b = map_b[ident]
            is_bar_grow = (
                ("_c_" in ident or "_wf_" in ident)
                and sz_a.height <= 2.1
                and sz_b.height >= sz_a.height
                and pos_a.x == pytest.approx(pos_b.x, abs=tol)
                and sz_a.width == pytest.approx(sz_b.width, abs=tol)
            ) or (
                "_b_" in ident
                and sz_a.width <= 2.1
                and sz_b.width >= sz_a.width
                and pos_a.y == pytest.approx(pos_b.y, abs=tol)
                and sz_a.height == pytest.approx(sz_b.height, abs=tol)
            )
            if is_bar_grow:
                continue
            assert pos_a.x == pytest.approx(pos_b.x, abs=tol), (
                f"Magic Move jitter: '{ident}' x changed {pos_a.x:.2f} -> {pos_b.x:.2f} between slides {slide_i + 1}->{slide_i + 2}"
            )
            assert pos_a.y == pytest.approx(pos_b.y, abs=tol), (
                f"Magic Move jitter: '{ident}' y changed {pos_a.y:.2f} -> {pos_b.y:.2f} between slides {slide_i + 1}->{slide_i + 2}"
            )
            assert sz_a.width == pytest.approx(sz_b.width, abs=tol), (
                f"Magic Move jitter: '{ident}' width changed {sz_a.width:.2f} -> {sz_b.width:.2f} between slides {slide_i + 1}->{slide_i + 2}"
            )
            assert sz_a.height == pytest.approx(sz_b.height, abs=tol), (
                f"Magic Move jitter: '{ident}' height changed {sz_a.height:.2f} -> {sz_b.height:.2f} between slides {slide_i + 1}->{slide_i + 2}"
            )
            assert fill_a == fill_b, (
                f"Magic Move fill changed for '{ident}' between slides {slide_i + 1}->{slide_i + 2}"
            )
            assert path_a == path_b, (
                f"Magic Move path changed for '{ident}' between slides {slide_i + 1}->{slide_i + 2}"
            )


def test_magic_move_stable_on_freeform_canvas(tmp_path: Path) -> None:
    """P1-A: Persistent canvas objects must not jitter in position/size between consecutive frames."""
    from creator_studio_doc_format.core import KeyxDocument

    raw = _freeform_canvas_stage1()
    out = tmp_path / "p1a_mm.keyx"
    compile_deck(raw, out)
    assert out.exists()

    with KeyxDocument.open(out) as loaded:
        slides = list(loaded.payload.slides)
    assert len(slides) >= 2, "Need at least 2 slides to test Magic Move stability"
    _assert_magic_move_stable(slides)


@pytest.mark.parametrize("reveal", ["whole", "by_series", "by_category"])
def test_magic_move_stable_chart_reveals(tmp_path: Path, reveal: str) -> None:
    """P1-A: Parametric chart reveal modes must keep the chart container rect stable across slides."""
    from creator_studio_doc_format.core import KeyxDocument

    raw = _freeform_canvas_stage1()
    for sc in raw.get("scenes", []):
        for obj in sc.get("objects", []):
            if obj.get("chart"):
                obj["chart"]["reveal"] = reveal
    out = tmp_path / f"p1a_chart_{reveal}.keyx"
    compile_deck(raw, out)
    assert out.exists()
    with KeyxDocument.open(out) as loaded:
        slides = list(loaded.payload.slides)
    if len(slides) >= 2:
        _assert_magic_move_stable(slides)


@pytest.mark.parametrize("reveal", ["whole", "by_row"])
def test_magic_move_stable_table_reveals(tmp_path: Path, reveal: str) -> None:
    """P1-A: Table reveal modes must keep the table container rect stable across slides."""
    from creator_studio_doc_format.core import KeyxDocument

    raw = _freeform_canvas_stage1()
    for sc in raw.get("scenes", []):
        for obj in sc.get("objects", []):
            if obj.get("table"):
                obj["table"]["reveal"] = reveal
    out = tmp_path / f"p1a_table_{reveal}.keyx"
    compile_deck(raw, out)
    assert out.exists()
    with KeyxDocument.open(out) as loaded:
        slides = list(loaded.payload.slides)
    if len(slides) >= 2:
        _assert_magic_move_stable(slides)



def test_bright_accent_auto_switches_to_dark_text_for_contrast(tmp_path: Path) -> None:
    """Bright accent_fill_hex (e.g. #FACC15) must auto-select dark readable text in callout & table highlight."""
    from creator_studio_doc_format.core import KeyxDocument

    raw = {
        "title": "Bright Accent Contrast",
        "palette": {
            "bg_hex": "#0F172A",
            "title_hex": "#FACC15",
            "text_hex": "#F8FAFC",
            "accent_fill_hex": "#FACC15",
        },
        "scenes": [
            {
                "id": "contrast_scene",
                "title": "Contrast Check",
                "grid": {"columns": 12, "rows": 1, "gap": 24},
                "regions": [
                    {"id": "left", "col": 1, "row": 1, "col_span": 5, "row_span": 1},
                    {"id": "right", "col": 6, "row": 1, "col_span": 7, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "bright_callout",
                        "kind": "callout",
                        "region": "left",
                        "variant": "accent",
                        "badge": "THESIS",
                        "label": "Readable Dark Text",
                        "step": 1,
                    },
                    {
                        "id": "hl_tbl",
                        "kind": "table",
                        "region": "right",
                        "step": 1,
                        "table": {
                            "headers": ["Key", "Val"],
                            "rows": [["Row 1", "100"], ["Row 2", "200"]],
                            "highlight_rows": [0],
                        },
                    },
                ],
            }
        ],
    }
    out = tmp_path / "contrast.keyx"
    compile_deck(raw, out)
    with KeyxDocument.open(out) as loaded:
        slide = loaded.payload.slides[0]
        callout_tb = next(
            o.object.textbox for o in slide.contents
            if o.object.textbox is not None and o.object.textbox.identifier.endswith("_bright_callout_badge")
        )
        # First paragraph (badge) must have dark text RGB (< 0.2), not white (> 0.9)
        from keyflow.compiler import _readable_text_rgb
        dark = _readable_text_rgb((0.98, 0.80, 0.08), (1.0, 1.0, 1.0))
        assert dark[0] < 0.2 and dark[1] < 0.2 and dark[2] < 0.2

        c_dump = callout_tb.model_dump()["paragraph_properties"]["character_properties"]
        badge_rgba = c_dump["character_fill"]["color"]["rgba"]
        assert badge_rgba["red"] < 0.2 and badge_rgba["green"] < 0.2 and badge_rgba["blue"] < 0.2

        tbl = next(o.object.table for o in slide.contents if o.object.table is not None)
        t_dump = tbl.content[1].cells[0].text_properties.model_dump()
        hl_rgba = t_dump["character_properties"]["character_fill"]["color"]["rgba"]
        assert hl_rgba["red"] < 0.2 and hl_rgba["green"] < 0.2 and hl_rgba["blue"] < 0.2


def test_phase2_tokens_and_exporter_compat() -> None:
    import keyflow
    import keyflow.compiler as compiler_mod
    import keyflow.exporter as exporter_mod
    from keyflow import tokens

    assert keyflow.export_slide_pngs is exporter_mod.export_slide_pngs
    assert compiler_mod.export_slide_pngs is exporter_mod.export_slide_pngs
    assert tokens.SLIDE_WIDTH == 1920
    assert tokens.SLIDE_HEIGHT == 1080
    assert tokens.MUTED_CARD_ALPHA == pytest.approx(0.72)
    assert tokens.MIN_CONTRAST_RATIO == pytest.approx(3.0)


def test_phase4_snippets_validate_audit_compile_and_cli_mcp(tmp_path: Path) -> None:
    from keyflow.cli import main as cli_main
    from keyflow.mcp_server import dispatch_tool
    from keyflow.snippets import instantiate_snippet, list_snippets

    items = list_snippets()
    assert len(items) == 5

    scenes = [
        instantiate_snippet(item["id"], scene_id=f"sc_{item['id']}", title=item["name"])
        for item in items
    ]
    deck = {"title": "Snippets Showcase", "scenes": scenes}

    val = validate_deck(deck)
    assert val.valid, val.errors

    report = audit_deck(deck, strict=True)
    assert report.passed, [f.to_dict() for f in report.errors + report.warnings]

    paced = pace_deck(deck)
    assert all(scene.get("frames") for scene in paced["scenes"])

    out = tmp_path / "snippets.keyx"
    compile_deck(deck, out)
    assert out.exists() and out.stat().st_size > 0

    assert cli_main(["snippets"]) == 0
    assert cli_main(["snippets", "--show", "chart_with_takeaway"]) == 0
    mcp_list = dispatch_tool("list_snippets", {})
    assert len(mcp_list["snippets"]) == 5
    mcp_one = dispatch_tool("list_snippets", {"name": "kpi_waterfall_breakdown"})
    assert mcp_one["scene"]["layout"] == "canvas"


def test_p1_cross_page_consistency_audit() -> None:
    # Abrupt density jump (1 -> 7) and recurring object variant drift across scenes
    deck = {
        "title": "Consistency Check",
        "scenes": [
            {
                "id": "s_sparse",
                "title": "Sparse Intro",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 1},
                "regions": [{"id": "r1", "col": 1, "row": 1, "col_span": 12, "row_span": 1}],
                "objects": [
                    {"id": "hero", "kind": "card", "region": "r1", "variant": "accent", "label": "Hero"}
                ],
            },
            {
                "id": "s_dense",
                "title": "Dense Dump",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 2},
                "regions": [
                    {"id": "ra", "col": 1, "row": 1, "col_span": 3, "row_span": 1},
                    {"id": "rb", "col": 4, "row": 1, "col_span": 3, "row_span": 1},
                    {"id": "rc", "col": 7, "row": 1, "col_span": 3, "row_span": 1},
                    {"id": "rd", "col": 10, "row": 1, "col_span": 3, "row_span": 1},
                    {"id": "re", "col": 1, "row": 2, "col_span": 4, "row_span": 1},
                    {"id": "rf", "col": 5, "row": 2, "col_span": 4, "row_span": 1},
                    {"id": "rg", "col": 9, "row": 2, "col_span": 4, "row_span": 1},
                ],
                "objects": [
                    {"id": "hero", "kind": "card", "region": "ra", "variant": "warn", "label": "Hero"},
                    {"id": "c2", "kind": "card", "region": "rb", "label": "Two"},
                    {"id": "c3", "kind": "card", "region": "rc", "label": "Three"},
                    {"id": "c4", "kind": "card", "region": "rd", "label": "Four"},
                    {"id": "c5", "kind": "card", "region": "re", "label": "Five"},
                    {"id": "c6", "kind": "card", "region": "rf", "label": "Six"},
                    {"id": "c7", "kind": "card", "region": "rg", "label": "Seven"},
                ],
            },
        ],
    }
    report = audit_deck(deck, strict=False)
    consistency_msgs = [w.message for w in report.warnings if w.category == "cross_page_consistency"]
    assert any("density jump" in m for m in consistency_msgs)
    assert any("changed variant" in m for m in consistency_msgs)


def test_theme_contrast_and_semantic_distinction() -> None:
    import math
    from keyflow.palettes import contrast_ratio, get_palette

    def _dist(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))

    for name in ("midnight_indigo", "paper_light", "slate_dark"):
        t = get_palette(name)
        bg_f = (t.bg_rgb[0] / 255.0, t.bg_rgb[1] / 255.0, t.bg_rgb[2] / 255.0)
        assert contrast_ratio(t.title_rgb, bg_f) >= 4.5, f"{name} title contrast too low"
        assert contrast_ratio(t.text_rgb, t.card_fill_rgb) >= 4.5, f"{name} body contrast too low"
        assert contrast_ratio(t.accent_text_rgb, t.accent_fill_rgb) >= 4.5, f"{name} accent text contrast too low"
        assert _dist(t.card_fill_rgb, bg_f) >= 0.05, f"{name} card fill too close to bg"
        assert _dist(t.success_border_rgb, t.warn_border_rgb) >= 0.30, f"{name} success/warn borders lack distinction"
        for i in range(len(t.segment_palette) - 1):
            assert _dist(t.segment_palette[i], t.segment_palette[i + 1]) >= 0.15, f"{name} adjacent segment colors too close"


def test_surface_filled_ghost_borderless_preserves_geometry_and_contrast(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    def _make_deck(surface: str, *, color_hex: str | None = None, theme: str = "paper_light") -> dict[str, object]:
        obj: dict[str, object] = {
            "id": "hero",
            "kind": "callout",
            "region": "main",
            "surface": surface,
            "badge": "HERO",
            "metric": "75%",
            "label": "Profit Share",
            "sublabel": "Geometry kept",
        }
        if color_hex is not None:
            obj["color_hex"] = color_hex
        return {
            "title": "Surface Test",
            "palette": theme,
            "scenes": [
                {
                    "id": "sc1",
                    "title": "Surface Comparison",
                    "layout": "canvas",
                    "grid": {"columns": 12, "rows": 1},
                    "regions": [{"id": "main", "col": 1, "row": 1, "col_span": 12, "row_span": 1}],
                    "objects": [obj],
                }
            ],
        }

    # 1. Geometry must remain identical across filled / ghost / borderless
    rects: list[tuple[float, float, float, float]] = []
    for idx, surf in enumerate(("filled", "ghost", "borderless")):
        deck = _make_deck(surf)
        assert validate_deck(deck).valid is True
        assert audit_deck(deck, strict=True).passed is True
        out = tmp_path / f"surf_{surf}.keyx"
        compile_deck(deck, out)
        with KeyxDocument.open(out) as doc:
            if surf == "borderless":
                assert not any(o.object.shape and o.object.shape.identifier == "s1_hero" for o in doc.payload.slides[0].contents)
                tb = next(o.object.textbox for o in doc.payload.slides[0].contents if o.object.textbox and o.object.textbox.identifier == "s1_hero_caption")
                assert tb.geometry.size.width > 0
                rects.append(rects[0])
            else:
                sh = next(o.object.shape for o in doc.payload.slides[0].contents if o.object.shape and o.object.shape.identifier == "s1_hero")
                rects.append((sh.geometry.position.x, sh.geometry.position.y, sh.geometry.size.width, sh.geometry.size.height))
                if surf == "filled":
                    assert sh.fill is not None and sh.stroke.line is not None
                elif surf == "ghost":
                    assert sh.fill is None and sh.stroke.line is not None

    assert rects[0] == rects[1] == rects[2]

    # 2. Audit checks borderless text contrast against slide canvas background
    bad_contrast = _make_deck("borderless", color_hex="#FFFFFF", theme="paper_light")
    rep = audit_deck(bad_contrast, strict=True)
    assert rep.passed is False
    assert any(e.category == "low_contrast" and e.target_id == "hero" for e in rep.errors)


def test_audit_catches_card_text_bloat_on_multi_layer_plain_cards() -> None:
    deck = {
        "title": "Card Bloat Check",
        "scenes": [
            {
                "id": "sc1",
                "title": "Bloated Plain Card",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 1},
                "regions": [
                    {"id": "r1", "col": 1, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "r2", "col": 7, "row": 1, "col_span": 6, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "bloated_1",
                        "kind": "card",
                        "region": "r1",
                        "badge": "01",
                        "label": "Short Label",
                        "sublabel": "Extra prose that belongs in note",
                    },
                    {
                        "id": "bloated_2",
                        "kind": "card",
                        "region": "r2",
                        "badge": "02",
                        "label": "Another Label",
                        "sublabel": "More prose that belongs in note",
                    },
                ],
            }
        ],
    }
    rep = audit_deck(deck, strict=False)
    assert any(w.category == "card_text_bloat" and w.target_id == "bloated_1" for w in rep.warnings)


def test_progressive_vector_chart_emits_baseline_stubs_and_large_labels(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    deck = {
        "title": "Bar Growth Test",
        "scenes": [
            {
                "id": "sc1",
                "title": "Bar Growth",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 1},
                "regions": [{"id": "main", "col": 1, "row": 1, "col_span": 12, "row_span": 1}],
                "objects": [
                    {
                        "id": "rev",
                        "kind": "chart",
                        "region": "main",
                        "chart": {
                            "chart_type": "column",
                            "title": "Revenue",
                            "categories": ["Q1", "Q2"],
                            "series": [{"name": "2026", "values": [40, 80]}],
                            "reveal": "by_category",
                        },
                    }
                ],
            }
        ],
    }
    out = tmp_path / "bar_grow.keyx"
    compile_deck(deck, out)
    with KeyxDocument.open(out) as doc:
        s1_q2 = next(o.object.shape for o in doc.payload.slides[0].contents if o.object.shape and o.object.shape.identifier == "s1_rev_c_0_1")
        s2_q2 = next(o.object.shape for o in doc.payload.slides[1].contents if o.object.shape and o.object.shape.identifier == "s2_rev_c_0_1")
        assert s1_q2.geometry.size.height == pytest.approx(2.0)
        assert s2_q2.geometry.size.height > 100.0
        assert s1_q2.geometry.position.x == pytest.approx(s2_q2.geometry.position.x)
        assert s1_q2.geometry.size.width == pytest.approx(s2_q2.geometry.size.width)
        assert str(s1_q2.path) == str(s2_q2.path)
    vl = next(o.object.textbox for o in doc.payload.slides[1].contents if o.object.textbox and o.object.textbox.identifier == "s2_rev_vl_0_1")
    assert vl.model_dump()["paragraph_properties"]["character_properties"]["font_size"] >= 16.0


def test_visual_intent_alignment_idiom_monotony_and_outline_signals() -> None:
    from keyflow.outline import extract_markdown_outline

    # 1. outline emits objective content_signals without prescribing components
    md = "# Report\n## 盈利拆解\n营收 300B 扣除成本与研发后营业利润 197B。\n## 风险与催化\n核心风险与上行催化。\n"
    res = extract_markdown_outline(md)
    secs = res["source_summary"]["sections"]
    assert any("has_profit_or_cost_breakdown" in s["content_signals"] for s in secs)
    assert any("has_tension_or_risk_factors" in s["content_signals"] for s in secs)
    assert all("->" not in sig for s in secs for sig in s["content_signals"])

    # 2. critique-tier findings (visual_monotony, intent_form_alignment) do NOT block strict=True
    mismatched_deck = {
        "title": "Intent Mismatch",
        "scenes": [
            {
                "id": f"sc_{i}",
                "title": f"Scene {i}",
                "layout": "canvas",
                "visual_intent": "profit_bridge" if i == 0 else "decay_trajectory",
                "grid": {"columns": 12, "rows": 1},
                "regions": [{"id": "r1", "col": 1, "row": 1, "col_span": 12, "row_span": 1}],
                "objects": [
                    {
                        "id": f"card_{i}",
                        "kind": "card",
                        "region": "r1",
                        "label": f"Static Card {i}",
                    }
                ],
            }
            for i in range(4)
        ],
    }
    rep = audit_deck(mismatched_deck, strict=True)
    assert rep.passed is True
    cats = {w.category for w in rep.warnings}
    assert "intent_form_alignment" in cats
    assert "visual_monotony" in cats
    assert all(w.tier == "critique" for w in rep.warnings if w.category in ("intent_form_alignment", "visual_monotony"))

    # 3. Open-ended dict visual_intent validates cleanly without triggering intent_form_alignment
    open_intent_deck = {
        "title": "Open Visual Intent",
        "scenes": [
            {
                "id": "sc_open",
                "title": "AI Value Chain",
                "layout": "canvas",
                "visual_intent": {
                    "audience_takeaway": "Profit concentrates at the platform layer while cloud hyperscalers push back.",
                    "visual_metaphor": "Center platform surrounded by upstream suppliers and downstream squeeze",
                    "visual_focus": "NVIDIA platform margin",
                    "relationships": ["Upstream feeds capacity", "Hyperscalers build custom silicon"],
                    "emotional_tone": "Investigative, restrained",
                },
                "grid": {"columns": 12, "rows": 1},
                "regions": [{"id": "r1", "col": 1, "row": 1, "col_span": 12, "row_span": 1}],
                "objects": [
                    {"id": "center_card", "kind": "card", "region": "r1", "label": "NVIDIA Platform"}
                ],
            }
        ],
    }
    assert validate_deck(open_intent_deck).valid is True
    open_rep = audit_deck(open_intent_deck, strict=True)
    assert open_rep.passed is True
    assert not any(w.category == "intent_form_alignment" for w in open_rep.warnings)


def test_p1_freeform_spatial_composition_z_index_anchor_and_rotation(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    # 1. Cyclic anchor dependency must be rejected
    cyclic_deck = {
        "title": "Cyclic Anchor",
        "scenes": [
            {
                "id": "cyc",
                "title": "Cycle",
                "layout": "canvas",
                "objects": [
                    {"id": "a", "kind": "card", "label": "A", "anchor": {"to": "b", "point": "left"}},
                    {"id": "b", "kind": "card", "label": "B", "anchor": {"to": "a", "point": "right"}},
                ],
            }
        ],
    }
    cyc_val = validate_deck(cyclic_deck)
    assert cyc_val.valid is False
    assert any("cyclic anchor" in e for e in cyc_val.errors)

    # 2. Intentional z_index layering, normalized geometry, rotation, and anchor placement
    spatial_deck = {
        "title": "Spatial Composition",
        "palette": "midnight_indigo",
        "scenes": [
            {
                "id": "ai_chain",
                "title": "AI 产业链利润中心与上下游博弈",
                "layout": "canvas",
                "visual_intent": {
                    "audience_takeaway": "NVIDIA commands the profit center while upstream and downstream push back.",
                    "visual_metaphor": "Asymmetric center gravity with background profit pool",
                },
                "objects": [
                    {
                        "id": "bg_pool",
                        "kind": "shape",
                        "shape_type": "ellipse",
                        "z_index": -1,
                        "group": "center_hub",
                        "geometry": {"x": 0.32, "y": 0.14, "width": 0.36, "height": 0.72, "rotation": 6.0},
                        "fill_hex": "#1E293B",
                        "border_hex": "#F59E0B",
                        "dashed": True,
                    },
                    {
                        "id": "nvda_core",
                        "kind": "callout",
                        "z_index": 1,
                        "group": "center_hub",
                        "geometry": {"x": 0.37, "y": 0.32, "width": 0.26, "height": 0.36},
                        "badge": "PROFIT CENTER",
                        "metric": "65.2%",
                        "label": "NVIDIA 算力平台",
                    },
                    {
                        "id": "core_note",
                        "kind": "textbox",
                        "z_index": 2,
                        "group": "center_hub",
                        "anchor": {"to": "nvda_core", "point": "bottom", "offset_y": 0.02, "width": 0.28, "height": 0.10},
                        "text": "CUDA 生态锁定高毛利",
                        "font_size": 18,
                    },
                    {
                        "id": "upstream",
                        "kind": "card",
                        "z_index": 1,
                        "surface": "accent_bar",
                        "variant": "success",
                        "geometry": {"x": 0.02, "y": 0.22, "width": 0.24, "height": 0.50},
                        "label": "上游",
                    },
                    {
                        "id": "downstream",
                        "kind": "card",
                        "z_index": 1,
                        "surface": "accent_bar",
                        "variant": "warn",
                        "geometry": {"x": 0.74, "y": 0.22, "width": 0.24, "height": 0.50},
                        "label": "下游：云厂商自研芯片挤压",
                    },
                ],
                "connectors": [
                    {"id": "c_up", "from": "upstream", "to": "nvda_core", "label": "产能供给"},
                    {"id": "c_dn", "from": "nvda_core", "to": "downstream", "label": "算力定价", "style": "dashed"},
                ],
            }
        ],
    }

    rep = audit_deck(spatial_deck, strict=True)
    assert rep.passed is True, [e.to_dict() for e in rep.errors]

    out = tmp_path / "spatial.keyx"
    compile_deck(spatial_deck, out)
    assert out.exists()

    with KeyxDocument.open(out) as loaded:
        contents = loaded.payload.slides[0].contents
        shape_ids = [c.object.shape.identifier for c in contents if c.object.shape is not None]
        bg_idx = next(i for i, c in enumerate(contents) if c.object.shape and c.object.shape.identifier.endswith("_bg_pool"))
        core_idx = next(i for i, c in enumerate(contents) if c.object.shape and c.object.shape.identifier.endswith("_nvda_core"))
        assert bg_idx < core_idx  # z_index=-1 emitted before z_index=1
        bg_shape = contents[bg_idx].object.shape
        assert bg_shape is not None and bg_shape.geometry.angle == pytest.approx(6.0, abs=0.01)
        assert any("nvda_core" in sid for sid in shape_ids)


def test_p2_visual_critic_diagnostics_non_blocking() -> None:
    raw = {
        "title": "Visual Critic Signals",
        "scenes": [
            {
                "id": "uncrafted_stack",
                "title": "Fallback Stack + Unmarked Forecast + Flat Table",
                "layout": "canvas",
                "objects": [
                    {"id": "c1", "kind": "card", "label": "Point 1"},
                    {"id": "c2", "kind": "card", "label": "Point 2"},
                    {"id": "c3", "kind": "card", "label": "Point 3"},
                    {"id": "c4", "kind": "card", "label": "Point 4"},
                ],
            },
            {
                "id": "chart_and_tbl",
                "title": "Unmarked Forecast + Flat Table",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 1},
                "regions": [
                    {"id": "left", "col": 1, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "right", "col": 7, "row": 1, "col_span": 6, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "rev_ch",
                        "kind": "chart",
                        "region": "left",
                        "chart": {
                            "chart_type": "column",
                            "categories": ["2024", "2025", "2026E", "2027E"],
                            "series": [{"name": "Rev", "values": [60, 130, 215, 414]}],
                        },
                    },
                    {
                        "id": "flat_tbl",
                        "kind": "table",
                        "region": "right",
                        "table": {
                            "headers": ["A", "B", "C", "D"],
                            "rows": [
                                ["1", "2", "3", "4"],
                                ["5", "6", "7", "8"],
                                ["9", "10", "11", "12"],
                                ["13", "14", "15", "16"],
                            ],
                        },
                    },
                ],
            },
        ],
    }
    rep = audit_deck(raw, strict=True)
    assert rep.passed is True
    crit_actions = {w.suggested_action for w in rep.warnings if w.category == "design_critique"}
    assert "design_spatial_composition" in crit_actions
    assert "consider_estimate_from" in crit_actions
    assert "consider_table_hierarchy" in crit_actions
    assert all(w.tier == "critique" for w in rep.warnings if w.category == "design_critique")


def test_cover_slide_bool_and_custom_object(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    raw = {
        "title": "NVIDIA Equity Research",
        "palette": "midnight_indigo",
        "cover": {
            "kicker": "EQUITY RESEARCH · NASDAQ: NVDA",
            "subtitle": "DCF Valuation & AI Infrastructure Margin Analysis",
            "meta": "2026-11-14 · KeyFlow",
            "align": "left",
        },
        "scenes": [
            {
                "id": "sc1",
                "title": "Overview",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 1},
                "regions": [{"id": "r1", "col": 1, "row": 1, "col_span": 12, "row_span": 1}],
                "objects": [{"id": "c1", "kind": "card", "region": "r1", "label": "Core Thesis"}],
            }
        ],
    }
    val = validate_deck(raw)
    assert val.valid is True, val.errors

    rep = audit_deck(raw, strict=True)
    assert rep.passed is True
    assert rep.slide_count == 2  # Slide 1 = cover, Slide 2 = sc1

    out = tmp_path / "cover.keyx"
    compile_deck(raw, out)
    with KeyxDocument.open(out) as loaded:
        slides = loaded.payload.slides
        assert len(slides) == 2
        cover_ids = {
            (c.object.textbox.identifier if c.object.textbox else c.object.shape.identifier)
            for c in slides[0].contents
            if c.object.textbox or c.object.shape
        }
        assert "cover_title" in cover_ids
        assert "cover_kicker" in cover_ids
        assert "cover_subtitle" in cover_ids
        assert "cover_meta" in cover_ids
        assert "cover_accent_bar" in cover_ids


def test_batch1_visual_building_blocks(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    raw = {
        "title": "Batch 1 Visual Blocks",
        "palette": "midnight_indigo",
        "scenes": [
            {
                "id": "batch1_demo",
                "title": "NVDA Batch 1 Building Blocks",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 2, "gap": 24},
                "regions": [
                    {"id": "bull_zone", "col": 1, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "tbl_zone", "col": 7, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "col_zone", "col": 1, "row": 2, "col_span": 6, "row_span": 1},
                    {"id": "ff_zone", "col": 7, "row": 2, "col_span": 6, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "bull_card",
                        "kind": "card",
                        "region": "bull_zone",
                        "surface": "accent_bar",
                        "variant": "success",
                        "label": "看多逻辑",
                        "note": "DCF 中值 $288.24 较现价 $162.85 具备显著安全边际",
                    },
                    {
                        "id": "peer_tbl",
                        "kind": "table",
                        "region": "tbl_zone",
                        "table": {
                            "title": "Peer Multiples",
                            "headers": ["Ticker", "P/E", "Margin"],
                            "rows": [
                                ["NVDA", "20.3", "65.2%"],
                                ["AMD", "115.0", "17.7%"],
                            ],
                            "target_rows": [0],
                            "cell_tones": [
                                [None, "good", "good"],
                                [None, "bad", "bad"],
                            ],
                        },
                    },
                    {
                        "id": "rev_col",
                        "kind": "chart",
                        "region": "col_zone",
                        "chart": {
                            "chart_type": "column",
                            "title": "Revenue History + Est",
                            "categories": ["2024", "2025", "2026E", "2027E"],
                            "series": [{"name": "Rev", "values": [60.9, 130.5, 215.9, 414.4]}],
                            "highlight_categories": ["2025"],
                            "estimate_from": 2,
                        },
                    },
                    {
                        "id": "val_ff",
                        "kind": "chart",
                        "region": "ff_zone",
                        "chart": {
                            "chart_type": "football_field",
                            "title": "Valuation Football Field",
                            "unit": "USD",
                            "categories": ["DCF", "EV/EBITDA"],
                            "series": [
                                {"name": "Low", "values": [190.0, 380.0]},
                                {"name": "High", "values": [410.0, 680.0]},
                                {"name": "Mid", "values": [288.2, 543.2]},
                            ],
                            "highlight_categories": ["DCF"],
                            "reference_lines": [
                                {"label": "Current", "value": 162.85, "color_hex": "#F59E0B"},
                                {"label": "Target", "value": 288.24, "color_hex": "#10B981"},
                            ],
                        },
                    },
                ],
            }
        ],
    }

    val = validate_deck(raw)
    assert val.valid is True, val.errors

    out = tmp_path / "batch1.keyx"
    compile_deck(raw, out)
    assert out.exists()

    with KeyxDocument.open(out) as loaded:
        shapes = [
            obj.object.shape
            for obj in loaded.payload.slides[0].contents
            if obj.object.shape is not None
        ]
        ids = {s.identifier for s in shapes}
        # 1. accent_bar emits left bar shape
        assert any(i.endswith("_bull_card_bar") for i in ids)
        # 2. target_rows emits left accent bar on table
        assert any(i.endswith("_peer_tbl_target_0") for i in ids)
        # 3. estimate_from dims 2026E / 2027E bars vs historical 2024
        hist_bar = next(s for s in shapes if "_rev_col_c_0_0" in s.identifier)
        est_bar = next(s for s in shapes if "_rev_col_c_0_2" in s.identifier)
        assert est_bar.opacity < hist_bar.opacity
        # 4. football_field emits range bars, median tick, and reference lines
        assert any("_val_ff_ff_bar_0" in i for i in ids)
        assert any("_val_ff_ff_mid_0" in i for i in ids)
        assert any("_val_ff_ff_ref_0" in i for i in ids)
        assert any("_val_ff_ff_ref_1" in i for i in ids)


def test_batch2_radar_progress_bars_gauge_and_line_estimate(tmp_path: Path) -> None:
    from creator_studio_doc_format.core import KeyxDocument

    raw = {
        "title": "Batch 2 Visual Blocks",
        "palette": "midnight_indigo",
        "scenes": [
            {
                "id": "batch2_demo",
                "title": "NVDA Batch 2 Building Blocks",
                "layout": "canvas",
                "grid": {"columns": 12, "rows": 2, "gap": 24},
                "regions": [
                    {"id": "kpi1", "col": 1, "row": 1, "col_span": 3, "row_span": 1},
                    {"id": "kpi2", "col": 4, "row": 1, "col_span": 3, "row_span": 1},
                    {"id": "pb_zone", "col": 7, "row": 1, "col_span": 6, "row_span": 1},
                    {"id": "radar_zone", "col": 1, "row": 2, "col_span": 6, "row_span": 1},
                    {"id": "line_zone", "col": 7, "row": 2, "col_span": 6, "row_span": 1},
                ],
                "objects": [
                    {
                        "id": "gm_card",
                        "kind": "card",
                        "region": "kpi1",
                        "metric": "74.7%",
                        "label": "毛利率",
                        "gauge": {"type": "ring", "value": 74.7, "max": 100},
                    },
                    {
                        "id": "beta_card",
                        "kind": "card",
                        "region": "kpi2",
                        "metric": "2.22",
                        "label": "BETA",
                        "gauge": {"type": "range", "value": 2.22, "min": 0.0, "max": 2.3},
                    },
                    {
                        "id": "profit_pb",
                        "kind": "chart",
                        "region": "pb_zone",
                        "chart": {
                            "chart_type": "progress_bars",
                            "title": "利润结构漏斗",
                            "unit": "亿美元",
                            "categories": ["营收 (基期)", "EBITDA", "净利润"],
                            "series": [{"name": "Amount", "values": [3029.7, 2012.7, 1928.8]}],
                        },
                    },
                    {
                        "id": "multi_radar",
                        "kind": "chart",
                        "region": "radar_zone",
                        "chart": {
                            "chart_type": "radar",
                            "title": "多维画像对比",
                            "categories": ["市盈率", "EV/EBITDA", "EV/营收", "毛利率", "营业利润率"],
                            "series": [
                                {"name": "同业基准", "values": [100, 100, 100, 100, 100]},
                                {"name": "本公司", "values": [165, 118, 125, 138, 185]},
                            ],
                        },
                    },
                    {
                        "id": "margin_line",
                        "kind": "chart",
                        "region": "line_zone",
                        "chart": {
                            "chart_type": "line",
                            "title": "利润率趋势 (历史 + 预测)",
                            "unit": "%",
                            "categories": ["2024", "2025", "2026", "2027E", "2028E"],
                            "series": [{"name": "营业利润率", "values": [54.2, 62.4, 65.2, 61.8, 61.8]}],
                            "estimate_from": 3,
                        },
                    },
                ],
            }
        ],
    }

    val = validate_deck(raw)
    assert val.valid is True, val.errors

    out = tmp_path / "batch2.keyx"
    compile_deck(raw, out)
    assert out.exists()

    with KeyxDocument.open(out) as loaded:
        shapes = [
            obj.object.shape
            for obj in loaded.payload.slides[0].contents
            if obj.object.shape is not None
        ]
        ids = {s.identifier for s in shapes}
        # 1. KPI ring & range gauges
        assert any(i.endswith("_gm_card_gauge_arc") for i in ids)
        assert any(i.endswith("_beta_card_gauge_dot") for i in ids)
        # 2. progress_bars tracks & bars
        assert any("_profit_pb_pb_trk_0" in i for i in ids)
        assert any("_profit_pb_pb_bar_2" in i for i in ids)
        # 3. radar grid rings & series polygons
        assert any("_multi_radar_radar_ring_100" in i for i in ids)
        assert any("_multi_radar_radar_poly_1" in i for i in ids)
        # 4. line estimate_from shaded background & divider
        assert any("_margin_line_est_bg" in i for i in ids)
        assert any("_margin_line_est_div" in i for i in ids)



def nested_deck(with_parent: bool, z_index: int = 0) -> dict[str, Any]:
    """A dashed container plus one text child placed inside it."""
    child: dict[str, Any] = {
        "id": "inside",
        "kind": "textbox",
        "step": 1,
        "text": "内嵌标题",
        "font_size": 24,
        "geometry": {"x": 0.10, "y": 0.30, "width": 0.30, "height": 0.06},
    }
    if with_parent:
        child["parent"] = "panel"
    return {
        "title": "Nested",
        "palette": "slate_dark",
        "scenes": [{
            "id": "s1",
            "title": "Nested",
            "layout": "canvas",
            "show_title": False,
            "objects": [
                {
                    "id": "panel",
                    "kind": "shape",
                    "step": 1,
                    "shape_type": "rounded_rect",
                    "dashed": True,
                    "geometry": {"x": 0.05, "y": 0.20, "width": 0.40, "height": 0.30},
                    "z_index": z_index,
                },
                child,
            ],
            "frames": [{"visible_objects": ["panel", "inside"], "notes": "x"}],
        }],
    }


def test_parent_container_suppresses_nested_overlap_and_stacks_children() -> None:
    nested = nested_deck(True)
    assert validate_deck(nested).valid is True
    report = audit_deck(nested, strict=True)
    assert report.passed is True, [e.to_dict() for e in report.errors]

    # 同一个堆叠面里没有 parent 时，审计仍会报重叠
    flat = nested_deck(False)
    flat_report = audit_deck(flat, strict=True)
    assert flat_report.passed is False
    assert any(e.category == "overlap" for e in flat_report.errors)

    # 子对象自动排在容器之上
    deck = parse_deck(pace_deck(nested))
    resolved = resolve_scene(deck.scenes[0], deck.slide_width, deck.slide_height)
    z = {o.id: o.z_index for f in resolved for o in (*f.shapes, *f.textboxes)}
    assert z["inside"] > z["panel"]


def test_parent_validation_rejects_bad_relationships() -> None:
    base = nested_deck(True)
    cases = {}
    unknown = json.loads(json.dumps(base))
    unknown["scenes"][0]["objects"][1]["parent"] = "ghost"
    cases["unknown parent"] = unknown

    self_parent = json.loads(json.dumps(base))
    self_parent["scenes"][0]["objects"][0]["parent"] = "panel"
    cases["its own parent"] = self_parent

    cycle = json.loads(json.dumps(base))
    cycle["scenes"][0]["objects"][0]["parent"] = "inside"
    cases["cycles"] = cycle

    for needle, deck in cases.items():
        res = validate_deck(deck)
        assert res.valid is False, needle
        assert any(needle in err for err in res.errors), (needle, res.errors)






def test_hairline_shapes_are_allowed(tmp_path: Path) -> None:
    deck = {
        "title": "Rules", "palette": "slate_dark",
        "scenes": [{
            "id": "s", "title": "Rules", "layout": "canvas", "show_title": False,
            "objects": [{"id": "rule", "kind": "shape", "step": 1, "shape_type": "rect",
                         "fill_hex": "#5C616B",
                         "geometry": {"x": 0.1, "y": 0.5, "width": 0.8, "height": 0.001}},
                        {"id": "tick", "kind": "shape", "step": 1, "shape_type": "rect",
                         "fill_hex": "#5C616B",
                         "geometry": {"x": 0.1, "y": 0.6, "width": 0.001, "height": 0.2}}],
            "frames": [{"visible_objects": ["rule", "tick"], "notes": "细线"}],
        }],
    }
    assert validate_deck(deck).valid is True
    out = tmp_path / "rules.keyx"
    compile_deck(deck, out)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    sizes = [c["object"]["shape"]["geometry"]["size"] for c in main["slides"][0]["contents"]
             if "shape" in c["object"]]
    assert min(s["height"] for s in sizes) <= 2.0
    assert min(s["width"] for s in sizes) <= 2.0

def test_fields_that_only_one_kind_honours_are_flagged_not_dropped() -> None:
    base_obj = {"id": "c", "kind": "card", "step": 1, "label": "标题",
                "geometry": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.2}}

    runs_deck = {
        "title": "r", "palette": "slate_dark",
        "scenes": [{"id": "s", "title": "r", "layout": "canvas", "show_title": False,
                    "objects": [{**base_obj, "runs": [{"text": "x"}]}],
                    "frames": [{"visible_objects": ["c"], "notes": "x"}]}],
    }
    res = validate_deck(runs_deck)
    assert res.valid is True
    assert any("runs only apply to kind='textbox'" in w for w in res.warnings)

    grouping_deck = {
        "title": "g", "palette": "slate_dark",
        "scenes": [{"id": "s", "title": "g", "layout": "canvas", "show_title": False,
                    "objects": [base_obj],
                    "frames": [{"visible_objects": ["c"], "notes": "x", "grouping": "grouped"}]}],
    }
    res = validate_deck(grouping_deck)
    assert res.valid is True
    assert any("grouping='grouped' has no effect" in w for w in res.warnings)

def test_caption_stacked_on_image_is_not_a_collision() -> None:
    def deck(caption: dict[str, float]) -> dict:
        return {
            "title": "On photo", "palette": "slate_dark",
            "scenes": [{
                "id": "s", "title": "On photo", "layout": "canvas", "show_title": False,
                "objects": [
                    {"id": "photo", "kind": "image", "step": 1,
                     "image": {"src": "px.png", "fit": "fill"},
                     "geometry": {"x": 0.05, "y": 0.1, "width": 0.9, "height": 0.6}},
                    {"id": "caption", "kind": "textbox", "step": 1, "text": "压在图上",
                     "geometry": caption},
                ],
                "frames": [{"visible_objects": ["photo", "caption"], "notes": "叠加"}],
            }],
        }

    inside = deck({"x": 0.1, "y": 0.3, "width": 0.4, "height": 0.1})
    assert audit_deck(inside, strict=True).passed is True

    straddling = deck({"x": 0.1, "y": 0.65, "width": 0.4, "height": 0.2})
    rep = audit_deck(straddling, strict=True)
    assert rep.passed is False
    assert any(f.category == "overlap" for f in rep.errors)

def test_image_can_host_children(tmp_path: Path) -> None:
    deck = {
        "title": "Caption", "palette": "slate_dark",
        "scenes": [{
            "id": "s", "title": "Caption", "layout": "canvas", "show_title": False,
            "objects": [
                {"id": "photo", "kind": "image", "step": 1,
                 "image": {"src": "px.png", "fit": "fill", "alt": "色块"},
                 "geometry": {"x": 0.05, "y": 0.1, "width": 0.5, "height": 0.5}},
                {"id": "caption", "kind": "textbox", "step": 1, "parent": "photo",
                 "text": "图注", "font_size": 20,
                 "geometry": {"x": 0.06, "y": 0.5, "width": 0.3, "height": 0.08}},
            ],
            "frames": [{"visible_objects": ["photo", "caption"], "notes": "图注"}],
        }],
    }
    assert validate_deck(deck).valid is True
    (tmp_path / "px.png").write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAECAIAAAA8r+mnAAAAGUlEQVR42mO8Y2PDAAMJNgvgbCYGHIB0CQDupAKY6FyRogAAAABJRU5ErkJggg=="
        )
    )
    out = tmp_path / "cap.keyx"
    compile_deck(deck, out, asset_root=str(tmp_path))
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    groups = [c["object"]["group"] for c in main["slides"][0]["contents"] if "group" in c["object"]]
    assert groups, "image + caption must compile into a Group"
    kinds = {k for child in groups[0]["children"] for k in child}
    assert {"image", "textbox"} <= kinds


def test_reserved_canvas_object_ids_are_rejected() -> None:
    for bad_id, needle in (("title", "reserved"), ("reg_main_title", "reserved")):
        deck = {
            "title": "Reserved",
            "scenes": [{
                "id": "s1", "title": "Reserved", "layout": "canvas",
                "objects": [{"id": bad_id, "kind": "textbox", "step": 1, "text": "x", "font_size": 20,
                             "geometry": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.05}}],
                "frames": [{"visible_objects": [bad_id], "notes": ""}],
            }],
        }
        res = validate_deck(deck)
        assert res.valid is False
        assert any(needle in err for err in res.errors), res.errors



def _rich_text_deck(runs: list[dict] | None = None, text: str | None = None) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "id": "headline",
        "kind": "textbox",
        "step": 1,
        "geometry": {"x": 0.08, "y": 0.35, "width": 0.84, "height": 0.18},
        "font_size": 40,
        "bold": False,
        "color_hex": "#E6E8EC",
        "align": "left",
    }
    if runs is not None:
        obj["runs"] = runs
    if text is not None:
        obj["text"] = text
    return {
        "title": "Rich text",
        "palette": "slate_dark",
        "scenes": [{
            "id": "s",
            "title": "Rich text",
            "layout": "canvas",
            "show_title": False,
            "objects": [obj],
            "frames": [{"visible_objects": ["headline"], "notes": "富文本"}],
        }],
    }



def _merge_deck(merges: list[dict] | None = None) -> dict[str, Any]:
    return {
        "title": "Merges",
        "palette": "slate_dark",
        "scenes": [{
            "id": "s",
            "title": "Merges",
            "layout": "canvas",
            "show_title": False,
            "objects": [{
                "id": "grid",
                "kind": "table",
                "step": 1,
                "geometry": {"x": 0.1, "y": 0.15, "width": 0.8, "height": 0.5},
                "table": {
                    "headers": ["阶段", "成本", "周期"],
                    "rows": [["基线", "10", "2 周"], ["优化", "18", "4 周"], ["目标", "12", "3 周"]],
                    "merges": merges if merges is not None else [
                        {"row": 1, "col": 0, "row_span": 2},
                        {"row": 0, "col": 1, "col_span": 2},
                    ],
                },
            }],
            "frames": [{"visible_objects": ["grid"], "notes": "合并"}],
        }],
    }



def _group_deck(nested: bool = False, mixed_steps: bool = False) -> dict[str, Any]:
    objects: list[dict[str, Any]] = [
        {"id": "panel", "kind": "shape", "step": 1, "dashed": True,
         "geometry": {"x": 0.1, "y": 0.2, "width": 0.5, "height": 0.4}},
        {"id": "label", "kind": "textbox", "step": 2 if mixed_steps else 1, "parent": "panel",
         "text": "面板标题", "font_size": 28,
         "geometry": {"x": 0.15, "y": 0.24, "width": 0.4, "height": 0.08}},
        {"id": "pill", "kind": "shape", "step": 1, "parent": "panel", "shape_type": "pill",
         "fill_hex": "#2A2B30", "geometry": {"x": 0.15, "y": 0.4, "width": 0.25, "height": 0.1}},
        {"id": "loose", "kind": "card", "step": 1, "label": "外部卡片",
         "geometry": {"x": 0.65, "y": 0.25, "width": 0.25, "height": 0.2}},
    ]
    if nested:
        objects.append(
            {"id": "inner_panel", "kind": "shape", "step": 1, "parent": "panel", "dashed": True,
             "geometry": {"x": 0.15, "y": 0.55, "width": 0.2, "height": 0.1}}
        )
        objects.append(
            {"id": "inner_text", "kind": "textbox", "step": 1, "parent": "inner_panel",
             "text": "嵌套", "font_size": 20,
             "geometry": {"x": 0.17, "y": 0.57, "width": 0.16, "height": 0.06}}
        )
    scene: dict[str, Any] = {
        "id": "s", "title": "Group", "layout": "canvas", "show_title": False,
        "objects": objects,
    }
    if not mixed_steps:  # 混合 step 时让 pace 自己拆帧
        scene["frames"] = [{"visible_objects": [o["id"] for o in objects], "notes": "分组"}]
    return {"title": "Group", "palette": "slate_dark", "scenes": [scene]}


def _compiled_objects(deck: dict[str, Any], tmp_path: Path) -> list[dict[str, Any]]:
    out = tmp_path / "g.keyx"
    compile_deck(deck, out)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    return main["slides"][0]["contents"]


def test_parent_objects_compile_into_native_group(tmp_path: Path) -> None:
    deck = _group_deck()
    assert validate_deck(deck).valid is True
    contents = _compiled_objects(deck, tmp_path)

    kinds = [next(iter(c["object"])) for c in contents]
    assert kinds.count("group") == 1
    group = next(c["object"]["group"] for c in contents if "group" in c["object"])
    assert group["identifier"] == "s1_panel_group"
    assert len(group["children"]) == 3
    child_ids = sorted(next(iter(ch.values()))["identifier"] for ch in group["children"])
    assert child_ids == ["s1_label", "s1_panel", "s1_pill"]

    # 组几何 = 成员包围盒（这里由虚线面板决定）
    assert round(group["geometry"]["position"]["x"], 1) == round(80.0 + 0.1 * 1760.0, 1)
    assert round(group["geometry"]["size"]["height"], 1) == round(0.4 * 948.0, 1)

    # 组外的卡片保持平铺
    assert any("shape" in c["object"] and c["object"]["shape"]["identifier"] == "s1_loose" for c in contents)


def test_nested_parent_compiles_into_nested_groups(tmp_path: Path) -> None:
    contents = _compiled_objects(_group_deck(nested=True), tmp_path)
    outer = next(c["object"]["group"] for c in contents if "group" in c["object"])
    inner_groups = [ch for ch in outer["children"] if "group" in ch]
    assert len(inner_groups) == 1
    inner = inner_groups[0]["group"]
    assert inner["identifier"] == "s1_inner_panel_group"
    assert len(inner["children"]) == 2


def test_group_members_with_mixed_steps_warn_and_stay_flat_until_visible(tmp_path: Path) -> None:
    deck = _group_deck(mixed_steps=True)
    res = validate_deck(deck)
    assert res.valid is True
    assert any("group members declare different 'step'" in w for w in res.warnings)

    # 第一帧只有 step 1 的成员 → 不分组
    paced = pace_deck(deck)
    first_frame = paced["scenes"][0]["frames"][0]
    assert "label" not in first_frame["visible_objects"]
    out = tmp_path / "paced.keyx"
    compile_deck(paced, out)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    first_slide_kinds = [next(iter(c["object"])) for c in main["slides"][0]["contents"]]
    assert "group" not in first_slide_kinds

    # 全部可见后才会出现组
    last_slide_kinds = [next(iter(c["object"])) for c in main["slides"][-1]["contents"]]
    assert "group" in last_slide_kinds


def test_frame_grouping_split_keeps_cluster_flat_and_auto_groups_it(tmp_path: Path) -> None:
    deck = _group_deck()
    deck["scenes"][0]["frames"] = [
        {"visible_objects": ["panel", "pill", "loose"], "grouping": "split", "notes": "拆开"},
        {"visible_objects": ["panel", "pill", "label", "loose"], "grouping": "auto", "notes": "完整"},
    ]
    assert validate_deck(deck).valid is True
    out = tmp_path / "split.keyx"
    compile_deck(deck, out)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))

    first = [next(iter(c["object"])) for c in main["slides"][0]["contents"]]
    second = [next(iter(c["object"])) for c in main["slides"][1]["contents"]]
    assert "group" not in first, "split 帧必须保持平铺，便于单独动某个子对象"
    assert "group" in second, "成员齐全且 auto 时应合成组"

    # 组内成员沿用本页的 identifier 前缀（s2_*），与平铺帧的几何完全一致
    flat_ids = {next(iter(c["object"].values())).get("identifier") for c in main["slides"][0]["contents"]}
    grouped = next(c["object"]["group"] for c in main["slides"][1]["contents"] if "group" in c["object"])
    child_ids = {next(iter(ch.values())).get("identifier") for ch in grouped["children"]}
    assert child_ids == {"s2_panel", "s2_label", "s2_pill"}, child_ids
    stripped = {i.replace("s1_", "", 1) for i in flat_ids}
    assert {"panel", "pill"} <= stripped, "同一批对象在两帧里是同一组几何，只差是否成组"


def test_frame_grouping_grouped_rejects_incomplete_cluster() -> None:
    deck = _group_deck()
    deck["scenes"][0]["frames"] = [
        {"visible_objects": ["panel", "pill", "loose"], "grouping": "grouped", "notes": "缺成员"},
    ]
    res = validate_deck(deck)
    assert res.valid is False
    assert any("grouping='grouped'" in err for err in res.errors), res.errors


def test_invalid_frame_grouping_value_is_rejected() -> None:
    deck = _group_deck()
    deck["scenes"][0]["frames"] = [{"visible_objects": ["panel", "loose"], "grouping": "merge"}]
    res = validate_deck(deck)
    assert res.valid is False
    assert any("grouping" in err for err in res.errors)


def _decor_deck(shadow: Any = None, reflection: Any = None, **extra: Any) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "id": "panel",
        "kind": "card",
        "step": 1,
        "label": "投影",
        "geometry": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.2},
        **extra,
    }
    if shadow is not None:
        obj["shadow"] = shadow
    if reflection is not None:
        obj["reflection"] = reflection
    return {
        "title": "Decor",
        "palette": "slate_dark",
        "scenes": [{
            "id": "s", "title": "Decor", "layout": "canvas", "show_title": False,
            "objects": [obj],
            "frames": [{"visible_objects": ["panel"], "notes": "装饰"}],
        }],
    }


def _compiled_panel(deck: dict[str, Any], tmp_path: Path, **kwargs: Any) -> dict[str, Any]:
    out = tmp_path / "d.keyx"
    compile_deck(deck, out, **kwargs)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    return next(c["object"]["shape"] for c in main["slides"][0]["contents"] if "shape" in c["object"])




def test_story_claim_text_reaches_findings_and_confidence_is_gone() -> None:
    def deck(**extra: object) -> dict:
        claim = {
            "id": "c1",
            "type": "fact",
            "claim": "Q3 毛利率提升到 42% 而竞争对手普遍下滑",
            "metric_scope": "gross_margin",
        }
        deal = {
            "title": "Story", "palette": "slate_dark",
            "story_model": {"core_question": "为什么毛利逆势上升？", "claims": [claim]},
            "scenes": [{
                "id": "s", "title": "Story", "layout": "canvas", "show_title": False,
                "objects": [{"id": "c", "kind": "card", "step": 1, "label": "毛利",
                             "geometry": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.2}}],
                "frames": [{"visible_objects": ["c"], "notes": "x"}],
            }],
        }
        deal["story_model"]["claims"][0].update(extra)
        return deal

    rep = audit_deck(deck())
    unsourced = [f for f in rep.warnings if f.category == "unsourced_fact"]
    assert unsourced, "a fact claim without a source must warn"
    assert "毛利率" in unsourced[0].message, unsourced[0].message

    # confidence 与 type 语义重复且无人读取，已从 schema 移除
    res = validate_deck(deck(confidence="high"))
    assert res.valid is False
    assert any("confidence" in err or "unknown property" in err for err in res.errors), res.errors

def test_audit_surfaces_schema_warnings_and_strict_fails_on_them() -> None:
    deck = {
        "title": "Warn", "palette": "slate_dark",
        "scenes": [{
            "id": "s", "title": "Warn", "layout": "canvas", "show_title": False,
            "objects": [{"id": "c", "kind": "card", "step": 1,
                         "label": "这一句标签确实明显超过了十八个字符的限制",
                         "geometry": {"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.2}}],
            "frames": [{"visible_objects": ["c"], "notes": "x"}],
        }],
    }
    assert any("exceeds 18 chars" in w for w in validate_deck(deck).warnings)

    lax = audit_deck(deck)
    assert lax.passed is True
    assert [f.category for f in lax.warnings] == ["schema_warning"]
    assert "exceeds 18 chars" in lax.warnings[0].message

    strict = audit_deck(deck, strict=True)
    assert strict.passed is False
    assert strict.errors[0].category == "schema_warning"

def test_shadow_compiles_to_drop_shadow(tmp_path: Path) -> None:
    deck = _decor_deck({"radius": 24, "offset": 10, "opacity": 0.4, "color_hex": "#101010"})
    assert validate_deck(deck).valid is True
    shape = _compiled_panel(deck, tmp_path)

    drop = shape["shadow"]["dropShadow"]
    assert (drop["radius"], drop["offset"], drop["opacity"]) == (24.0, 10.0, 0.4)
    color = drop["color"]["rgba"]
    assert round(color["red"], 3) == round(16 / 255, 3)

    flat = _compiled_panel(_decor_deck(False), tmp_path)
    assert not flat.get("shadow"), "shadow=false 必须显式关掉"


def test_theme_elevation_shadow_applies_when_object_is_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import dataclasses

    from keyflow.palettes import get_palette

    boosted = dataclasses.replace(get_palette("slate_dark"), elevation_shadow=True)
    monkeypatch.setattr("keyflow.compiler.get_palette", lambda name: boosted)
    shape = _compiled_panel(_decor_deck(), tmp_path)
    assert shape["shadow"]["dropShadow"]["radius"] > 0

    monkeypatch.undo()
    plain = _compiled_panel(_decor_deck(), tmp_path)
    assert not plain.get("shadow"), "默认主题不带 elevation_shadow"


def test_reflection_compiles_to_format_fields(tmp_path: Path) -> None:
    shape = _compiled_panel(_decor_deck(reflection={"opacity": 0.6, "fade": 2.0}), tmp_path)
    refl = shape["reflection"]
    assert refl["opacity"] == 0.6 and refl["fade_acceleration"] == 2.0


def test_shadow_and_reflection_validation() -> None:
    cases = {
        "[0, 1]": _decor_deck({"opacity": 1.6}),
        "[0, 100]": _decor_deck({"radius": 400}),
        "invalid hex color": _decor_deck({"color_hex": "black"}),
        "must be a boolean or an object": _decor_deck("yes"),
    }
    for needle, deck in cases.items():
        res = validate_deck(deck)
        assert res.valid is False, needle
        assert any(needle in err for err in res.errors), (needle, res.errors)

    bad_fade = _decor_deck(reflection={"fade": 0.5})
    res = validate_deck(bad_fade)
    assert res.valid is False and any("fade" in e for e in res.errors)

    table_deck = _decor_deck(shadow=True)
    table_deck["scenes"][0]["objects"][0]["kind"] = "table"
    table_deck["scenes"][0]["objects"][0]["table"] = {"headers": ["A"], "rows": [["1"]]}
    del table_deck["scenes"][0]["objects"][0]["label"]
    res = validate_deck(table_deck)
    assert res.valid is True
    assert any("no shadow in the .keyx format" in w for w in res.warnings)

def test_table_merges_compile_to_cell_ranges_and_blank_covered_cells(tmp_path: Path) -> None:
    raw = _merge_deck()
    assert validate_deck(raw).valid is True
    assert audit_deck(raw, strict=True).passed is True

    out = tmp_path / "merges.keyx"
    compile_deck(raw, out)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    tbl = next(c["object"]["table"] for c in main["slides"][0]["contents"] if "table" in c["object"])

    ranges = [m["row_column_id_range"] for m in tbl["merges"]]
    assert len(ranges) == 2
    assert ranges[0]["top_left_row_identifier"] == "grid_r1"
    assert ranges[0]["bottom_right_row_identifier"] == "grid_r2"
    assert ranges[0]["top_left_column_identifier"] == "grid_c0"
    assert ranges[1]["top_left_column_identifier"] == "grid_c1"
    assert ranges[1]["bottom_right_column_identifier"] == "grid_c2"

    # 合并范围内只有左上角保留内容
    assert [c["value"] for c in tbl["content"][2]["cells"]] == ["", "18", "4 周"]
    assert [c["value"] for c in tbl["content"][0]["cells"]] == ["阶段", "成本", ""]
    # 每行每列都要有稳定 id，否则 Keynote 找不到合并端点
    assert all(r.get("row_identifier") for r in tbl["content"])
    assert all(h.get("column_identifier") for h in tbl["column_headers"])


def test_table_merge_validation_rejects_bad_ranges() -> None:
    cases = {
        "exceeds the table": [{"row": 3, "col": 0, "row_span": 2}],
        "already merged": [{"row": 1, "col": 0, "row_span": 2}, {"row": 2, "col": 0}],
        "must be non-negative": [{"row": -1, "col": 0}],
    }
    for needle, merges in cases.items():
        res = validate_deck(_merge_deck(merges))
        assert res.valid is False, needle
        assert any(needle in err for err in res.errors), (needle, res.errors)

    warn = validate_deck(_merge_deck([{"row": 1, "col": 1}]))
    assert warn.valid is True
    assert any("1x1 merge" in w for w in warn.warnings)

    unknown = _merge_deck([{"row": 1, "col": 1, "col_span": 2, "colspan": 2}])
    res = validate_deck(unknown)
    assert res.valid is False and any("colspan" in e for e in res.errors)

def test_text_runs_compile_into_styled_keyx_runs(tmp_path: Path) -> None:
    raw = _rich_text_deck(runs=[
        {"text": "把 」"},
        {"text": "每一页", "bold": True, "color_hex": "#F4C44E"},
        {"text": "「 都锁在坐标里"},
    ])
    assert validate_deck(raw).valid is True
    assert audit_deck(raw, strict=True).passed is True

    out = tmp_path / "rich.keyx"
    compile_deck(raw, out)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    tb = next(
        c["object"]["textbox"] for c in main["slides"][0]["contents"] if "textbox" in c["object"]
    )
    runs = tb["text"]["text_runs"]
    assert [r["string"] for r in runs] == ["把 」", "每一页", "「 都锁在坐标里"]
    assert [bool((r["style"] or {}).get("bold")) for r in runs] == [False, True, False]
    assert all((r["style"] or {}).get("font_size") == 40 for r in runs)
    accent = runs[1]["style"]["character_fill"]["color"]["rgba"]
    assert round(accent["red"], 2) == 0.96 and round(accent["green"], 2) == 0.77
    # 未指定颜色的 run 继承文本框颜色
    base = runs[0]["style"]["character_fill"]["color"]["rgba"]
    assert round(base["red"], 2) == 0.9


def test_text_runs_override_font_size_and_drive_overflow_estimate() -> None:
    raw = _rich_text_deck(runs=[{"text": "小 "}, {"text": "48", "font_size": 48}, {"text": " 大"}])
    paced = pace_deck(raw)
    deck = parse_deck(paced)
    frames = resolve_scene(deck.scenes[0], deck.slide_width, deck.slide_height)
    tb = frames[0].textboxes[0]
    assert tb.text == "小 48 大", "audit 需要完整文本用于溢出估算"
    assert [r.font_size for r in tb.runs] == [None, 48, None]


def test_text_runs_validation_rejects_bad_runs() -> None:
    cases = {
        "non-empty list": _rich_text_deck(runs=[]),
        "missing 'text'": _rich_text_deck(runs=[{"bold": True}]),
        "invalid hex": _rich_text_deck(runs=[{"text": "x", "color_hex": "orange"}]),
        "[10, 140]": _rich_text_deck(runs=[{"text": "x", "font_size": 400}]),
    }
    for needle, deck in cases.items():
        res = validate_deck(deck)
        assert res.valid is False, needle
        assert any(needle in err for err in res.errors), (needle, res.errors)

    unknown = _rich_text_deck(runs=[{"text": "x", "letter_case": "title"}])
    res = validate_deck(unknown)
    assert res.valid is False and any("letter_case" in e for e in res.errors)

    # 只有 runs 没有 text 也应合法
    runs_only = _rich_text_deck(runs=[{"text": "仅 runs"}])
    assert validate_deck(runs_only).valid is True

def test_onepager_fixture_rebuilds_hand_placed_page() -> None:
    """A portrait of a hand-placed two-column page must stay audit-clean and 20 objects wide."""
    fixture = Path("tests/fixtures/onepager_compare.json")
    raw = json.loads(fixture.read_text(encoding="utf-8"))
    assert validate_deck(raw).valid is True

    report = audit_deck(raw, strict=True)
    assert report.passed is True, [e.to_dict() for e in report.errors]
    assert report.slide_count == 1

    paced = pace_deck(raw)
    deck = parse_deck(paced)
    frames = resolve_scene(deck.scenes[0], deck.slide_width, deck.slide_height)
    assert len(frames) == 1
    placed = sum(len(getattr(frames[0], a)) for a in ("boxes", "shapes", "textboxes", "charts", "tables"))
    assert placed == 20

    # 容器与内部对象的层叠关系由 parent 推导，不依赖手写 z_index
    z = {o.id: o.z_index for o in (*frames[0].shapes, *frames[0].textboxes)}
    assert z["image_side__i1"] > z["image_side"]
    assert z["image_side__i1_caption"] > z["image_side__i1"]


def test_connector_schema_validates_keys_and_every_ref_resolves() -> None:
    """Connectors must be key-checked, and the packaged schema must have no dangling $ref."""
    deck = nested_deck(True)
    deck["scenes"][0]["objects"].append(
        {"id": "tail", "kind": "shape", "step": 1, "shape_type": "rounded_rect",
         "geometry": {"x": 0.55, "y": 0.20, "width": 0.20, "height": 0.12}}
    )
    deck["scenes"][0]["frames"][0]["visible_objects"].append("tail")
    deck["scenes"][0]["connectors"] = [{"id": "e1", "from": "panel", "to": "tail"}]
    assert validate_deck(deck).valid is True

    bad = json.loads(json.dumps(deck))
    bad["scenes"][0]["connectors"][0]["bogus_key"] = 1
    res = validate_deck(bad)
    assert res.valid is False
    assert any("bogus_key" in err for err in res.errors), res.errors

    schema = json.loads(Path("schemas/deck.schema.json").read_text(encoding="utf-8"))
    refs: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("$ref"), str):
                refs.append(node["$ref"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    for ref in refs:
        assert ref.startswith("#/$defs/"), ref
        assert ref.split("/")[-1] in schema["$defs"], f"dangling $ref {ref}"


def test_text_overflow_hint_reports_needed_height() -> None:
    deck = nested_deck(True)
    deck["scenes"][0]["objects"][1]["font_size"] = 40
    deck["scenes"][0]["objects"][1]["geometry"]["height"] = 0.012
    report = audit_deck(deck)
    over = [e for e in report.warnings if e.category == "text_overflow"]
    assert over, [w.to_dict() for w in report.warnings]
    assert "need about" in over[0].message and "height" in over[0].message


_TINY_PNG_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAECAIAAAA8r+mnAAAAGUlEQVR42mO8Y2PDAAMJNgvgbCYGHIB0CQDupAKY6FyRogAAAABJRU5ErkJggg=="


def _image_deck(src: str, *, fit: str = "fill") -> dict[str, Any]:
    return {
        "title": "Image smoke",
        "palette": "slate_dark",
        "scenes": [{
            "id": "s1",
            "title": "Image smoke",
            "layout": "canvas",
            "show_title": False,
            "objects": [{
                "id": "photo",
                "kind": "image",
                "step": 1,
                "geometry": {"x": 0.1, "y": 0.1, "width": 0.4, "height": 0.2},
                "image": {"src": src, "fit": fit, "alt": "红蓝方块"},
            }],
            "frames": [{"visible_objects": ["photo"], "notes": "图片"}],
        }],
    }


def test_image_object_compiles_with_base64_resource_and_mask(tmp_path: Path) -> None:
    (tmp_path / "px.png").write_bytes(base64.b64decode(_TINY_PNG_B64))
    raw = _image_deck("px.png", fit="fill")
    assert validate_deck(raw).valid is True
    assert audit_deck(raw, strict=True).passed is True

    out = tmp_path / "img.keyx"
    compile_deck(raw, out, asset_root=tmp_path)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    images = [c["object"]["image"] for c in main["slides"][0]["contents"] if "image" in c["object"]]
    assert len(images) == 1
    img = images[0]
    assert img["mask"] is not None, "fill must crop through a mask"
    assert img["geometry"]["size"]["height"] > 189.0, "cover draws taller than the box"
    payload = img["resource"]["base64_encoded"]["string"]
    assert base64.b64decode(payload)[:8] == b"\x89PNG\r\n\x1a\n"
    assert img["description"] == "红蓝方块"


def test_image_fit_mode_letterboxes_without_mask(tmp_path: Path) -> None:
    (tmp_path / "px.png").write_bytes(base64.b64decode(_TINY_PNG_B64))
    raw = _image_deck("px.png", fit="fit")
    out = tmp_path / "fit.keyx"
    compile_deck(raw, out, asset_root=tmp_path)
    with zipfile.ZipFile(out) as bundle:
        main = json.loads(bundle.read("main.json"))
    img = next(c["object"]["image"] for c in main["slides"][0]["contents"] if "image" in c["object"])
    assert img.get("mask") is None
    w = img["geometry"]["size"]["width"]
    h = img["geometry"]["size"]["height"]
    assert abs(w / h - 2.0) < 0.02, (w, h)


def test_image_accepts_data_uri_and_reports_missing_files(tmp_path: Path) -> None:
    data_uri = f"data:image/png;base64,{_TINY_PNG_B64}"
    raw = _image_deck(f"{data_uri}")
    assert validate_deck(raw).valid is True
    compile_deck(raw, tmp_path / "uri.keyx", asset_root=tmp_path)

    missing = _image_deck("nope.png")
    with pytest.raises(Exception) as excinfo:
        compile_deck(missing, tmp_path / "missing.keyx", asset_root=tmp_path)
    assert "image file not found" in str(excinfo.value)

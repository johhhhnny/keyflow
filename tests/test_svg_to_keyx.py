"""Tests for skills/keyflow svg2keyx converter."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from creator_studio_doc_format.core import KeyxDocument, LineEnd

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from svg2keyx import ConvertContext, convert_deck, convert_page  # noqa: E402
from svg2keyx.fonts import baseline_k, measure_run_width, resolve_font  # noqa: E402
from svg2keyx.svgpath import normalize, tokenize  # noqa: E402
from svg2keyx.transforms import multiply, parse_transform  # noqa: E402

# 1x1 transparent PNG
_TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


def test_svgpath_compact_tokens_and_arc():
    toks = tokenize("M10-20L30.5.5-5e1+2Z")
    assert toks == ["M", 10.0, -20.0, "L", 30.5, 0.5, -50.0, 2.0, "Z"]

    nd, bbox = normalize("M 0 0 Q 50 100 100 0")
    assert nd.startswith("M 0.00 0.00 C ")
    assert bbox[0] == pytest.approx(0.0, abs=0.1)
    assert bbox[2] == pytest.approx(100.0, abs=0.1)
    assert bbox[3] == pytest.approx(50.0, abs=0.1)

    m = multiply(parse_transform("translate(100, 50)"), parse_transform("scale(2)"))
    nd2, bbox2 = normalize("M 0 0 L 10 20", m)
    assert nd2 == "M 100.00 50.00 L 120.00 90.00"
    assert bbox2 == (100.0, 50.0, 120.0, 90.0)


def test_tspan_inheritance_and_multiline_split(tmp_path: Path):
    svg = tmp_path / "01_text.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <text x="100" y="120" font-size="24" fill="#FFFFFF">Line1 <tspan font-weight="bold">BoldPart</tspan>
    <tspan x="100" dy="36">Line2</tspan>
  </text>
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    _, _, contents, _ = convert_page(ctx, svg, 1)
    assert len(contents) == 2

    tb1 = contents[0].object.textbox
    tb2 = contents[1].object.textbox
    assert tb1 is not None and tb2 is not None
    # Inherited white fill on tspan without explicit fill
    run_bold = tb1.text.paragraphs[0].contents[1].run
    assert run_bold.style.bold.get() is True
    rgba = run_bold.style.character_fill.get().color.rgba
    assert rgba.red == pytest.approx(1.0)
    assert rgba.green == pytest.approx(1.0)
    assert rgba.blue == pytest.approx(1.0)
    # Second line shifted down by 36
    assert tb2.geometry.position.y > tb1.geometry.position.y + 30.0


def test_use_expansion_and_clippath_image(tmp_path: Path):
    img_path = tmp_path / "dot.png"
    img_path.write_bytes(base64.b64decode(_TINY_PNG_B64))

    svg = tmp_path / "01_use_clip.svg"
    svg.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <defs>
    <g id="badge">
      <rect x="0" y="0" width="40" height="20" rx="4" fill="#2563EB"/>
    </g>
    <clipPath id="avatar-clip">
      <circle cx="200" cy="200" r="50"/>
    </clipPath>
  </defs>
  <use href="#badge" x="50" y="60"/>
  <image href="dot.png" x="150" y="150" width="100" height="100" clip-path="url(#avatar-clip)"/>
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    _, _, contents, _ = convert_page(ctx, svg, 1)
    assert len(contents) == 2

    badge = contents[0].object.shape
    assert badge is not None
    assert badge.geometry.position.x == pytest.approx(50.0)
    assert badge.geometry.position.y == pytest.approx(60.0)

    clipped = contents[1].object.shape
    assert clipped is not None
    assert clipped.fill.image is not None
    assert clipped.geometry.position.x == pytest.approx(150.0, abs=0.2)
    assert clipped.geometry.size.width == pytest.approx(100.0, abs=0.2)


def test_full_project_with_notes_and_native_chart_table(tmp_path: Path):
    proj = tmp_path / "demo_proj"
    svg_dir = proj / "svg_output"
    notes_dir = proj / "notes"
    svg_dir.mkdir(parents=True)
    notes_dir.mkdir(parents=True)

    table_json = json.dumps(
        {
            "schema": "ppt-master.semantic-table.v2",
            "x": 80,
            "y": 140,
            "width": 500,
            "height": 220,
            "columns": ["Quarter", "Revenue"],
            "rows": [["Q1", "120M"], ["Q2", "150M"]],
        }
    )
    chart_json = json.dumps(
        {
            "x": 640,
            "y": 140,
            "width": 540,
            "height": 320,
            "type": "column",
            "title": "Growth",
            "categories": ["Q1", "Q2"],
            "series": [{"name": "ARR", "values": [120, 150]}],
        }
    )

    (svg_dir / "01_cover.svg").write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <rect id="bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#0F172A"/>
  <g transform="translate(100, 200)">
    <text x="0" y="0" font-size="48" font-weight="bold" fill="#FFFFFF">KeyFlow Demo</text>
  </g>
</svg>""",
        encoding="utf-8",
    )
    (svg_dir / "02_data.svg").write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <rect id="bg2" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF"/>
  <g id="tbl1" data-pptx-replace-with="table">
    <metadata type="application/json">{table_json}</metadata>
    <rect x="80" y="140" width="500" height="220" fill="#EEEEEE"/>
  </g>
  <g id="cht1" data-pptx-replace-with="chart">
    <metadata type="application/json">{chart_json}</metadata>
    <rect x="640" y="140" width="540" height="320" fill="#EEEEEE"/>
  </g>
</svg>""",
        encoding="utf-8",
    )

    (notes_dir / "01_cover.md").write_text("# Slide 1\n\nWelcome to KeyFlow.", encoding="utf-8")
    (notes_dir / "slide02.md").write_text("## Data Slide\n\nHere is the table and chart.", encoding="utf-8")

    out_keyx = proj / "exports" / "out.keyx"
    slides_n, objs_n = convert_deck(proj, out_keyx)
    assert slides_n == 2
    assert objs_n == 4
    assert out_keyx.is_file()

    # Verify zip structure & serialized main.json
    with zipfile.ZipFile(out_keyx, "r") as zf:
        assert "main.json" in zf.namelist()
        main_data = json.loads(zf.read("main.json").decode("utf-8"))
    slides = main_data["slides"]
    assert len(slides) == 2
    assert slides[0]["note"]["paragraphs"][0]["contents"][0]["run"]["string"] == "Welcome to KeyFlow."
    assert slides[1]["note"]["paragraphs"][0]["contents"][0]["run"]["string"] == "Here is the table and chart."
    assert "table" in slides[1]["contents"][0]["object"]
    assert "shape" in slides[1]["contents"][1]["object"]
    assert "chart" in slides[1]["contents"][2]["object"]


def test_cli_invocation(tmp_path: Path):
    svg = tmp_path / "single.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">'
        '<rect x="10" y="10" width="100" height="50" fill="#FF0000"/>'
        "</svg>",
        encoding="utf-8",
    )
    out = tmp_path / "single.keyx"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(svg), "-o", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "slides=1 objects=1" in proc.stdout
    assert out.is_file()


def test_dynamic_font_resolution_and_metrics():
    # CSS font-stack & semantic fallback
    assert resolve_font("PingFang SC, Arial, sans-serif", text="中文") == "PingFang SC"
    assert resolve_font("JetBrains Mono, monospace", text="code") in ("Menlo", "Courier New")
    assert resolve_font("Unknown Serif, serif", text="Hello") in ("Times New Roman", "PingFang SC")

    # Dynamic baseline_k and HarfBuzz width measurement on real system fonts
    k_menlo = baseline_k("Menlo", False, "hello")
    assert 0.7 < k_menlo < 1.3
    w_narrow = measure_run_width("iiii", "Arial", False, 24.0)
    w_wide = measure_run_width("WWWW", "Arial", False, 24.0)
    assert w_wide > w_narrow * 2.0


def test_chart_fidelity_fallback_and_native_override(tmp_path: Path):
    chart_json_auto = json.dumps(
        {
            "x": 100,
            "y": 100,
            "width": 400,
            "height": 240,
            "type": "column",
            "categories": ["A", "B"],
            "series": [{"name": "S", "values": [10, 20], "point_colors": ["#2563EB", "#0EA5E9"]}],
            "data_labels": True,
        }
    )
    chart_json_forced = json.dumps(
        {
            "x": 100,
            "y": 100,
            "width": 400,
            "height": 240,
            "type": "column",
            "keyx_mode": "native",
            "categories": ["A", "B"],
            "series": [{"name": "S", "values": [10, 20], "point_colors": ["#2563EB", "#0EA5E9"]}],
            "data_labels": True,
        }
    )

    svg_auto = tmp_path / "auto.svg"
    svg_auto.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <g data-pptx-replace-with="chart">
    <metadata type="application/json">{chart_json_auto}</metadata>
    <rect x="100" y="100" width="400" height="240" rx="8" fill="#F8FAFC"/>
    <rect x="140" y="160" width="40" height="120" rx="4" fill="#2563EB"/>
    <rect x="240" y="120" width="40" height="160" rx="4" fill="#0EA5E9"/>
  </g>
</svg>""",
        encoding="utf-8",
    )
    _, _, objs_auto, _ = convert_page(ConvertContext(), svg_auto, 1)
    assert all(o.object.chart is None for o in objs_auto)
    assert len(objs_auto) == 3  # bg rect + 2 rounded bars as vector shapes

    svg_forced = tmp_path / "forced.svg"
    svg_forced.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <g data-pptx-replace-with="chart">
    <metadata type="application/json">{chart_json_forced}</metadata>
    <rect x="100" y="100" width="400" height="240" rx="8" fill="#F8FAFC"/>
    <rect x="140" y="160" width="40" height="120" rx="4" fill="#2563EB"/>
  </g>
</svg>""",
        encoding="utf-8",
    )
    _, _, objs_forced, _ = convert_page(ConvertContext(), svg_forced, 1)
    assert any(o.object.chart is not None for o in objs_forced)


def test_version_is_consistent():
    """版本号在四处声明，必须一致；否则升级时总有一处漏改。"""
    import re
    import tomllib

    from svg2keyx import __version__

    root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == __version__

    readme = (root / "README.md").read_text(encoding="utf-8")
    assert f"keyflow {__version__}" in readme, "README 的版本示例要跟着走"

    skill = (root / "skills" / "keyflow" / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"^version:\s*(\S+)", skill, re.M)
    assert m and m.group(1) == __version__


def test_conversion_report_records_dropped_and_degraded(tmp_path: Path):
    svg = tmp_path / "01_mixed.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <style>.title { fill: red; }</style>
  <defs><mask id="m"><rect x="0" y="0" width="10" height="10"/></mask></defs>
  <mask id="m2"><rect x="0" y="0" width="10" height="10"/></mask>
  <text x="80" y="100" font-size="24" font-style="italic">斜体标题</text>
  <image href="missing.png" x="80" y="160" width="100" height="100"/>
  <image href="https://example.com/a.png" x="80" y="300" width="100" height="100"/>
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    convert_page(ctx, svg, 1)
    kinds = {i.kind for i in ctx.issues}
    assert "unsupported-css" in kinds
    assert "unsupported-element" in kinds
    assert "unsupported-text-style" in kinds
    assert "missing-image" in kinds
    assert "unsupported-image" in kinds
    assert all(i.slide == 1 for i in ctx.issues)
    # 同一问题不重复刷屏
    assert len(ctx.issues) == len({(i.slide, i.kind, i.detail) for i in ctx.issues})


def test_cli_strict_and_report(tmp_path: Path):
    svg = tmp_path / "01_warn.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">'
        '<text x="80" y="100" font-size="24" font-style="italic">Hi</text>'
        "</svg>",
        encoding="utf-8",
    )
    out = tmp_path / "out.keyx"
    report = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(svg), "-o", str(out),
         "--strict", "--report", str(report)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "warnings=1" in proc.stdout
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["slides"] == 1
    assert data["warnings"][0]["kind"] == "unsupported-text-style"
    assert data["warnings"][0]["slide"] == 1


def _deck_with_image(tmp_path: Path, href: str) -> Path:
    proj = tmp_path / "proj"
    proj.mkdir(exist_ok=True)
    (proj / "01_img.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">'
        f'<image href="{href}" x="80" y="80" width="100" height="100"/>'
        "</svg>",
        encoding="utf-8",
    )
    return proj


def test_image_outside_project_is_rejected_and_reported(tmp_path: Path):
    outside = tmp_path / "secret.png"
    outside.write_bytes(base64.b64decode(_TINY_PNG_B64))
    proj = _deck_with_image(tmp_path, "../secret.png")

    ctx = ConvertContext()
    convert_deck(proj, tmp_path / "out.keyx", ctx=ctx)
    assert ctx.resources == {}
    assert [i.kind for i in ctx.issues] == ["image-outside-project"]
    assert ctx.issues[0].slide == 1

    # 绝对路径指向项目外同样拒绝；项目内符号链接指向项目外也拒绝（realpath 展开）
    proj_abs = _deck_with_image(tmp_path, str(outside))
    ctx_abs = ConvertContext()
    convert_deck(proj_abs, tmp_path / "out2.keyx", ctx=ctx_abs)
    assert ctx_abs.resources == {}
    assert [i.kind for i in ctx_abs.issues] == ["image-outside-project"]

    (proj / "link.png").symlink_to(outside)
    proj_link = _deck_with_image(tmp_path, "link.png")
    ctx_link = ConvertContext()
    convert_deck(proj_link, tmp_path / "out3.keyx", ctx=ctx_link)
    assert ctx_link.resources == {}
    assert [i.kind for i in ctx_link.issues] == ["image-outside-project"]


def test_allow_external_images_embeds_outside_image(tmp_path: Path):
    outside = tmp_path / "shared.png"
    outside.write_bytes(base64.b64decode(_TINY_PNG_B64))
    proj = _deck_with_image(tmp_path, "../shared.png")

    ctx = ConvertContext()
    convert_deck(proj, tmp_path / "out.keyx", allow_external_images=True, ctx=ctx)
    assert len(ctx.resources) == 1
    assert ctx.issues == []

    # CLI 选项同样放行，且默认拒绝时 --strict 退出码非零
    out = tmp_path / "cli.keyx"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(proj), "-o", str(out), "--strict"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "warnings=1" in proc.stdout
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(proj), "-o", str(out),
         "--allow-external-images", "--strict"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "warnings=0" in proc.stdout


def test_svg_with_entity_declaration_is_rejected(tmp_path: Path):
    svg = tmp_path / "evil.svg"
    svg.write_text(
        """<?xml version="1.0"?>
<!DOCTYPE svg [ <!ENTITY lol "lollollollollollollollollollol"> ]>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <text x="80" y="100" font-size="24">&lol;</text>
</svg>""",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="ENTITY"):
        convert_page(ConvertContext(), svg, 1)

    # CLI 给人话报错、退出码 2，而不是抛 traceback
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(svg), "-o", str(tmp_path / "x.keyx")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "ENTITY" in proc.stderr
    assert "Traceback" not in proc.stderr


def _runs_of(contents):
    return [
        c.run
        for tb in contents
        if tb.object.textbox is not None
        for p in tb.object.textbox.text.paragraphs
        for c in p.contents
    ]


def test_nested_tspan_run_style_wins_over_outer_defaults(tmp_path: Path):
    # ppt-master canonical authoring: real style on the innermost tspan,
    # outer <text> carries 20px near-black defaults.
    svg = tmp_path / "01_cover.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" font-family="Arial, Microsoft YaHei">
  <rect width="1280" height="720" fill="#14213D"/>
  <g id="cover-copy">
    <text x="72" y="250" font-size="20" fill="#1A1917"><tspan x="72" dy="0"><tspan fill="#FFFFFF" font-weight="bold" font-size="64">SVG 直转原生 Keynote</tspan></tspan></text>
  </g>
</svg>""",
        encoding="utf-8",
    )
    _, _, contents, _ = convert_page(ConvertContext(), svg, 1)
    runs = _runs_of(contents)
    assert len(runs) == 1
    run = runs[0]
    assert run.string == "SVG 直转原生 Keynote"
    assert run.style.font_size.get() == pytest.approx(64.0)
    assert run.style.bold.get() is True
    rgba = run.style.character_fill.get().color.rgba
    assert (rgba.red, rgba.green, rgba.blue) == (pytest.approx(1.0),) * 3
    # Textbox is sized from the real 64px run, not the 20px outer default,
    # so the title is not squeezed into wrapping.
    tb = contents[-1].object.textbox
    assert tb.geometry.size.height > 64.0
    assert tb.geometry.size.width > 500.0


def test_mixed_runs_on_one_line_keep_own_styles(tmp_path: Path):
    svg = tmp_path / "01_mixed.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <text x="72" y="200" font-size="20" fill="#1A1917"><tspan x="72" dy="0"><tspan fill="#F59E0B" font-weight="bold" font-size="40">KEY</tspan><tspan fill="#FFFFFF" font-size="24">FLOW</tspan></tspan><tspan fill="#5B6472" font-size="18"> tail</tspan></text>
</svg>""",
        encoding="utf-8",
    )
    _, _, contents, _ = convert_page(ConvertContext(), svg, 1)
    runs = _runs_of(contents)
    assert [r.string for r in runs] == ["KEY", "FLOW", " tail"]
    assert runs[0].style.font_size.get() == pytest.approx(40.0)
    assert runs[0].style.bold.get() is True
    amber = runs[0].style.character_fill.get().color.rgba
    assert amber.red == pytest.approx(0xF5 / 255, abs=0.01)
    assert runs[1].style.font_size.get() == pytest.approx(24.0)
    assert not runs[1].style.bold.get()
    white = runs[1].style.character_fill.get().color.rgba
    assert (white.red, white.green, white.blue) == (pytest.approx(1.0),) * 3
    assert runs[2].style.font_size.get() == pytest.approx(18.0)


def test_outer_text_style_still_applies_without_inner_tspan(tmp_path: Path):
    # Legacy authoring with the style on <text> itself must not regress,
    # and an inner font-weight="normal" overrides an outer bold.
    svg = tmp_path / "01_legacy.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <g fill="#FFFFFF" font-size="32" font-weight="bold">
    <text x="72" y="200">Plain<tspan font-weight="normal" font-size="20"> small</tspan></text>
  </g>
</svg>""",
        encoding="utf-8",
    )
    _, _, contents, _ = convert_page(ConvertContext(), svg, 1)
    runs = _runs_of(contents)
    assert [r.string for r in runs] == ["Plain", " small"]
    assert runs[0].style.font_size.get() == pytest.approx(32.0)
    assert runs[0].style.bold.get() is True
    rgba = runs[0].style.character_fill.get().color.rgba
    assert (rgba.red, rgba.green, rgba.blue) == (pytest.approx(1.0),) * 3
    assert runs[1].style.font_size.get() == pytest.approx(20.0)
    assert not runs[1].style.bold.get()


def test_bold_all_caps_textbox_is_wide_enough_not_to_wrap(tmp_path: Path):
    # Evidence: cover kicker "KEYFLOW" (22px bold) wrapped its final W in
    # Keynote because width estimation used a flat 0.52em/char when no
    # local font could be measured. Arial bold renders it ~109px wide.
    svg = tmp_path / "01_cover.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" font-family="Arial, Microsoft YaHei">
  <rect width="1280" height="720" fill="#14213D"/>
  <text x="72" y="168.7" font-size="20" text-anchor="start" fill="#1A1917"><tspan x="72" dy="0"><tspan fill="#F59E0B" font-weight="bold" font-size="22">KEYFLOW</tspan></tspan></text>
  <text x="640" y="300" font-size="20" text-anchor="middle" fill="#1A1917"><tspan x="640" dy="0"><tspan fill="#F59E0B" font-weight="bold" font-size="22">KEYFLOW</tspan></tspan></text>
</svg>""",
        encoding="utf-8",
    )
    _, _, contents, _ = convert_page(ConvertContext(), svg, 1)
    boxes = [c.object.textbox for c in contents if c.object.textbox is not None]
    assert len(boxes) == 2
    start_box, middle_box = boxes
    assert start_box.geometry.position.x == pytest.approx(72.0)
    assert start_box.geometry.size.width > 125.0
    # Wider safety margin must not shift centred text off its anchor.
    centre = middle_box.geometry.position.x + middle_box.geometry.size.width / 2
    assert centre == pytest.approx(640.0, abs=0.6)


def test_marker_end_arrowhead_is_emitted(tmp_path: Path):
    # Evidence: pipeline arrows (ppt-master marker def + marker-end on a
    # line) first lost their arrowheads entirely; the separate-triangle
    # fix then rendered a 10px head (markerWidth 2.5 * strokeWidth 4)
    # that looked lost next to the 4px shaft in Keynote. An arrowed line
    # must be ONE native line shape whose head/tail decoration Keynote
    # proportions to the stroke width.
    svg = tmp_path / "04_pipeline.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <defs>
    <marker id="marker-1" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="2.5" markerHeight="2.5" orient="auto-start-reverse" markerUnits="strokeWidth">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#F59E0B" />
    </marker>
  </defs>
  <rect width="1280" height="720" fill="#FAFAF7"/>
  <line x1="402" y1="350" x2="470" y2="350" fill="none" stroke="#F59E0B" stroke-width="4" marker-end="url(#marker-1)" />
  <line x1="810" y1="350" x2="878" y2="350" fill="none" stroke="#F59E0B" stroke-width="4" marker-start="url(#marker-1)" marker-end="url(#marker-1)" />
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    _, _, contents, _ = convert_page(ctx, svg, 1)
    shapes = [c.object.shape for c in contents if c.object.shape is not None]
    # background rect + 2 single-object arrowed lines, no loose triangles
    assert len(shapes) == 3
    first, second = shapes[1], shapes[2]
    assert first.head == LineEnd.FILLED_ARROW
    assert first.tail == LineEnd.NONE
    assert second.head == LineEnd.FILLED_ARROW
    assert second.tail == LineEnd.FILLED_ARROW
    for line, x1, x2 in ((first, 402.0, 470.0), (second, 810.0, 878.0)):
        # open straight path, stroke carries the shaft colour/width
        assert "Z" not in line.path.bezier.path
        assert line.stroke.line.width == pytest.approx(4.0)
        rgba = line.stroke.line.color.rgba
        assert rgba.red == pytest.approx(0xF5 / 255, abs=0.01)
        assert rgba.green == pytest.approx(0x9E / 255, abs=0.01)
        geo = line.geometry
        assert geo.position.x == pytest.approx(x1 - 2.0, abs=0.6)
        assert geo.position.x + geo.size.width == pytest.approx(x2 + 2.0, abs=0.6)
        assert geo.position.y + geo.size.height / 2 == pytest.approx(350.0, abs=0.6)
    assert not ctx.issues


def test_marker_mid_falls_back_to_separate_arrowhead(tmp_path: Path):
    # marker-mid has no native line-end equivalent: the end marker still
    # becomes a native head decoration, the mid marker is emitted as a
    # separate triangle sized by the SVG marker viewport.
    svg = tmp_path / "mid.svg"
    svg.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <defs>
    <marker id="m" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="2.5" markerHeight="2.5" orient="auto" markerUnits="strokeWidth">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#F59E0B" />
    </marker>
  </defs>
  <rect width="1280" height="720" fill="#FAFAF7"/>
  <polyline points="100,350 300,350 500,350" fill="none" stroke="#F59E0B" stroke-width="4" marker-mid="url(#m)" marker-end="url(#m)" />
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    _, _, contents, _ = convert_page(ctx, svg, 1)
    shapes = [c.object.shape for c in contents if c.object.shape is not None]
    # background rect + open polyline + 1 separate mid arrowhead
    assert len(shapes) == 3
    assert shapes[1].head == LineEnd.FILLED_ARROW
    assert "Z" not in shapes[1].path.bezier.path
    mid = shapes[2]
    assert mid.geometry.size.width == pytest.approx(10.0, abs=0.6)
    assert mid.geometry.position.x + mid.geometry.size.width == pytest.approx(300.0, abs=0.6)
    assert not ctx.issues
def _run_cli(*argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), *argv],
        capture_output=True,
        text=True,
    )


def test_cli_missing_input_is_plain_language_error(tmp_path: Path):
    proc = _run_cli(str(tmp_path / "nope"), "-o", str(tmp_path / "x.keyx"))
    assert proc.returncode == 2
    assert "error: input path does not exist" in proc.stderr
    assert "hint:" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (tmp_path / "x.keyx").exists()


def test_cli_empty_dir_and_non_svg_file_are_plain_language_errors(tmp_path: Path):
    empty = tmp_path / "empty"
    empty.mkdir()
    proc = _run_cli(str(empty), "-o", str(tmp_path / "x.keyx"))
    assert proc.returncode == 2
    assert "no .svg files found" in proc.stderr
    assert "hint:" in proc.stderr
    assert "Traceback" not in proc.stderr

    not_svg = tmp_path / "deck.pptx"
    not_svg.write_bytes(b"not a zip")
    proc = _run_cli(str(not_svg), "-o", str(tmp_path / "x.keyx"))
    assert proc.returncode == 2
    assert "not an .svg file" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_cli_broken_xml_and_bad_viewbox_are_plain_language_errors(tmp_path: Path):
    broken = tmp_path / "broken.svg"
    broken.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect></svg>', encoding="utf-8")
    proc = _run_cli(str(broken), "-o", str(tmp_path / "x.keyx"))
    assert proc.returncode == 2
    assert "cannot parse SVG as XML" in proc.stderr
    assert "Traceback" not in proc.stderr

    # --verbose 时才打印完整 traceback，方便报 bug
    proc = _run_cli(str(broken), "-o", str(tmp_path / "x.keyx"), "--verbose")
    assert proc.returncode == 2
    assert "Traceback" in proc.stderr

    bad_vb = tmp_path / "bad_vb.svg"
    bad_vb.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 wide tall">'
        '<rect x="0" y="0" width="10" height="10"/></svg>',
        encoding="utf-8",
    )
    proc = _run_cli(str(bad_vb), "-o", str(tmp_path / "x.keyx"))
    assert proc.returncode == 2
    assert "malformed viewBox" in proc.stderr
    assert "Traceback" not in proc.stderr

"""Magic Move grouped-reveal frame expansion (--magic-move, mode A).

.keyx 1.0 has no transitions/builds, so a slide expands into frame slides
and Keynote's Magic Move transition tweens matched objects across them.
First top-level unit stays constant; later units are present-but-hidden
(opacity 0, +24pt for rise) until their reveal frame. Notes sit on the
first frame; later frames are depth-2 children.
"""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from svg2keyx import ConvertContext, convert_deck  # noqa: E402
from svg2keyx.magic import expand_frames  # noqa: E402

PAGE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <rect width="1280" height="720" fill="#FAFAF7"/>
  <g id="header"><text x="72" y="100" font-size="40" fill="#14213D">Title</text></g>
  <g id="card"><rect x="100" y="200" width="300" height="160" rx="24" fill="#F59E0B"/></g>
  <g id="foot"><text x="72" y="640" font-size="24" fill="#5B6472">Footer</text></g>
</svg>"""


def _project(tmp_path: Path, page: str = PAGE) -> Path:
    proj = tmp_path / "proj"
    (proj / "svg_output").mkdir(parents=True)
    (proj / "notes").mkdir()
    (proj / "svg_output" / "01_page.svg").write_text(page, encoding="utf-8")
    (proj / "notes" / "01_page.md").write_text("Speaker note here.", encoding="utf-8")
    return proj


def _slides(keyx: Path) -> list[dict]:
    with zipfile.ZipFile(keyx) as zf:
        return json.loads(zf.read("main.json"))["slides"]


def _objects(slide: dict) -> list[dict]:
    return [next(iter(c["object"].values())) for c in slide["contents"]]


def test_grouped_reveal_frames_depth_and_notes(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    slides_n, _ = convert_deck(proj, out, magic_move="reveal", ctx=ctx)
    slides = _slides(out)
    # bg + header static; card + foot reveal -> 3 frames.
    assert slides_n == len(slides) == 3
    assert [s.get("depth", 1) for s in slides] == [1, 2, 2]
    assert "Speaker note here." in json.dumps(slides[0]["note"])
    assert all("note" not in s or not s["note"] for s in slides[1:])
    assert ctx.magic_move["frames"] == 3
    assert ctx.magic_move["source_slides"] == 1


def test_rise_hidden_state_then_revealed(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "out.keyx"
    convert_deck(proj, out, magic_move="reveal", magic_move_style="rise")
    slides = _slides(out)
    # Card is object index 2 (bg, title, card, footer).
    first = _objects(slides[0])[2]
    final = _objects(slides[-1])[2]
    assert first["opacity"] == 0
    assert first["geometry"]["position"]["y"] == pytest.approx(
        final["geometry"]["position"]["y"] + 24
    )
    # Same path definition across frames: corner radius scales, not snaps.
    assert first["path"] == final["path"]
    assert final.get("opacity", 1) == 1


def test_fade_hidden_state_has_no_offset(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "out.keyx"
    convert_deck(proj, out, magic_move="reveal", magic_move_style="fade")
    slides = _slides(out)
    first = _objects(slides[0])[2]
    final = _objects(slides[-1])[2]
    assert first["opacity"] == 0
    assert first["geometry"]["position"]["y"] == final["geometry"]["position"]["y"]


def test_frame_cap_merges_steps_and_reports(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    convert_deck(proj, out, magic_move="reveal", magic_move_max_frames=2, ctx=ctx)
    assert len(_slides(out)) == 2
    assert ctx.magic_move["merged_pages"] == 1
    assert any(i.kind == "magic-move-truncated" for i in ctx.issues)


def test_no_magic_move_keeps_single_slide(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "out.keyx"
    slides_n, _ = convert_deck(proj, out)
    assert slides_n == 1
    assert len(_slides(out)) == 1


def test_expand_frames_unit_math():
    contents = [object() for _ in range(6)]
    frames, merged = expand_frames(contents, [(0, 1)], max_frames=12)
    assert len(frames) == 1 and not merged


def test_cli_magic_move_and_smil_not_implemented(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "cli.keyx"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(proj),
         "-o", str(out), "--magic-move"],
        capture_output=True, text=True, check=True,
    )
    assert "magic-move: 1 slide(s) -> 3 frame(s)" in proc.stdout
    assert "Magic Move" in proc.stdout

    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(proj),
         "-o", str(out), "--magic-move=smil"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 2
    assert "error:" in proc.stderr and "hint:" in proc.stderr


def test_chrome_units_are_static_and_reported(tmp_path: Path):
    proj = _project(tmp_path)
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    convert_deck(proj, out, magic_move="reveal", ctx=ctx)
    page = ctx.magic_move["pages"][0]
    by_id = {u["id"]: u for u in page["units"]}
    assert by_id["header"]["static"] and by_id["header"]["reason"] == "chrome-id"
    assert not by_id["card"]["static"]
    assert page["reveal_order"] == ["card", "foot"]
    assert ctx.magic_move["sidecar"] is False
    # Header title visible from frame 0 (object index 1).
    assert _objects(_slides(out)[0])[1].get("opacity", 1) == 1


def test_data_markers_and_semantic_styles(tmp_path: Path):
    page = PAGE.replace(
        '<g id="card">',
        '<g id="title-block"><text x="72" y="160" font-size="28">Sub</text></g>\n'
        '  <g id="card">',
    ).replace('<g id="foot">', '<g id="foot" data-pptx-layer="chrome">')
    proj = _project(tmp_path, page)
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    convert_deck(proj, out, magic_move="reveal", ctx=ctx)
    by_id = {u["id"]: u for u in ctx.magic_move["pages"][0]["units"]}
    assert by_id["foot"]["static"] and by_id["foot"]["reason"] == "data-pptx-layer"
    assert by_id["title-block"]["style"] == "fade"  # auto: title-like id
    assert by_id["card"]["style"] == "rise"  # auto: card-like id


def test_sidecar_order_none_and_with_previous(tmp_path: Path):
    page = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <rect width="1280" height="720" fill="#FAFAF7"/>
  <g id="alpha"><rect x="100" y="200" width="200" height="120" fill="#111111"/></g>
  <g id="beta"><rect x="400" y="200" width="200" height="120" fill="#222222"/></g>
  <g id="gamma"><rect x="700" y="200" width="200" height="120" fill="#333333"/></g>
  <g id="delta"><rect x="100" y="400" width="200" height="120" fill="#444444"/></g>
</svg>"""
    proj = _project(tmp_path, page)
    (proj / "animations.json").write_text(json.dumps({
        "version": 1,
        "slides": {"01_page": {"groups": {
            "gamma": {"effect": "entrance_fade", "order": 1},
            "beta": {"effect": "entrance_fade", "order": 2,
                     "trigger": "with-previous", "delay": 0.1},
            "delta": {"effect": "none"},
        }}},
    }), encoding="utf-8")
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    slides_n, _ = convert_deck(proj, out, magic_move="reveal", ctx=ctx)
    page_report = ctx.magic_move["pages"][0]
    assert ctx.magic_move["sidecar"] is True and page_report["sidecar"] is True
    # alpha unlisted before first listed group -> order 0, reveals first;
    # beta is with-previous but delayed 0.1s, so it staggers into its
    # own frame instead of sharing gamma's; delta static via effect none.
    assert page_report["reveal_order"] == ["alpha", "gamma", "beta"]
    assert slides_n == 4  # static frame + alpha + gamma + beta


def test_sidecar_with_previous_delay_staggers_frames(tmp_path: Path):
    page = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <rect width="1280" height="720" fill="#FAFAF7"/>
  <g id="card-1"><rect x="100" y="200" width="200" height="120" fill="#111111"/></g>
  <g id="card-2"><rect x="400" y="200" width="200" height="120" fill="#222222"/></g>
  <g id="card-3"><rect x="700" y="200" width="200" height="120" fill="#333333"/></g>
  <g id="pair-a"><rect x="100" y="400" width="200" height="120" fill="#444444"/></g>
  <g id="pair-b"><rect x="400" y="400" width="200" height="120" fill="#555555"/></g>
</svg>"""
    proj = _project(tmp_path, page)
    (proj / "animations.json").write_text(json.dumps({
        "version": 1,
        "slides": {"01_page": {"groups": {
            "card-1": {"effect": "entrance_rise_up", "order": 1,
                       "trigger": "after-previous"},
            "card-2": {"effect": "entrance_rise_up", "order": 2,
                       "trigger": "with-previous", "delay": 0.3},
            "card-3": {"effect": "entrance_rise_up", "order": 3,
                       "trigger": "with-previous", "delay": 0.6},
            "pair-a": {"effect": "entrance_fade", "order": 4,
                       "trigger": "after-previous"},
            "pair-b": {"effect": "entrance_fade", "order": 5,
                       "trigger": "with-previous", "delay": 0},
        }}},
    }), encoding="utf-8")
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    slides_n, _ = convert_deck(proj, out, magic_move="reveal", ctx=ctx)
    page_report = ctx.magic_move["pages"][0]
    assert page_report["reveal_order"] == [
        "card-1", "card-2", "card-3", "pair-a", "pair-b"]
    # Delayed with-previous cards each get a frame (stagger preserved);
    # the delay-0 pair is a true same beat and shares one frame.
    assert slides_n == 5  # static + card-1 + card-2 + card-3 + pair


def test_malformed_sidecar_reported_not_fatal(tmp_path: Path):
    proj = _project(tmp_path)
    (proj / "animations.json").write_text("{not json", encoding="utf-8")
    out = tmp_path / "out.keyx"
    ctx = ConvertContext()
    slides_n, _ = convert_deck(proj, out, magic_move="reveal", ctx=ctx)
    assert slides_n == 3
    assert any(i.kind == "magic-move-sidecar" for i in ctx.issues)

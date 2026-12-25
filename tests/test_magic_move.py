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
    # bg + header + card + foot = 4 units -> 4 frames.
    assert slides_n == len(slides) == 4
    assert [s.get("depth", 1) for s in slides] == [1, 2, 2, 2]
    assert "Speaker note here." in json.dumps(slides[0]["note"])
    assert all("note" not in s or not s["note"] for s in slides[1:])
    assert ctx.magic_move["frames"] == 4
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
    assert "magic-move: 1 slide(s) -> 4 frame(s)" in proc.stdout
    assert "Magic Move" in proc.stdout

    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "svg_to_keyx.py"), str(proj),
         "-o", str(out), "--magic-move=smil"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 2
    assert "error:" in proc.stderr and "hint:" in proc.stderr

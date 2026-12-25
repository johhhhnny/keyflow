"""CLI plain-language error tests (M1-4).

Split from test_svg_to_keyx.py when syncing PR #3 onto main after
PR #5 merged, to avoid append-at-EOF merge conflicts.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"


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

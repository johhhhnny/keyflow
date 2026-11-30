"""Golden-deck guard: compiled output must stay byte-stable across refactors.

KeyFlow's compiler is deterministic, so every example can be pinned by the hash
of its normalized ``main.json`` / ``presets.json``. A refactor that is meant to
be behaviour-neutral fails here if it moves a single coordinate, and an
intentional change shows up as an explicit manifest update in the same commit.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "snapshot_decks", ROOT / "scripts" / "snapshot_decks.py"
)
assert _spec is not None and _spec.loader is not None
snapshot_decks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snapshot_decks)

EXAMPLES = sorted((ROOT / "examples").glob("*.json"))


def _expected_manifest() -> dict[str, dict[str, object]]:
    return json.loads(snapshot_decks.MANIFEST.read_text(encoding="utf-8"))["decks"]


def test_manifest_covers_every_example() -> None:
    expected = _expected_manifest()
    assert set(expected) == {path.stem for path in EXAMPLES}
    for name, record in expected.items():
        assert set(record) == {"slides", "objects", "main_sha256", "presets_sha256"}, name


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_example_matches_golden(example: Path, tmp_path: Path) -> None:
    expected = _expected_manifest()[example.stem]
    main, presets = snapshot_decks.compile_example(example, tmp_path)
    slides = main.get("slides") or []
    actual = {
        "slides": len(slides),
        "objects": sum(len(slide.get("contents") or []) for slide in slides),
        "main_sha256": snapshot_decks.digest(main),
        "presets_sha256": snapshot_decks.digest(presets),
    }
    if actual != expected:
        dump = tmp_path / f"{example.stem}.main.json"
        dump.write_bytes(snapshot_decks.canonical(main))
        pytest.fail(
            f"{example.stem} drifted from the golden manifest.\n"
            f"  expected: {expected}\n"
            f"  actual:   {actual}\n"
            f"  normalized main.json dumped to {dump}\n"
            "If the change is intended, run: uv run python scripts/snapshot_decks.py --write"
        )
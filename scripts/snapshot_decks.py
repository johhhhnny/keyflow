#!/usr/bin/env python3
"""Golden-deck snapshot harness.

The compiler is deterministic: the same storyboard produces the same
``main.json`` every run. This script turns that into a regression guard — every
example deck is compiled and its normalized ``main.json`` / ``presets.json``
hashed, so any behaviour change (including a refactor that was supposed to be
neutral) fails loudly instead of silently shifting geometry by a few points.

Usage::

    uv run python scripts/snapshot_decks.py --write    # refresh the manifest
    uv run python scripts/snapshot_decks.py --check    # verify (exit 1 on drift)
    uv run python scripts/snapshot_decks.py --dump agent_skill_demo

When ``--check`` reports drift, decide whether the change is intended. If it is,
regenerate the manifest in the same commit and explain why in the message.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
MANIFEST = ROOT / "tests" / "golden" / "deck_manifest.json"


def canonical(payload: Any) -> bytes:
    """Serialize a deck payload deterministically for hashing and diffing."""
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def digest(payload: Any) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def compile_example(path: Path, out_dir: str | Path) -> tuple[dict[str, Any], Any]:
    """Compile one example storyboard and return its ``main.json`` and ``presets.json``."""
    from keyflow.compiler import compile_deck

    keyx = Path(out_dir) / f"{path.stem}.keyx"
    compile_deck(json.loads(path.read_text(encoding="utf-8")), keyx)
    with zipfile.ZipFile(keyx) as archive:
        main = json.loads(archive.read("main.json"))
        presets = json.loads(archive.read("presets.json"))
    return main, presets


def deck_record(path: Path, out_dir: str | Path) -> dict[str, Any]:
    """Summarize one compiled example as counts plus content hashes."""
    main, presets = compile_example(path, out_dir)
    slides = main.get("slides") or []
    return {
        "slides": len(slides),
        "objects": sum(len(slide.get("contents") or []) for slide in slides),
        "main_sha256": digest(main),
        "presets_sha256": digest(presets),
    }


def snapshot() -> dict[str, Any]:
    decks: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for path in sorted(EXAMPLES.glob("*.json")):
            decks[path.stem] = deck_record(path, tmp)
    return {"generated_by": "scripts/snapshot_decks.py", "decks": decks}


def diff_manifest(expected: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Compare two manifests field by field and describe every difference."""
    exp = expected.get("decks") or {}
    cur = current.get("decks") or {}
    problems: list[str] = []
    for name in sorted(set(exp) | set(cur)):
        before, after = exp.get(name), cur.get(name)
        if before is None:
            problems.append(f"{name}: new example, not in manifest")
            continue
        if after is None:
            problems.append(f"{name}: in manifest but no longer in examples/")
            continue
        for field in ("slides", "objects", "main_sha256", "presets_sha256"):
            if before.get(field) != after.get(field):
                problems.append(f"{name}.{field}: {before.get(field)} -> {after.get(field)}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Golden-deck snapshot harness.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="rewrite the golden manifest")
    group.add_argument("--check", action="store_true", help="compare examples against the manifest")
    group.add_argument("--dump", metavar="DECK", help="print normalized main.json for one example")
    args = parser.parse_args(argv)

    if args.dump:
        path = EXAMPLES / f"{args.dump}.json"
        if not path.exists():
            print(f"unknown example: {args.dump}", file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory() as tmp:
            main, _ = compile_example(path, tmp)
        sys.stdout.write(canonical(main).decode("utf-8"))
        return 0

    current = snapshot()
    if args.write:
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {MANIFEST.relative_to(ROOT)} ({len(current['decks'])} decks)")
        return 0

    expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
    problems = diff_manifest(expected, current)
    if not problems:
        print(f"golden decks ok ({len(current['decks'])} decks)")
        return 0
    print("golden deck drift:", file=sys.stderr)
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    print(
        "\nIf this change is intended, refresh with:\n"
        "  uv run python scripts/snapshot_decks.py --write",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
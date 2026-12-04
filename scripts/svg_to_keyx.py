#!/usr/bin/env python3
"""Convert ppt-master SVG outputs (plus images, notes, native tables/charts) to .keyx."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from svg2keyx import convert_deck


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Convert ppt-master SVG project / directory / file into a native .keyx deck."
    )
    p.add_argument("source", help="ppt-master project directory, svg_output directory, or single .svg file")
    p.add_argument("output", nargs="?", help="Output .keyx path (optional if -o is provided or source is a project dir)")
    p.add_argument("-o", "--out", dest="out_flag", help="Output .keyx path")
    p.add_argument("--with-notes", dest="with_notes", action="store_true", default=True, help="Embed speaker notes from notes/ (default)")
    p.add_argument("--no-notes", dest="with_notes", action="store_false", help="Skip speaker notes")
    p.add_argument(
        "--native-charts-and-tables",
        dest="native_data",
        action="store_true",
        default=True,
        help="Convert data-pptx-replace-with='table|chart' JSON payloads into native Keynote objects (default)",
    )
    p.add_argument(
        "--no-native-charts-and-tables",
        dest="native_data",
        action="store_false",
        help="Always render SVG fallback graphics instead of native charts/tables",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    src = Path(args.source).resolve()
    out_raw = args.out_flag or args.output
    if out_raw:
        out = Path(out_raw).resolve()
    elif src.is_dir():
        out = src / "exports" / f"{src.name}.keyx"
    else:
        out = src.with_suffix(".keyx")

    slides, objects = convert_deck(
        src,
        out,
        with_notes=args.with_notes,
        native_charts_and_tables=args.native_data,
    )
    print(f"slides={slides} objects={objects} -> {out} ({os.path.getsize(out)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Convert ppt-master SVG outputs (plus images, notes, native tables/charts) to .keyx."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from svg2keyx import convert_deck
from svg2keyx.frames import DEFAULT_MAX_STEPS, load_plan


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
    group = p.add_argument_group("神奇移动拆帧（Magic Move）")
    group.add_argument(
        "--magic-move-plan",
        metavar="PATH",
        help="按计划拆帧：JSON 里逐页给出呈现顺序（见 --dump-structure 的输出）",
    )
    group.add_argument(
        "--magic-move-auto",
        action="store_true",
        help="按启发式顺序拆帧（满版背景先出 → 字号分层 → 阅读顺序），不需要计划",
    )
    group.add_argument(
        "--magic-move-mode",
        choices=("cumulative", "fade"),
        default="cumulative",
        help="cumulative=每帧只放已出现的对象（默认，最稳）；fade=保留全部对象改透明度",
    )
    group.add_argument(
        "--max-steps",
        type=int,
        default=DEFAULT_MAX_STEPS,
        help=f"--magic-move-auto 时每页最多几帧（默认 {DEFAULT_MAX_STEPS}）",
    )
    group.add_argument(
        "--dump-structure",
        metavar="PATH",
        help="把每页对象清单（id / 类型 / 字号 / 位置 / 文字）写成 JSON，供写计划用",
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

    plan = load_plan(args.magic_move_plan) if args.magic_move_plan else None

    slides, objects = convert_deck(
        src,
        out,
        with_notes=args.with_notes,
        native_charts_and_tables=args.native_data,
        magic_move_plan=plan,
        magic_move_auto=args.magic_move_auto,
        magic_move_mode=args.magic_move_mode,
        max_steps=args.max_steps,
        structure_path=args.dump_structure,
    )
    print(f"slides={slides} objects={objects} -> {out} ({os.path.getsize(out)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

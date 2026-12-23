"""`keyflow` 命令行入口。

历史入口 `scripts/svg_to_keyx.py` 保留为薄壳（旧脚本/测试仍在用）；
打包后的正式入口是 `[project.scripts] keyflow = "svg2keyx.cli:main"`。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, convert_deck
from .context import ConvertContext
from .fonts import has_real_metrics


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="keyflow",
        description="Convert SVG slides (ppt-master project, SVG directory or file) into a native .keyx deck.",
    )
    p.add_argument("source", help="ppt-master project directory, svg_output directory, or single .svg file")
    p.add_argument("output", nargs="?", help="Output .keyx path (optional if -o is provided or source is a project dir)")
    p.add_argument("-o", "--out", dest="out_flag", help="Output .keyx path")
    p.add_argument("--version", action="version", version=f"keyflow {__version__}")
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
    p.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any element was dropped or degraded (see conversion report)",
    )
    p.add_argument(
        "--report",
        metavar="PATH",
        help="Write the conversion report (dropped/degraded elements) as JSON to PATH",
    )
    p.add_argument(
        "--allow-external-images",
        action="store_true",
        help=(
            "Allow embedding images located outside the project directory. "
            "By default such references are skipped and reported, so a stray "
            "or malicious SVG cannot embed arbitrary local files into the .keyx"
        ),
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    src = Path(args.source).resolve()

    # 缺字体度量不是致命错误，但会静默降级：字宽退化成「每字符恒 0.52em」的估算，
    # text-anchor 对齐和折行判断都变糙。显式说一次，别让人事后才发现。
    if not has_real_metrics():
        print(
            "warning: uharfbuzz/fontTools 未安装，文字宽度退化为估算值。\n"
            "         安装：uv pip install uharfbuzz fonttools",
            file=sys.stderr,
        )

    out_raw = args.out_flag or args.output
    if out_raw:
        out = Path(out_raw).resolve()
    elif src.is_dir():
        out = src / "exports" / f"{src.name}.keyx"
    else:
        out = src.with_suffix(".keyx")

    ctx = ConvertContext()
    try:
        slides, objects = convert_deck(
            src,
            out,
            with_notes=args.with_notes,
            native_charts_and_tables=args.native_data,
            allow_external_images=args.allow_external_images,
            ctx=ctx,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"slides={slides} objects={objects} warnings={len(ctx.issues)} -> {out} ({os.path.getsize(out)} bytes)")
    for issue in ctx.issues:
        print(f"  warning slide {issue.slide}: [{issue.kind}] {issue.detail}", file=sys.stderr)
    if args.report:
        report_path = Path(args.report).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(
                {"slides": slides, "objects": objects, "warnings": ctx.report_dicts()},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    if args.strict and ctx.issues:
        print(f"strict mode: {len(ctx.issues)} warning(s), failing", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # python -m svg2keyx.cli
    raise SystemExit(main())

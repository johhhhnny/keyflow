"""`keyflow` 命令行入口。

历史入口 `scripts/svg_to_keyx.py` 保留为薄壳（旧脚本/测试仍在用）；
打包后的正式入口是 `[project.scripts] keyflow = "svg2keyx.cli:main"`。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from .context import ConvertContext
from .errors import KeyflowError

try:
    from . import __version__, convert_deck
    from .fonts import has_metrics_libraries, has_real_metrics
except ImportError as exc:  # 依赖缺失也给人话，别抛 traceback
    print(f"error: a required dependency is missing ({exc})", file=sys.stderr)
    print("hint: reinstall keyflow, e.g. uv tool install --force "
          "'git+https://github.com/johhhhnny/keyflow.git' keyflow-svg", file=sys.stderr)
    raise SystemExit(2) from None


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="keyflow",
        description="Convert SVG slides (ppt-master project, SVG directory or file) into a native .keyx deck.",
        epilog=(
            "examples:\n"
            "  keyflow ./my-deck                 # ppt-master project -> ./my-deck/exports/my-deck.keyx\n"
            "  keyflow ./svg_output -o deck.keyx # directory of SVGs\n"
            "  keyflow slide.svg                 # single file -> slide.keyx\n"
            "\n"
            "exit codes: 0 success; 1 --strict with warnings, or an internal error; "
            "2 bad input or arguments (see the error:/hint: lines)"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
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
    p.add_argument(
        "--magic-move",
        nargs="?",
        const="reveal",
        choices=["reveal", "smil"],
        metavar="MODE",
        help=(
            "Expand each slide into Magic Move animation frames (grouped "
            "reveal): in Keynote select all slides and add the Magic Move "
            "transition. MODE defaults to reveal; smil is not implemented yet"
        ),
    )
    p.add_argument(
        "--magic-move-style",
        choices=["auto", "fade", "rise"],
        default="auto",
        help=("How groups enter: auto (default; fade for title/chart-like "
              "ids, rise otherwise), rise (fade + float up), or fade"),
    )
    p.add_argument(
        "--magic-move-max-frames",
        type=int,
        default=12,
        metavar="N",
        help="Max animation frames per slide (default 12; deck cap 200)",
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        help="Print the full traceback on errors (for bug reports)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    src = Path(args.source).resolve()

    # 缺字体度量不是致命错误，但会静默降级：字宽退化成「每字符恒 0.52em」的估算，
    # text-anchor 对齐和折行判断都变糙。显式说一次，别让人事后才发现。
    if not has_metrics_libraries():
        print(
            "warning: uharfbuzz/fontTools not installed; text widths fall back to estimates.\n"
            "         install with: uv pip install uharfbuzz fonttools",
            file=sys.stderr,
        )
    elif not has_real_metrics():
        print(
            "warning: no measurable font files found on this system; "
            "text widths fall back to estimates.",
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
            magic_move=args.magic_move,
            magic_move_style=args.magic_move_style,
            magic_move_max_frames=args.magic_move_max_frames,
            ctx=ctx,
        )
    except KeyflowError as exc:
        if args.verbose:
            traceback.print_exc()
        print(f"error: {exc}", file=sys.stderr)
        if exc.hint:
            print(f"hint: {exc.hint}", file=sys.stderr)
        return 2
    except Exception as exc:  # 未知内部错误：不吞，但默认不刷 traceback
        if args.verbose:
            traceback.print_exc()
        print(f"error: unexpected internal error ({type(exc).__name__}: {exc})", file=sys.stderr)
        print("hint: re-run with --verbose and include the traceback in a bug report", file=sys.stderr)
        return 1
    print(f"slides={slides} objects={objects} warnings={len(ctx.issues)} -> {out} ({os.path.getsize(out)} bytes)")
    if ctx.magic_move:
        mm = ctx.magic_move
        print(
            f"magic-move: {mm['source_slides']} slide(s) -> {mm['frames']} frame(s) "
            f"({mm['mode']}/{mm['style']})"
        )
        print("next: open in Keynote, select all slides, add the Magic Move transition")
        print("      (Animation panel; tick 'fade unmatched objects' / 使不匹配的对象渐变)")
    for issue in ctx.issues:
        print(f"  warning slide {issue.slide}: [{issue.kind}] {issue.detail}", file=sys.stderr)
    if args.report:
        report_path = Path(args.report).resolve()
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(
                    {
                        "slides": slides,
                        "objects": objects,
                        "warnings": ctx.report_dicts(),
                        **({"magic_move": ctx.magic_move} if ctx.magic_move else {}),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"error: cannot write report file: {report_path} ({exc.strerror or exc})", file=sys.stderr)
            print("hint: choose a --report path in a writable directory", file=sys.stderr)
            return 2
    if args.strict and ctx.issues:
        print(f"strict mode: {len(ctx.issues)} warning(s), failing", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # python -m svg2keyx.cli
    raise SystemExit(main())

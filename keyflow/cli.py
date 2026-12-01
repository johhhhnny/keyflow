"""Command-line interface for KeyFlow."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from keyflow import __version__
from keyflow.audit import audit_deck
from keyflow.compiler import compile_deck
from keyflow.exporter import export_slide_pngs
from keyflow.outline import extract_outline_from_file
from keyflow.pace import pace_deck
from keyflow.palettes import PALETTES
from keyflow.render import render_keyx_html
from keyflow.schema import validate_deck
from keyflow.snippets import list_snippets, load_snippet
from keyflow.styles import STYLES


def _load_json(path: str | Path) -> dict:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _cmd_palettes(_: argparse.Namespace) -> int:
    for name, preset in PALETTES.items():
        print(f"{name}: {preset.description}")
    return 0


def _cmd_styles(_: argparse.Namespace) -> int:
    from keyflow.styles import STYLES

    for style in STYLES.values():
        scale = ", ".join(f"{size:g}" for size in style.type_scale)
        blueprints = ", ".join(bp.id for bp in style.blueprints)
        print(f"{style.id}: {style.name} [palette {style.palette}]")
        print(f"    type scale: {scale}")
        print(f"    {style.visual_direction}")
        print(f"    blueprints: {blueprints}")
        if style.provenance:
            print(f"    ported from: {style.provenance}")
    return 0


def _cmd_style(args: argparse.Namespace) -> int:
    from keyflow.styles import get_style

    spec = get_style(args.style_id)
    if args.action == "show":
        print(
            json.dumps(
                {
                    "id": spec.id,
                    "name": spec.name,
                    "palette": spec.palette,
                    "best_for": spec.best_for,
                    "visual_direction": spec.visual_direction,
                    "type_scale": list(spec.type_scale),
                    "grid": spec.grid,
                    "density": {
                        "max_objects": spec.density.max_objects,
                        "max_cards": spec.density.max_cards,
                        "hero_max_objects": spec.density.hero_max_objects,
                        "hero_font_size": spec.density.hero_font_size,
                    },
                    "allowed_kinds": sorted(spec.allowed_kinds),
                    "provenance": spec.provenance,
                    "blueprints": [
                        {"id": bp.id, "description": bp.description} for bp in spec.blueprints
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    blueprint = spec.blueprint(args.blueprint or "")
    scene = {
        "id": args.scene_id or blueprint.id,
        "title": blueprint.id.replace("_", " ").title(),
        "layout": "canvas",
        "show_title": False,
        "objects": [dict(obj, step=1) for obj in blueprint.objects],
    }
    deck = {"title": blueprint.id.replace("_", " ").title(), "style": spec.id, "scenes": [scene]}
    payload = json.dumps(deck, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
        print(f"wrote {args.output} ({len(blueprint.objects)} objects from '{spec.id}/{blueprint.id}')")
    else:
        print(payload)
    return 0


def _cmd_snippets(args: argparse.Namespace) -> int:
    if args.show:
        print(json.dumps(load_snippet(args.show), ensure_ascii=False, indent=2))
        return 0
    for item in list_snippets():
        print(f"{item['id']}: {item['name']} - {item['description']}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    raw = _load_json(args.input)
    res = validate_deck(raw)
    print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    return 0 if res.valid else 1


def _cmd_audit(args: argparse.Namespace) -> int:
    raw = _load_json(args.input)
    report = audit_deck(raw, strict=args.strict)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    return 0 if report.passed else 1


def _cmd_compile(args: argparse.Namespace) -> int:
    raw = _load_json(args.input)
    res = validate_deck(raw)
    if not res.valid:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    strict = bool(getattr(args, "strict", False))
    fail_on_audit = bool(getattr(args, "fail_on_audit", False)) or strict
    report = audit_deck(raw, strict=strict)
    if fail_on_audit and not report.passed:
        print(
            json.dumps(
                {
                    "compiled": False,
                    "error": "Visual audit failed.",
                    "audit": report.to_dict(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    out = compile_deck(
        raw,
        args.output,
        theme_override=args.theme,
        overrides=args.overrides,
        asset_root=(Path(args.asset_root).expanduser() if getattr(args, "asset_root", None) else Path(args.input).resolve().parent),
    )
    pngs: list[Path] | None = None
    if args.preview_dir:
        pngs = export_slide_pngs(out, args.preview_dir)
    payload: dict[str, object] = {
        "output": str(out),
        "warnings": res.warnings,
        "audit": report.to_dict(preview_paths=pngs),
    }
    if pngs is not None:
        payload["previews"] = [str(p) for p in pngs]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_assets(args: argparse.Namespace) -> int:
    """Inventory the deck's bitmaps, or record where a new one came from."""
    from keyflow.assets import add_asset, check_assets, iter_image_refs, load_manifest

    deck_path = Path(args.input).expanduser()
    raw = _load_json(str(deck_path))
    base = Path(args.asset_root).expanduser() if getattr(args, "asset_root", None) else deck_path.resolve().parent

    if args.add:
        try:
            entry, src = add_asset(
                base,
                args.add,
                kind=args.kind or "user",
                prompt=args.prompt,
                model=args.model,
                source_url=args.source_url,
                license=args.license,
                name=args.name,
            )
        except ValueError as exc:
            print(f"assets: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"added": entry.to_dict(), "use_as": src}, ensure_ascii=False, indent=2))
        return 0

    manifest = load_manifest(base)
    tracked = {str(a.get("src")): a for a in manifest.get("assets", [])}
    refs = iter_image_refs(raw)
    rows = []
    for ref in refs:
        entry = tracked.get(ref["src"])
        if ref["src"].startswith("data:"):
            status = "inline"
        elif not (base / ref["src"]).is_file():
            status = "missing"
        elif entry is None:
            status = "untracked"
        else:
            status = f"{entry.get('kind', 'tracked')}"
        rows.append({"scene": ref["scene"], "object": ref["object"], "src": ref["src"], "status": status})

    findings = check_assets(raw, base)
    payload = {
        "assets_dir": str(base / "assets"),
        "images": rows,
        "manifest_entries": len(manifest.get("assets", [])),
        "findings": findings,
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 1 if args.check and payload["errors"] else 0


def _parse_slide_list(text: str) -> list[int]:
    wanted: list[int] = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if not part.lstrip("+").isdigit():
            raise ValueError(f"'{part}' is not a slide number.")
        wanted.append(int(part))
    return wanted


def _flatten_slides(materialized: dict) -> list[tuple[int, int | None]]:
    """Every compiled slide as ``(scene_index, frame_index)``; frames absent means one."""
    flat: list[tuple[int, int | None]] = []
    for index, scene in enumerate(materialized.get("scenes") or []):
        frames = scene.get("frames") or []
        if frames:
            flat.extend((index, frame) for frame in range(len(frames)))
        else:
            flat.append((index, None))
    return flat


def _keep_slides(materialized: dict, chosen: list[tuple[int, int | None]]) -> dict:
    """Rebuild the deck so it contains exactly the chosen slides, in deck order."""
    by_scene: dict[int, list[int]] = {}
    for scene_index, frame_index in chosen:
        by_scene.setdefault(scene_index, [])
        if frame_index is not None:
            by_scene[scene_index].append(frame_index)

    scenes = []
    for scene_index in sorted(by_scene):
        scene = materialized["scenes"][scene_index]
        frames = scene.get("frames") or []
        if frames:
            scene = {**scene, "frames": [frames[i] for i in by_scene[scene_index]]}
        scenes.append(scene)
    return {**materialized, "scenes": scenes}


def _cmd_sample(args: argparse.Namespace) -> int:
    """Compile a slice of the deck -- the first N slides, or the slides you name."""
    raw = _load_json(args.input)
    scenes = raw.get("scenes") or []
    if not isinstance(scenes, list) or not scenes:
        print("sample: storyboard has no scenes", file=sys.stderr)
        return 1
    # Sample by *slides*, not scenes: pacing expands one scene into several frames,
    # so a slide number is what a reviewer thinks in.
    from keyflow.pace import pace_deck

    materialized = pace_deck(raw, overwrite_existing=False)
    flat = _flatten_slides(materialized)
    total = len(flat)

    if args.slides:
        try:
            wanted = _parse_slide_list(args.slides)
        except ValueError as exc:
            print(f"sample: {exc}", file=sys.stderr)
            return 1
        if not wanted:
            print("sample: --slides needs at least one slide number", file=sys.stderr)
            return 1
        bad = [str(n) for n in wanted if n < 1 or n > total]
        if bad:
            print(f"sample: slide {', '.join(bad)} out of range; this deck has {total} slides.",
                  file=sys.stderr)
            return 1
        chosen_numbers = sorted({n for n in wanted})
    else:
        chosen_numbers = list(range(1, min(max(1, int(args.count)), total) + 1))

    chosen = [flat[n - 1] for n in chosen_numbers]
    deck = _keep_slides(materialized, chosen)
    raw = deck

    res = validate_deck(raw)
    if not res.valid:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    out_dir = Path(args.output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    keyx = out_dir / "sample.keyx"
    compile_deck(
        raw,
        keyx,
        theme_override=args.theme,
        asset_root=(Path(args.asset_root).expanduser() if getattr(args, "asset_root", None) else Path(args.input).resolve().parent),
    )
    payload: dict[str, object] = {
        "keyx": str(keyx),
        "scenes": len(raw["scenes"]),
        "of_scenes": len(scenes),
        "slides": len(chosen),
        "of_slides": total,
        "selected": chosen_numbers,
    }
    if not args.no_preview:
        from keyflow.render.html import render_keyx_html

        result = render_keyx_html(keyx, out_dir / "sample.html", title=args.title or raw.get("title"))
        payload["preview"] = str(result.html_path)
        payload["slides"] = result.slide_count
        payload["unsupported"] = dict(result.unsupported)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    """Compile the deck, render one contact sheet, and report what would embarrass us."""
    raw = _load_json(args.input)
    res = validate_deck(raw)
    if not res.valid:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    out_dir = Path(args.output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    keyx = out_dir / "deck.keyx"
    asset_root = (Path(args.asset_root).expanduser() if getattr(args, "asset_root", None)
                  else Path(args.input).resolve().parent)
    from keyflow.assets import check_assets

    asset_findings = check_assets(raw, asset_root)
    asset_errors = [f for f in asset_findings if f["severity"] == "error"]
    if asset_errors:
        # A missing bitmap cannot be compiled, so say which one instead of a traceback.
        print(json.dumps({"compiled": False,
                          "assets": {"findings": asset_findings, "errors": len(asset_errors)}},
                         ensure_ascii=False, indent=2))
        return 1
    compile_deck(raw, keyx, theme_override=args.theme, asset_root=asset_root)

    from keyflow.render.contact import build_contact_sheet, inspect_slides

    preview = render_keyx_html(keyx, out_dir / "deck.html", title=args.title or raw.get("title"))
    findings = inspect_slides(keyx)
    contact = build_contact_sheet(preview.html_path, out_dir / "contact.html", title=args.title or raw.get("title"))
    report = audit_deck(raw, strict=args.strict)

    vision: dict[str, object] = {"requested": bool(args.vision)}
    if args.vision:
        from keyflow.render.raster import find_rasterizer, rasterize_slides, write_vision_packet

        chrome = find_rasterizer()
        pngs = rasterize_slides(preview.html_path, out_dir / "slides") if chrome else None
        if pngs:
            packet = write_vision_packet(out_dir / "slides", pngs, title=args.title or raw.get("title"),
                                         contact_sheet=contact)
            vision.update({"rasterizer": Path(chrome).name if chrome else None,
                           "pngs": [str(p) for p in pngs], "packet": str(packet)})
        else:
            if chrome:
                vision.update({
                    "rasterizer": Path(chrome).name,
                    "pngs": [],
                    "next": ("Slides could not all be rasterised, so no vision packet was written. "
                             "Review contact.html yourself."),
                })
            else:
                vision.update({
                    "rasterizer": None,
                    "pngs": [],
                    "next": ("No headless browser found. Review contact.html yourself, or set KEYFLOW_CHROME "
                             "to a Chrome/Chromium binary to get PNGs."),
                })

    problems = [f for f in findings if f["severity"] == "error"]
    problems += [f for f in asset_findings if f["severity"] == "error"]
    payload = {
        "keyx": str(keyx),
        "preview": str(preview.html_path),
        "contact_sheet": str(contact),
        "slides": preview.slide_count,
        "objects": preview.object_count,
        "unsupported": dict(preview.unsupported),
        "slides_report": findings,
        "audit": {"passed": report.passed, "errors": len(report.errors), "warnings": len(report.warnings)},
        "assets": {"findings": asset_findings,
                   "errors": sum(1 for f in asset_findings if f["severity"] == "error")},
        "vision": vision,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not problems and report.passed else 1


def _cmd_preview(args: argparse.Namespace) -> int:
    if getattr(args, "html", False):
        destination = Path(args.output_dir) / "preview.html"
        result = render_keyx_html(args.input, destination, title=args.title)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0
    pngs = export_slide_pngs(args.input, args.output_dir)
    print(json.dumps({"previews": [str(p) for p in pngs]}, ensure_ascii=False, indent=2))
    return 0


def _cmd_outline(args: argparse.Namespace) -> int:
    extracted = extract_outline_from_file(args.input, theme=args.theme, density=args.density)
    selected_key = "scene_graph" if args.stage1 else "draft_deck"
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(extracted[selected_key], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "draft_path": str(out_path),
                    "stage": "scene_graph" if args.stage1 else "paced_deck",
                    "source_summary": extracted["source_summary"],
                    "draft_validation": extracted["draft_validation"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(json.dumps(extracted, ensure_ascii=False, indent=2))
    return 0


def _cmd_pace(args: argparse.Namespace) -> int:
    raw = _load_json(args.input)
    val = validate_deck(raw)
    if not val.valid:
        print(json.dumps(val.to_dict(), ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    paced = pace_deck(raw, density=args.density, overwrite_existing=args.overwrite)
    paced_val = validate_deck(paced)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(paced, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            json.dumps(
                {
                    "output": str(out_path),
                    "frame_counts": {s["id"]: len(s.get("frames", [])) for s in paced.get("scenes", [])},
                    "validation": paced_val.to_dict(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(json.dumps(paced, ensure_ascii=False, indent=2))
    return 0 if paced_val.valid else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="keyflow",
        description="Compile progressive cognitive storyboards directly into native Apple Keynote (.keyx) decks.",
    )
    parser.add_argument("--version", action="version", version=f"keyflow {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_themes = sub.add_parser(
        "palettes",
        aliases=["themes"],
        help="List built-in palettes (the paint layer: colors and fonts).",
    )
    p_themes.set_defaults(func=_cmd_palettes)

    p_styles = sub.add_parser("styles", help="List built-in design systems (type scale, density, blueprints).")
    p_styles.set_defaults(func=_cmd_styles)

    p_style = sub.add_parser("style", help="Inspect a style, or stamp one of its blueprints into a scene skeleton.")
    style_sub = p_style.add_subparsers(dest="action", required=True)
    p_style_show = style_sub.add_parser("show", help="Print the style as JSON.")
    p_style_show.add_argument("style_id", help=f"Style id ({', '.join(sorted(STYLES))}).")
    p_style_show.set_defaults(func=_cmd_style)
    p_style_stamp = style_sub.add_parser("stamp", help="Write a scene skeleton from a blueprint.")
    p_style_stamp.add_argument("style_id", help="Style id.")
    p_style_stamp.add_argument("blueprint", nargs="?", help="Blueprint id (see `keyflow styles`).")
    p_style_stamp.add_argument("-o", "--output", help="Output storyboard JSON path (default: stdout).")
    p_style_stamp.add_argument("--scene-id", help="Scene id for the stamped scene.")
    p_style_stamp.set_defaults(func=_cmd_style)

    p_snip = sub.add_parser("snippets", help="List or inspect built-in freeform canvas scene snippets.")
    p_snip.add_argument("--show", help="Print the full scene JSON for a specific snippet ID.")
    p_snip.set_defaults(func=_cmd_snippets)

    p_val = sub.add_parser("validate", help="Validate a Stage 1 scene graph or Stage 2 storyboard JSON.")
    p_val.add_argument("-i", "--input", required=True, help="Path to storyboard JSON.")
    p_val.set_defaults(func=_cmd_validate)

    p_aud = sub.add_parser("audit", help="Run visual geometry, anchor stability, and overflow self-checks.")
    p_aud.add_argument("-i", "--input", required=True, help="Path to Stage 1 or Stage 2 storyboard JSON.")
    p_aud.add_argument("--strict", action="store_true", help="Treat visual warnings as failures.")
    p_aud.set_defaults(func=_cmd_audit)

    p_comp = sub.add_parser("compile", help="Compile a scene graph or storyboard JSON into a .keyx presentation.")
    p_comp.add_argument("-i", "--input", required=True, help="Path to storyboard JSON.")
    p_comp.add_argument("-o", "--output", required=True, help="Output .keyx path.")
    p_comp.add_argument(
        "--palette",
        "--theme",
        dest="theme",
        metavar="PALETTE",
        help=f"Override the style's palette ({', '.join(sorted(PALETTES))}) or a .json palette file.",
    )
    p_comp.add_argument("--preview-dir", help="Optional directory to export PNG slide previews via Keynote.")
    p_comp.add_argument("--overrides", help="Optional JSON patch file keyed by slide object identifier.")
    p_comp.add_argument("--asset-root", help="Directory for relative image paths (default: the storyboard's own directory).")
    p_comp.add_argument(
        "--fail-on-audit",
        action="store_true",
        help="Abort compilation when Tier 1 visual audit reports errors.",
    )
    p_comp.add_argument(
        "--strict",
        action="store_true",
        help="Treat visual audit warnings as errors and block compilation if any fail.",
    )
    p_comp.set_defaults(func=_cmd_compile)

    p_assets = sub.add_parser("assets", help="Inventory the deck's images, record a new one, or check provenance.")
    p_assets.add_argument("-i", "--input", required=True, help="Path to storyboard JSON.")
    p_assets.add_argument("--asset-root", help="Deck base directory (default: the storyboard's own directory).")
    p_assets.add_argument("--check", action="store_true", help="Exit non-zero when any finding is an error.")
    p_assets.add_argument("--add", help="Copy a bitmap into assets/ and record where it came from.")
    p_assets.add_argument("--kind", choices=["generated", "stock", "screenshot", "user", "diagram"], help="Origin of the added image.")
    p_assets.add_argument("--prompt", help="Prompt used to generate the image (required for --kind generated).")
    p_assets.add_argument("--model", help="Model that generated the image (required for --kind generated).")
    p_assets.add_argument("--source-url", help="Where a stock/otherwise sourced image came from.")
    p_assets.add_argument("--license", help="License or usage note for the image.")
    p_assets.add_argument("--name", help="Filename to use inside assets/ (default: the source filename).")
    p_assets.set_defaults(func=_cmd_assets)

    p_sample = sub.add_parser("sample", help="Compile only the first N scenes so a deck can be approved before it is finished.")
    p_sample.add_argument("-i", "--input", required=True, help="Path to storyboard JSON.")
    p_sample.add_argument("-n", "--count", type=int, default=3, help="How many slides to include (default 3).")
    p_sample.add_argument(
        "--slides",
        help="Comma-separated slide numbers to compile instead of the first N, e.g. 2,5,9. Takes precedence over -n.",
    )
    p_sample.add_argument("-o", "--output-dir", required=True, help="Directory for sample.keyx and sample.html.")
    p_sample.add_argument("--palette", "--theme", dest="theme", metavar="PALETTE",
                          help="Override the style's palette or point at a .json palette file.")
    p_sample.add_argument("--asset-root", help="Directory for relative image paths (default: the storyboard's own directory).")
    p_sample.add_argument("--title", help="Title for the HTML preview document.")
    p_sample.add_argument("--no-preview", action="store_true", help="Only write the .keyx, skip the HTML preview.")
    p_sample.set_defaults(func=_cmd_sample)

    p_verify = sub.add_parser("verify", help="Compile, render a whole-deck contact sheet, and report slide-level problems.")
    p_verify.add_argument("-i", "--input", required=True, help="Path to storyboard JSON.")
    p_verify.add_argument("-o", "--output-dir", required=True, help="Directory for deck.keyx, deck.html and contact.html.")
    p_verify.add_argument("--palette", "--theme", dest="theme", metavar="PALETTE",
                          help="Override the style's palette or point at a .json palette file.")
    p_verify.add_argument("--asset-root", help="Directory for relative image paths (default: the storyboard's own directory).")
    p_verify.add_argument("--title", help="Title for the preview and contact sheet.")
    p_verify.add_argument("--strict", action="store_true", help="Treat audit warnings as failures.")
    p_verify.add_argument(
        "--vision",
        action="store_true",
        help="Also rasterise one PNG per slide and write a vision packet (needs Chrome/Chromium; degrades to a note).",
    )
    p_verify.set_defaults(func=_cmd_verify)

    p_prev = sub.add_parser(
        "preview",
        help="Export slide previews from a .keyx file: PNGs via Keynote, or a self-contained HTML page.",
    )
    p_prev.add_argument("-i", "--input", required=True, help="Path to .keyx file.")
    p_prev.add_argument("-o", "--output-dir", required=True, help="Directory to write PNG slides or preview.html.")
    p_prev.add_argument(
        "--html",
        action="store_true",
        help="Render preview.html instead of Keynote PNGs; works on any OS without Keynote.",
    )
    p_prev.add_argument("--title", help="Optional title for the HTML preview document.")
    p_prev.set_defaults(func=_cmd_preview)

    p_out = sub.add_parser(
        "outline",
        help="Extract a semantic scene seed and paced empty-canvas placeholder deck from Markdown.",
    )
    p_out.add_argument("-i", "--input", required=True, help="Path to Markdown README or article.")
    p_out.add_argument("-o", "--output", help="Optional path to write the extracted JSON.")
    p_out.add_argument("--palette", "--theme", dest="theme", default="slate_dark", metavar="PALETTE",
                       help=f"Palette ({', '.join(sorted(PALETTES))}) or a .json palette file.")
    p_out.add_argument("--density", default="standard", choices=["standard", "compact"], help="Pacing density.")
    p_out.add_argument("--stage1", action="store_true", help="Write a semantic scene seed without visual objects or frames.")
    p_out.set_defaults(func=_cmd_outline)

    p_pace = sub.add_parser("pace", help="Stage 2: expand full-state scenes into progressive step-by-step frames.")
    p_pace.add_argument("-i", "--input", required=True, help="Path to Stage 1 scene graph JSON.")
    p_pace.add_argument("-o", "--output", help="Optional path to write the expanded storyboard JSON.")
    p_pace.add_argument("--density", default="standard", choices=["standard", "compact"], help="Pacing density.")
    p_pace.add_argument("--overwrite", action="store_true", help="Re-pace scenes that already define manual frames.")
    p_pace.set_defaults(func=_cmd_pace)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())

"""Minimal stdio JSON-RPC 2.0 MCP server for KeyFlow."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, TextIO

from keyflow import __version__
from keyflow.assets import check_assets, iter_image_refs
from keyflow.audit import audit_deck
from keyflow.compiler import compile_deck
from keyflow.exporter import export_slide_pngs
from keyflow.outline import extract_markdown_outline
from keyflow.pace import pace_deck
from keyflow.palettes import PALETTES
from keyflow.render.contact import build_contact_sheet, inspect_slides
from keyflow.render.html import render_keyx_html
from keyflow.sampling import select_slides
from keyflow.schema import validate_deck
from keyflow.snippets import list_snippets, load_builtin_snippet
from keyflow.styles import STYLES

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_palettes",
        "description": "List built-in palettes: the paint layer (colors and fonts) a style starts from. 'list_themes' is the legacy name.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_themes",
        "description": "Deprecated alias for list_palettes.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_styles",
        "description": "List built-in design systems: type scale, density budget, allowed primitives, blueprints and the palette each starts from.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "assets_report",
        "description": "Inventory the deck's bitmaps and report provenance problems: missing files, hash drift, generated images with no prompt, untracked files, low resolution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object."},
                "input_path": {"type": "string", "description": "Path to a storyboard JSON file (relative image paths resolve beside it)."},
            },
        },
    },
    {
        "name": "compile_sample",
        "description": "Compile only part of the deck so it can be judged before the rest exists: the first N slides, or the slides you name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object."},
                "input_path": {"type": "string", "description": "Path to a storyboard JSON file."},
                "count": {"type": "integer", "description": "How many slides from the start (default 3)."},
                "slides": {"type": "string", "description": "Comma-separated slide numbers, e.g. '2,5,9'. Wins over count."},
                "output_dir": {"type": "string", "description": "Directory for sample.keyx and sample.html."},
                "palette": {"type": "string", "description": "Optional palette override."},
                "title": {"type": "string", "description": "Title for the HTML preview."},
            },
            "required": ["output_dir"],
        },
    },
    {
        "name": "verify_deck",
        "description": "Compile the whole deck, write a contact sheet, and report what would embarrass us: empty slides, unreadable kinds, tiny type, asset problems.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object."},
                "input_path": {"type": "string", "description": "Path to a storyboard JSON file."},
                "output_dir": {"type": "string", "description": "Directory for deck.keyx, deck.html and contact.html."},
                "strict": {"type": "boolean", "default": False, "description": "Treat audit warnings as failures."},
                "palette": {"type": "string", "description": "Optional palette override."},
                "title": {"type": "string", "description": "Title for the preview and contact sheet."},
            },
            "required": ["output_dir"],
        },
    },
    {
        "name": "list_snippets",
        "description": "List built-in freeform canvas scene snippets, or return a specific snippet's starter scene JSON when 'name' is provided.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional snippet ID (e.g. 'chart_with_takeaway') to inspect its full scene JSON."}
            },
        },
    },
    {
        "name": "extract_outline",
        "description": "Extract a semantic scene seed and source relationships without choosing visual objects, plus a paced placeholder deck, from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Inline Markdown article text."},
                "input_path": {"type": "string", "description": "Path to a Markdown README/article file."},
                "palette": {"type": "string", "description": "Palette name or workspace .json palette path. Overrides the style's palette."},
                "theme": {"type": "string", "description": "Deprecated alias for palette."},
                "density": {"type": "string", "enum": ["standard", "compact"], "default": "standard"},
            },
        },
    },
    {
        "name": "pace_storyboard",
        "description": "Stage 2: Deterministically expand Stage 1 full-state scenes (without frames) into progressive step-by-step frames across all layouts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard": {"type": "object", "description": "Inline Stage 1 scene graph or storyboard JSON."},
                "input_path": {"type": "string", "description": "Path to a JSON file."},
                "output_path": {"type": "string", "description": "Optional path to save the paced storyboard JSON."},
                "density": {"type": "string", "enum": ["standard", "compact"], "default": "standard"},
                "overwrite": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "validate_storyboard",
        "description": "Validate a KeyFlow Stage 1 scene graph or Stage 2 storyboard JSON and return structured errors and density warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object."},
                "input_path": {"type": "string", "description": "Path to a storyboard JSON file."},
            },
        },
    },
    {
        "name": "audit_storyboard",
        "description": "Run deterministic visual self-checks (bounds, overlaps, cross-frame anchor stability, contrast, scale, overflow) with JSON fix hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object."},
                "input_path": {"type": "string", "description": "Path to a storyboard JSON file."},
                "strict": {"type": "boolean", "default": False, "description": "Treat visual warnings as errors."},
            },
        },
    },
    {
        "name": "compile_keyx",
        "description": "Compile a validated KeyFlow Stage 1 scene graph (auto-paced) or Stage 2 storyboard into a native .keyx file, returning visual audit summary and optional review_pngs.",
        "inputSchema": {
            "type": "object",
            "required": ["output_path"],
            "properties": {
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object."},
                "input_path": {"type": "string", "description": "Path to a storyboard JSON file."},
                "output_path": {"type": "string", "description": "Destination .keyx file path."},
                "palette": {"type": "string", "description": "Optional palette name or workspace .json palette path."},
                "theme": {"type": "string", "description": "Deprecated alias for palette."},
                "overrides": {
                    "oneOf": [{"type": "object"}, {"type": "string"}],
                    "description": "Optional per-object override patch dict or workspace .json path.",
                },
                "preview_dir": {"type": "string", "description": "Optional directory to export PNG previews via Keynote."},
                "fail_on_audit": {
                    "type": "boolean",
                    "default": False,
                    "description": "Abort compilation (compiled: false) when Tier 1 visual audit reports errors.",
                },
                "strict": {
                    "type": "boolean",
                    "default": False,
                    "description": "Treat visual warnings as errors and block compilation if audit fails.",
                },
            },
        },
    },
    {
        "name": "preview_keyx",
        "description": "Export PNG slide previews from an existing .keyx file using macOS Keynote.",
        "inputSchema": {
            "type": "object",
            "required": ["input_path", "output_dir"],
            "properties": {
                "input_path": {"type": "string"},
                "output_dir": {"type": "string"},
            },
        },
    },
]


MAX_INPUT_BYTES: int = 2 * 1024 * 1024
MAX_JSON_DEPTH: int = 32
MAX_JSON_NODES: int = 20_000


def _resolve_workspace_root(workspace_root: str | Path | None = None) -> Path | None:
    raw = workspace_root if workspace_root is not None else os.environ.get("KEYFLOW_MCP_WORKSPACE")
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def _check_path(raw_path: str | Path, workspace_root: Path | None) -> Path:
    """Resolve a path consistently within workspace_root (rejecting traversal and symlink escapes)."""
    candidate = Path(raw_path).expanduser()
    if workspace_root is not None and not candidate.is_absolute():
        candidate = workspace_root / candidate
    resolved = candidate.resolve()
    if workspace_root is not None and not resolved.is_relative_to(workspace_root):
        raise ValueError(f"Path '{raw_path}' is outside allowed workspace root '{workspace_root}'.")
    return resolved


def _validate_json_limits(
    obj: Any,
    *,
    max_depth: int = MAX_JSON_DEPTH,
    max_nodes: int = MAX_JSON_NODES,
) -> Any:
    """Guard against deeply nested or oversized JSON payloads before validation/compilation."""
    stack: list[tuple[Any, int]] = [(obj, 1)]
    seen_nodes = 0
    while stack:
        cur, depth = stack.pop()
        if depth > max_depth:
            raise ValueError(f"JSON nesting depth exceeds maximum allowed ({max_depth}).")
        seen_nodes += 1
        if seen_nodes > max_nodes:
            raise ValueError(f"JSON node count exceeds maximum allowed ({max_nodes}).")
        if isinstance(cur, dict):
            for v in cur.values():
                stack.append((v, depth + 1))
        elif isinstance(cur, list):
            for v in cur:
                stack.append((v, depth + 1))
    return obj


def _read_text_safe(raw_path: str | Path, workspace_root: Path | None) -> tuple[Path, str]:
    path = _check_path(raw_path, workspace_root)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    size = path.stat().st_size
    if size > MAX_INPUT_BYTES:
        raise ValueError(f"Input file '{path.name}' ({size} bytes) exceeds {MAX_INPUT_BYTES} byte limit.")
    return path, path.read_text(encoding="utf-8")


def _read_json_safe(raw_path: str | Path, workspace_root: Path | None) -> dict[str, Any]:
    path, text = _read_text_safe(raw_path, workspace_root)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in '{path.name}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object in '{path.name}'.")
    return _validate_json_limits(data)


def _check_palette_ref(value: Any, workspace_root: Path | None) -> None:
    """Ensure external .json palette references stay inside workspace_root in MCP calls."""
    name = value
    if isinstance(value, dict):
        name = value.get("preset")
    if not isinstance(name, str) or not name.strip() or name in PALETTES:
        return
    _check_path(name, workspace_root)


def _asset_base(args: dict[str, Any], root: Path | None) -> Path:
    """Where relative image paths resolve from: the storyboard's own directory."""
    if args.get("input_path"):
        return Path(str(args["input_path"])).expanduser().resolve().parent
    return root or Path.cwd()


def _load_storyboard(args: dict[str, Any], workspace_root: Path | None = None) -> dict[str, Any]:
    if "storyboard" in args and isinstance(args["storyboard"], dict):
        data = _validate_json_limits(args["storyboard"])
        _check_palette_ref(data.get("palette"), workspace_root)
        _check_palette_ref(data.get("theme"), workspace_root)
        return data
    if "input_path" in args and args["input_path"]:
        data = _read_json_safe(args["input_path"], workspace_root)
        _check_palette_ref(data.get("palette"), workspace_root)
        _check_palette_ref(data.get("theme"), workspace_root)
        return data
    raise ValueError("Provide either 'storyboard' or 'input_path'.")


def dispatch_tool(
    name: str,
    args: dict[str, Any],
    *,
    workspace_root: str | Path | None = None,
) -> dict[str, Any]:
    """Execute one MCP tool call and return a JSON-serializable result."""
    root = _resolve_workspace_root(workspace_root)

    if name in ("list_palettes", "list_themes"):
        return {
            "themes": {
                k: {"description": v.description, "font_title": v.font_title, "font_body": v.font_body}
                for k, v in PALETTES.items()
            }
        }

    if name == "list_snippets":
        snippet_name = args.get("name")
        if snippet_name is not None and str(snippet_name) != "":
            return {"snippet": str(snippet_name), "scene": load_builtin_snippet(str(snippet_name))}
        return {"snippets": list_snippets()}

    if name == "extract_outline":
        theme = args.get("theme", "slate_dark")
        _check_palette_ref(theme, root)
        density = args.get("density", "standard")
        if "markdown" in args and isinstance(args["markdown"], str):
            md_text = args["markdown"]
            if len(md_text.encode("utf-8")) > MAX_INPUT_BYTES:
                raise ValueError(f"Inline markdown exceeds {MAX_INPUT_BYTES} byte limit.")
            return extract_markdown_outline(md_text, theme=theme, density=density)
        if "input_path" in args and args["input_path"]:
            _, md_text = _read_text_safe(args["input_path"], root)
            return extract_markdown_outline(md_text, theme=theme, density=density)
        raise ValueError("Provide either 'markdown' or 'input_path'.")

    if name == "pace_storyboard":
        raw = _load_storyboard(args, root)
        val = validate_deck(raw)
        if not val.valid:
            return {"paced": False, **val.to_dict()}
        paced = pace_deck(
            raw,
            density=args.get("density", "standard"),
            overwrite_existing=bool(args.get("overwrite", False)),
        )
        paced_val = validate_deck(paced)
        if not paced_val.valid:
            return {
                "paced": False,
                "storyboard": paced,
                "validation": paced_val.to_dict(),
                **paced_val.to_dict(),
            }
        if args.get("output_path"):
            out_path = _check_path(args["output_path"], root)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(paced, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "paced": True,
            "storyboard": paced,
            "validation": paced_val.to_dict(),
        }

    if name == "validate_storyboard":
        raw = _load_storyboard(args, root)
        return validate_deck(raw).to_dict()

    if name == "audit_storyboard":
        raw = _load_storyboard(args, root)
        return audit_deck(
            raw,
            strict=bool(args.get("strict", False)),
        ).to_dict()

    if name == "compile_keyx":
        raw = _load_storyboard(args, root)
        val = validate_deck(raw)
        if not val.valid:
            return {"compiled": False, **val.to_dict()}
        strict = bool(args.get("strict", False))
        fail_on_audit = bool(args.get("fail_on_audit", False)) or strict
        report = audit_deck(raw, strict=strict)
        if fail_on_audit and not report.passed:
            return {
                "compiled": False,
                "error": "Visual audit failed.",
                "audit": report.to_dict(),
            }
        out_dest = _check_path(args["output_path"], root)
        preview_dest = _check_path(args["preview_dir"], root) if args.get("preview_dir") else None
        theme_override = args.get("theme")
        _check_palette_ref(theme_override, root)
        raw_overrides = args.get("overrides")
        eff_overrides: dict[str, Any] | None = None
        if isinstance(raw_overrides, dict):
            eff_overrides = _validate_json_limits(raw_overrides)
        elif isinstance(raw_overrides, str) and raw_overrides.strip():
            eff_overrides = _read_json_safe(raw_overrides, root)
        out = compile_deck(
            raw,
            out_dest,
            theme_override=theme_override,
            overrides=eff_overrides,
            asset_root=(Path(args["input_path"]).resolve().parent if args.get("input_path") else root),
        )
        pngs: list[Path] | None = None
        if preview_dest is not None:
            pngs = export_slide_pngs(out, preview_dest)
        result: dict[str, Any] = {
            "compiled": True,
            "output_path": str(out),
            "warnings": val.warnings,
            "audit": report.to_dict(preview_paths=pngs),
        }
        if pngs is not None:
            result["previews"] = [str(p) for p in pngs]
        return result

    if name == "preview_keyx":
        in_path = _check_path(args["input_path"], root)
        out_dir = _check_path(args["output_dir"], root)
        pngs = export_slide_pngs(in_path, out_dir)
        return {"previews": [str(p) for p in pngs]}

    if name == "list_styles":
        return {
            "styles": {
                spec.id: {
                    "name": spec.name,
                    "palette": spec.palette,
                    "type_scale": list(spec.type_scale),
                    "best_for": spec.best_for,
                    "visual_direction": spec.visual_direction,
                    "blueprints": [bp.id for bp in spec.blueprints],
                }
                for spec in STYLES.values()
            }
        }

    if name == "assets_report":
        raw = _load_storyboard(args, root)
        base = _asset_base(args, root)
        findings = check_assets(raw, base)
        return {
            "assets_dir": str(base / "assets"),
            "images": iter_image_refs(raw),
            "findings": findings,
            "errors": sum(1 for f in findings if f["severity"] == "error"),
            "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        }

    if name == "compile_sample":
        raw = _load_storyboard(args, root)
        out_dir = _check_path(args["output_dir"], root)
        paced = pace_deck(raw, overwrite_existing=False)
        try:
            sliced, chosen, total = select_slides(
                paced, count=args.get("count"), slides=args.get("slides")
            )
        except ValueError as exc:
            return {"compiled": False, "error": str(exc)}
        val = validate_deck(sliced)
        if not val.valid:
            return {"compiled": False, **val.to_dict()}
        out_dir.mkdir(parents=True, exist_ok=True)
        keyx = out_dir / "sample.keyx"
        palette_override = args.get("palette") or args.get("theme")
        _check_palette_ref(palette_override, root)
        compile_deck(
            sliced,
            keyx,
            theme_override=palette_override,
            asset_root=_asset_base(args, root),
        )
        preview = render_keyx_html(keyx, out_dir / "sample.html", title=args.get("title"))
        return {
            "compiled": True,
            "keyx": str(keyx),
            "preview": str(preview.html_path),
            "slides": len(chosen),
            "of_slides": total,
            "selected": chosen,
            "warnings": val.warnings,
        }

    if name == "verify_deck":
        raw = _load_storyboard(args, root)
        val = validate_deck(raw)
        if not val.valid:
            return {"passed": False, **val.to_dict()}
        out_dir = _check_path(args["output_dir"], root)
        out_dir.mkdir(parents=True, exist_ok=True)
        asset_findings = check_assets(raw, _asset_base(args, root))
        keyx = out_dir / "deck.keyx"
        palette_override = args.get("palette") or args.get("theme")
        _check_palette_ref(palette_override, root)
        compile_deck(raw, keyx, theme_override=palette_override, asset_root=_asset_base(args, root))
        preview = render_keyx_html(keyx, out_dir / "deck.html", title=args.get("title"))
        findings = inspect_slides(keyx)
        contact = build_contact_sheet(preview.html_path, out_dir / "contact.html", title=args.get("title"))
        report = audit_deck(raw, strict=bool(args.get("strict", False)))
        errors = [f for f in findings if f["severity"] == "error"]
        errors += [f for f in asset_findings if f["severity"] == "error"]
        return {
            "passed": not errors and report.passed,
            "keyx": str(keyx),
            "preview": str(preview.html_path),
            "contact_sheet": str(contact),
            "slides": preview.slide_count,
            "objects": preview.object_count,
            "slide_findings": findings,
            "asset_findings": asset_findings,
            "audit": report.to_dict(),
        }

    raise ValueError(f"Unknown tool: {name}")


def handle_request(
    req: dict[str, Any],
    *,
    workspace_root: str | Path | None = None,
) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 request line."""
    method = req.get("method")
    req_id = req.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "keyflow-mcp", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method and method.startswith("notifications/"):
        return None
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}
    if method == "resources/templates/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params", {})
        tool_name = params.get("name", "")
        tool_args = params.get("arguments", {}) or {}
        try:
            payload = dispatch_tool(tool_name, tool_args, workspace_root=workspace_root)
            is_error = (
                payload.get("compiled") is False
                or payload.get("paced") is False
                or payload.get("valid") is False
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": is_error,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main(
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    *,
    argv: list[str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="keyflow-mcp", add_help=True)
    parser.add_argument(
        "--workspace",
        default=None,
        help="Optional root directory restricting file read/write paths for MCP calls.",
    )
    parsed_args, _ = parser.parse_known_args(argv if argv is not None else ([] if stdin is not None else None))
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    for line in in_stream:
        line = line.strip()
        if not line:
            continue
        if len(line.encode("utf-8")) > MAX_INPUT_BYTES:
            resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": f"Invalid Request: line exceeds {MAX_INPUT_BYTES} byte limit"},
            }
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc.msg}"},
            }
        else:
            if not isinstance(req, dict):
                resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Invalid Request: expected JSON object"},
                }
            else:
                resp = handle_request(req, workspace_root=parsed_args.workspace)
        if resp is not None:
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

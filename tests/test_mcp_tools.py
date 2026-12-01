"""MCP tool parity: the server exposes what the CLI can do."""

from __future__ import annotations

import json
from pathlib import Path

from keyflow.mcp_server import TOOLS, dispatch_tool, handle_request


def _tool_names() -> set[str]:
    return {tool["name"] for tool in TOOLS}


def _deck() -> dict:
    return {
        "title": "MCP", "style": "slate_dark",
        "scenes": [{
            "id": "s", "title": "MCP", "layout": "canvas", "show_title": False,
            "objects": [{
                "id": "h", "kind": "textbox", "step": 1, "text": "标题", "font_size": 58,
                "align": "left", "geometry": {"x": 0.06, "y": 0.1, "width": 0.6, "height": 0.12},
            }],
        }],
    }


def test_cli_capabilities_are_reachable_over_mcp() -> None:
    names = _tool_names()
    assert {"list_palettes", "list_styles", "assets_report", "compile_sample", "verify_deck"} <= names


def test_list_styles_returns_the_type_scale_and_blueprints() -> None:
    result = dispatch_tool("list_styles", {})
    styles = result["styles"]
    assert "slate_dark" in styles
    assert styles["slate_dark"]["type_scale"] == [92.0, 58.0, 40.0, 28.0, 22.0, 18.0]
    assert styles["slate_dark"]["palette"] == "slate_dark"
    assert styles["slate_dark"]["blueprints"]


def test_list_palettes_keeps_the_legacy_alias() -> None:
    new = dispatch_tool("list_palettes", {})
    old = dispatch_tool("list_themes", {})
    assert new == old
    assert "slate_dark" in new["themes"]


def test_compile_sample_picks_slides(tmp_path: Path) -> None:
    result = dispatch_tool(
        "compile_sample",
        {"storyboard": _deck(), "count": 1, "output_dir": str(tmp_path)},
        workspace_root=tmp_path,
    )
    assert result["compiled"] is True
    assert result["selected"] == [1]
    assert Path(result["keyx"]).is_file()
    assert Path(result["preview"]).is_file()


def test_compile_sample_reports_a_bad_slide_number(tmp_path: Path) -> None:
    result = dispatch_tool(
        "compile_sample",
        {"storyboard": _deck(), "slides": "4", "output_dir": str(tmp_path)},
        workspace_root=tmp_path,
    )
    assert result["compiled"] is False
    assert "out of range" in result["error"]


def test_verify_deck_writes_a_contact_sheet(tmp_path: Path) -> None:
    result = dispatch_tool(
        "verify_deck",
        {"storyboard": _deck(), "output_dir": str(tmp_path)},
        workspace_root=tmp_path,
    )
    assert result["passed"] is True
    assert Path(result["contact_sheet"]).is_file()
    assert result["slides"] == 1


def test_assets_report_flags_a_missing_bitmap(tmp_path: Path) -> None:
    deck = _deck()
    deck["scenes"][0]["objects"].append({
        "id": "hero", "kind": "image", "step": 1,
        "image": {"src": "assets/missing.png", "fit": "fill"},
        "geometry": {"x": 0.5, "y": 0.1, "width": 0.4, "height": 0.3},
    })
    source = tmp_path / "deck.json"
    source.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")

    result = dispatch_tool("assets_report", {"input_path": str(source)}, workspace_root=tmp_path)
    assert result["errors"] == 1
    assert result["findings"][0]["code"] == "missing_asset"


def test_tools_are_listed_over_json_rpc() -> None:
    response = handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert response is not None
    listed = {tool["name"] for tool in response["result"]["tools"]}
    assert _tool_names() == listed

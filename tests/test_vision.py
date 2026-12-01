"""Vision handoff: rasterising slides and the packet that says who should look."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from keyflow.cli import main as cli_main
from keyflow.render import raster


def _one_slide_deck() -> dict:
    return {
        "title": "Vision", "style": "slate_dark",
        "scenes": [{
            "id": "s", "title": "s", "layout": "canvas", "show_title": False,
            "objects": [
                {"id": "h", "kind": "textbox", "step": 1, "text": "标题", "font_size": 58,
                 "align": "left", "geometry": {"x": 0.06, "y": 0.1, "width": 0.6, "height": 0.12}},
                {"id": "c", "kind": "card", "step": 1, "label": "卡片", "metric": "1",
                 "geometry": {"x": 0.06, "y": 0.34, "width": 0.28, "height": 0.24}},
            ],
        }],
    }


def test_find_rasterizer_honours_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = tmp_path / "chrome"
    fake.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("KEYFLOW_CHROME", str(fake))
    assert raster.find_rasterizer() == str(fake)


def test_rasterize_returns_none_without_a_browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(raster, "find_rasterizer", lambda: None)
    preview = tmp_path / "deck.html"
    preview.write_text("<section class=\"slide\" style=\"width:10px;height:10px\"></section>", encoding="utf-8")
    assert raster.rasterize_slides(preview, tmp_path / "out") is None


def test_vision_packet_lists_slides_and_checks(tmp_path: Path) -> None:
    pngs = []
    for i in (1, 2):
        p = tmp_path / f"slide_{i:02d}.png"
        p.write_bytes(b"\x89PNG\r\n\x1a\n")
        pngs.append(p)
    packet = raster.write_vision_packet(tmp_path, pngs, title="Demo", contact_sheet=tmp_path / "contact.html")

    manifest = json.loads(packet.read_text(encoding="utf-8"))
    assert len(manifest["slides"]) == 2
    assert manifest["checks"] == list(raster.VISION_CHECKS)
    assert "vision tool" in manifest["how_to_use"]
    assert (tmp_path / "vision.md").is_file()
    assert "- [ ]" in (tmp_path / "vision.md").read_text(encoding="utf-8")


def test_verify_reports_vision_state_without_a_browser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_one_slide_deck(), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(raster, "find_rasterizer", lambda: None)

    assert cli_main(["verify", "-i", str(src), "-o", str(tmp_path / "out"), "--vision"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["vision"]["requested"] is True
    assert payload["vision"]["rasterizer"] is None
    assert payload["vision"]["pngs"] == []
    assert "contact.html" in payload["vision"]["next"]


@pytest.mark.skipif(raster.find_rasterizer() is None, reason="no headless browser available")
def test_verify_rasterises_when_a_browser_exists(tmp_path: Path, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_one_slide_deck(), ensure_ascii=False), encoding="utf-8")

    assert cli_main(["verify", "-i", str(src), "-o", str(tmp_path / "out"), "--vision"]) == 0
    payload = json.loads(capsys.readouterr().out)

    pngs = payload["vision"]["pngs"]
    assert pngs and Path(pngs[0]).is_file()
    packet = json.loads(Path(payload["vision"]["packet"]).read_text(encoding="utf-8"))
    assert len(packet["slides"]) == len(pngs)


def test_a_partial_raster_packet_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Half a packet would read as "reviewed everything" while covering less."""
    preview = tmp_path / "deck.html"
    preview.write_text(
        "<style>.slide{width:10px;height:10px}</style>"
        "<section class=\"slide\"></section><section class=\"slide\"></section>",
        encoding="utf-8",
    )

    calls: list[int] = []

    def fake_run(args: list[str], **kwargs: object):
        calls.append(1)
        target = next(arg for arg in args if str(arg).startswith("--screenshot="))
        if len(calls) == 1:  # first slide renders, second never does
            Path(target.split("=", 1)[1]).write_bytes(b"\x89PNG\r\n\x1a\n")

    monkeypatch.setattr(raster, "find_rasterizer", lambda: "/usr/bin/true")
    monkeypatch.setattr(raster.subprocess, "run", fake_run)

    assert raster.rasterize_slides(preview, tmp_path / "out") is None

"""Asset provenance: every bitmap says where it came from, or the deck says so out loud."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import pytest

from keyflow.assets import add_asset, check_assets, image_size, iter_image_refs, load_manifest
from keyflow.cli import main as cli_main


def _png(width: int = 1600, height: int = 900, color: tuple[int, int, int] = (40, 70, 200)) -> bytes:
    raw = b"".join(b"\x00" + bytes(color) * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _deck(src: str = "assets/hero.png") -> dict:
    return {
        "title": "Assets", "palette": "slate_dark",
        "scenes": [{
            "id": "s1", "title": "s", "layout": "canvas", "show_title": False,
            "objects": [{"id": "hero", "kind": "image", "step": 1,
                         "image": {"src": src, "fit": "fill"},
                         "geometry": {"x": 0.05, "y": 0.1, "width": 0.5, "height": 0.4}}],
        }],
    }


def _codes(findings: list[dict]) -> list[str]:
    return [f["code"] for f in findings]


def test_iter_image_refs_finds_nested_src() -> None:
    assert iter_image_refs(_deck("hero.png")) == [{"scene": "s1", "object": "hero", "src": "hero.png"}]


def test_add_asset_copies_and_records(tmp_path: Path) -> None:
    source = tmp_path / "hero.png"
    source.write_bytes(_png())
    entry, src = add_asset(tmp_path, source, kind="generated", prompt="a dark blue gradient",
                           model="gpt-image-1")

    assert src == "assets/hero.png"
    assert (tmp_path / "assets/hero.png").is_file()
    assert entry.sha256 and entry.bytes > 0
    manifest = load_manifest(tmp_path)
    assert manifest["assets"][0]["prompt"] == "a dark blue gradient"
    assert check_assets(_deck(), tmp_path) == []


def test_generated_asset_without_prompt_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "hero.png"
    source.write_bytes(_png())
    with pytest.raises(ValueError, match="prompt and the model"):
        add_asset(tmp_path, source, kind="generated", model="gpt-image-1")


def test_missing_asset_is_an_error(tmp_path: Path) -> None:
    findings = check_assets(_deck(), tmp_path)
    assert _codes(findings) == ["missing_asset"]
    assert findings[0]["severity"] == "error"


def test_untracked_asset_is_a_warning(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/hero.png").write_bytes(_png())
    findings = check_assets(_deck(), tmp_path)
    assert _codes(findings) == ["untracked_asset"]
    assert findings[0]["severity"] == "warning"


def test_replaced_asset_is_an_error(tmp_path: Path) -> None:
    source = tmp_path / "hero.png"
    source.write_bytes(_png())
    add_asset(tmp_path, source, kind="stock", source_url="https://example.com/hero")
    (tmp_path / "assets/hero.png").write_bytes(_png(color=(200, 40, 40)))

    findings = check_assets(_deck(), tmp_path)
    assert _codes(findings) == ["asset_changed"]
    assert findings[0]["severity"] == "error"


def test_orphan_manifest_entry_is_reported(tmp_path: Path) -> None:
    source = tmp_path / "hero.png"
    source.write_bytes(_png())
    add_asset(tmp_path, source, kind="user")
    (tmp_path / "assets/hero.png").unlink()

    findings = check_assets(_deck("assets/other.png"), tmp_path)
    codes = _codes(findings)
    assert "missing_asset" in codes and "orphan_manifest_entry" in codes


def test_assets_cli_and_verify_surface_the_same_error(tmp_path: Path) -> None:
    deck = tmp_path / "deck.json"
    deck.write_text(json.dumps(_deck(), ensure_ascii=False), encoding="utf-8")

    assert cli_main(["assets", "-i", str(deck), "--check"]) == 1

    verifier = cli_main(["verify", "-i", str(deck), "-o", str(tmp_path / "out")])
    assert verifier == 1


def test_image_size_reads_png_and_jpeg_headers() -> None:
    assert image_size(_png(width=320, height=180)) == (320, 180)

    sof = b"\x08" + struct.pack(">HH", 180, 320) + b"\x03" + b"\x00" * 9
    jpeg = b"\xff\xd8" + b"\xff\xc0" + struct.pack(">H", 17) + sof
    assert image_size(jpeg) == (320, 180)


def test_image_size_ignores_unknown_payloads() -> None:
    assert image_size(b"not an image") is None


def test_upscaled_bitmap_warns(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/hero.png").write_bytes(_png(width=320, height=180))

    findings = check_assets(_deck(), tmp_path)
    low = [f for f in findings if f["code"] == "low_resolution"]
    assert len(low) == 1
    assert low[0]["severity"] == "warning"
    assert low[0]["intrinsic"] == [320, 180]
    assert low[0]["placed"] == [960, 432]
    assert "3.0× upscale" in low[0]["message"]


def test_native_sized_bitmap_is_quiet(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/hero.png").write_bytes(_png(width=1600, height=900))

    assert [f for f in check_assets(_deck(), tmp_path) if f["code"] == "low_resolution"] == []


def test_low_resolution_is_a_warning_not_a_failure(tmp_path: Path, capsys) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/hero.png").write_bytes(_png(width=160, height=90))
    source = tmp_path / "hero.png"
    source.write_bytes(_png(width=160, height=90))
    add_asset(tmp_path, source, kind="user")

    deck = tmp_path / "deck.json"
    deck.write_text(json.dumps(_deck(), ensure_ascii=False), encoding="utf-8")
    assert cli_main(["verify", "-i", str(deck), "-o", str(tmp_path / "out")]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [f["code"] for f in payload["assets"]["findings"]] == ["low_resolution"]

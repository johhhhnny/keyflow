"""Image assets: where every bitmap came from, and whether it is still what it was.

KeyFlow can embed bitmaps, so the honest question is no longer "can we render a
hero image" but "where did this image come from". Generated, stock, screenshot
and hand-supplied pictures all look the same once they are bytes, and a deck
that cannot say which is which is a deck nobody can defend.

So every image gets a manifest entry: sha256, size, origin, and for generated
ones the prompt and model. Check mode then answers the questions that matter --
does the file exist, is it still the file we hashed, and does a generated image
actually record how it was made.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable

from keyflow.tokens import SLIDE_HEIGHT, SLIDE_WIDTH

ASSET_KINDS = ("generated", "stock", "screenshot", "user", "diagram")
MANIFEST_NAME = "manifest.json"
ASSET_DIR = "assets"

_DATA_URI = re.compile(r"^data:(?P<mime>image/[\w.+-]+);base64,(?P<payload>.+)$", re.DOTALL | re.IGNORECASE)


@dataclass(slots=True)
class AssetEntry:
    """One bitmap the deck depends on."""

    src: str
    sha256: str
    bytes: int
    kind: str
    added: str
    prompt: str | None = None
    model: str | None = None
    source_url: str | None = None
    license: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}


def manifest_path(base_dir: str | Path) -> Path:
    return Path(base_dir) / ASSET_DIR / MANIFEST_NAME


def load_manifest(base_dir: str | Path) -> dict[str, Any]:
    path = manifest_path(base_dir)
    if not path.is_file():
        return {"version": 1, "assets": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("assets", [])
    return data


def save_manifest(base_dir: str | Path, manifest: dict[str, Any]) -> Path:
    path = manifest_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def image_size(payload: bytes) -> tuple[int, int] | None:
    """Pixel size of a PNG/GIF/JPEG/WebP, read from the header. ``None`` if unknown.

    KeyFlow has no imaging dependency, so this parses the few bytes that carry
    the dimensions instead of decoding anything.
    """
    import struct

    if payload[:8] == b"\x89PNG\r\n\x1a\n" and payload[12:16] == b"IHDR":
        return struct.unpack(">II", payload[16:24])
    if payload[:6] in (b"GIF87a", b"GIF89a"):
        width, height = struct.unpack("<HH", payload[6:10])
        return width, height
    if payload[:2] == b"\xff\xd8":  # JPEG: walk segments until a Start Of Frame
        index = 2
        while index + 9 < len(payload):
            if payload[index] != 0xFF:
                index += 1
                continue
            marker = payload[index + 1]
            if marker in (0xD8, 0xD9):
                index += 2
                continue
            length = struct.unpack(">H", payload[index + 2:index + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                height, width = struct.unpack(">HH", payload[index + 5:index + 9])
                return width, height
            index += 2 + length
        return None
    if payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        chunk = payload[12:16]
        if chunk == b"VP8X":
            width = 1 + int.from_bytes(payload[24:27], "little")
            height = 1 + int.from_bytes(payload[27:30], "little")
            return width, height
        if chunk == b"VP8 ":
            width, height = struct.unpack("<HH", payload[26:30])
            return width & 0x3FFF, height & 0x3FFF
    return None


def _placed_px(obj: dict[str, Any]) -> tuple[float, float] | None:
    geometry = obj.get("geometry")
    if not isinstance(geometry, dict):
        return None
    try:
        return float(geometry["width"]) * SLIDE_WIDTH, float(geometry["height"]) * SLIDE_HEIGHT
    except (KeyError, TypeError, ValueError):
        return None


def iter_image_refs(deck: dict[str, Any]) -> list[dict[str, str]]:
    """Every ``image.src`` in the deck, with the scene/object that asked for it."""
    refs: list[dict[str, str]] = []
    for scene in deck.get("scenes") or []:
        for obj in scene.get("objects") or []:
            image = obj.get("image")
            if isinstance(image, dict) and image.get("src"):
                refs.append({
                    "scene": str(scene.get("id", "")),
                    "object": str(obj.get("id", "")),
                    "src": str(image["src"]),
                })
    return refs


def add_asset(
    base_dir: str | Path,
    source: str | Path,
    *,
    kind: str,
    prompt: str | None = None,
    model: str | None = None,
    source_url: str | None = None,
    license: str | None = None,
    name: str | None = None,
) -> tuple[AssetEntry, str]:
    """Copy a bitmap into ``assets/`` and record where it came from.

    Returns the entry and the ``src`` value a scene should use for it.
    """
    if kind not in ASSET_KINDS:
        raise ValueError(f"Unknown asset kind '{kind}'. Expected one of: {', '.join(ASSET_KINDS)}.")
    if kind == "generated" and not (prompt and model):
        raise ValueError("Generated assets must record the prompt and the model that produced them.")

    base = Path(base_dir)
    src_path = Path(source).expanduser()
    if not src_path.is_file():
        raise ValueError(f"Asset file not found: {src_path}.")

    payload = src_path.read_bytes()
    target_dir = base / ASSET_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    target_name = name or src_path.name
    target = target_dir / target_name
    if target.resolve() != src_path.resolve():
        shutil.copy2(src_path, target)

    entry = AssetEntry(
        src=f"{ASSET_DIR}/{target_name}",
        sha256=_sha256(payload),
        bytes=len(payload),
        kind=kind,
        added=date.today().isoformat(),
        prompt=prompt,
        model=model,
        source_url=source_url,
        license=license,
    )
    manifest = load_manifest(base)
    manifest["assets"] = [a for a in manifest["assets"] if a.get("src") != entry.src] + [entry.to_dict()]
    save_manifest(base, manifest)
    return entry, entry.src


def _inline_entry(src: str) -> AssetEntry | None:
    match = _DATA_URI.match(src.strip())
    if not match:
        return None
    try:
        payload = base64.b64decode(match.group("payload"), validate=True)
    except (ValueError, base64.binascii.Error):  # type: ignore[attr-defined]
        return None
    digest = _sha256(payload)
    return AssetEntry(src=f"inline:{digest[:12]}", sha256=digest, bytes=len(payload), kind="user", added="")


def _image_bytes(src: str, base_dir: Path) -> bytes | None:
    match = _DATA_URI.match(src.strip())
    if match:
        try:
            return base64.b64decode(match.group("payload"), validate=True)
        except (ValueError, base64.binascii.Error):  # type: ignore[attr-defined]
            return None
    path = (base_dir / src).expanduser()
    return path.read_bytes() if path.is_file() else None


def check_resolution(deck: dict[str, Any], base_dir: str | Path) -> list[dict[str, Any]]:
    """Warn when a bitmap is stretched beyond its own pixels.

    A slide is 1920×1080, so a picture placed across half the canvas needs about
    960 px of real width. Below that it is being upscaled and will read as soft,
    which no amount of styling hides.
    """
    base = Path(base_dir)
    findings: list[dict[str, Any]] = []
    for scene in deck.get("scenes") or []:
        for obj in scene.get("objects") or []:
            image = obj.get("image")
            if not isinstance(image, dict) or not image.get("src"):
                continue
            placed = _placed_px(obj)
            size = image_size(_image_bytes(str(image["src"]), base) or b"")
            if placed is None or size is None:
                continue
            ratio = min(size[0] / placed[0], size[1] / placed[1])
            if ratio >= 1.0:
                continue
            findings.append({
                "severity": "warning",
                "code": "low_resolution",
                "target": f"{scene.get('id', '')}/{obj.get('id', '')}",
                "message": (
                    f"'{image['src']}' is placed at {round(placed[0])}×{round(placed[1])} px "
                    f"but the file is {size[0]}×{size[1]} px ({1 / ratio:.1f}× upscale); it will look soft."
                ),
                "intrinsic": [size[0], size[1]],
                "placed": [round(placed[0]), round(placed[1])],
            })
    return findings


def check_assets(deck: dict[str, Any], base_dir: str | Path) -> list[dict[str, Any]]:
    """Findings about the deck's bitmaps: missing, drifted, or unexplained."""
    base = Path(base_dir)
    manifest = load_manifest(base)
    by_src = {str(a.get("src")): a for a in manifest.get("assets", [])}
    findings: list[dict[str, Any]] = []
    seen: set[str] = set()

    for ref in iter_image_refs(deck):
        src = ref["src"]
        target = f"{ref['scene']}/{ref['object']}"
        inline = _inline_entry(src)
        if inline is not None:
            if inline.sha256 not in {a.get("sha256") for a in manifest.get("assets", [])}:
                findings.append({
                    "severity": "warning",
                    "code": "inline_without_provenance",
                    "target": target,
                    "message": (
                        f"Object '{ref['object']}' embeds an image inline with no manifest entry; "
                        "nobody can tell where it came from."
                    ),
                })
            continue

        path = (base / src).expanduser()
        if not path.is_file():
            findings.append({
                "severity": "error",
                "code": "missing_asset",
                "target": target,
                "message": f"Object '{ref['object']}' points at '{src}', which does not exist.",
            })
            continue

        digest = _sha256(path.read_bytes())
        entry = by_src.get(src)
        seen.add(src)
        if entry is None:
            findings.append({
                "severity": "warning",
                "code": "untracked_asset",
                "target": target,
                "message": (
                    f"'{src}' is used but missing from {ASSET_DIR}/{MANIFEST_NAME}; "
                    "record its origin with `keyflow assets --add`."
                ),
            })
            continue
        if entry.get("sha256") != digest:
            findings.append({
                "severity": "error",
                "code": "asset_changed",
                "target": target,
                "message": (
                    f"'{src}' no longer matches the recorded hash; the picture was replaced "
                    "without updating the manifest."
                ),
            })
        if entry.get("kind") == "generated" and not (entry.get("prompt") and entry.get("model")):
            findings.append({
                "severity": "error",
                "code": "unproven_generation",
                "target": target,
                "message": (
                    f"'{src}' is marked generated but records no prompt/model; "
                    "a generated image nobody can reproduce is not evidence."
                ),
            })

    findings.extend(check_resolution(deck, base))

    for src in sorted(set(by_src) - seen):
        if not (base / src).is_file():
            findings.append({
                "severity": "warning",
                "code": "orphan_manifest_entry",
                "target": src,
                "message": f"Manifest lists '{src}' but the file is gone.",
            })
    return findings


def summarise(refs: Iterable[dict[str, str]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ref in refs:
        counts[ref["src"]] = counts.get(ref["src"], 0) + 1
    return counts

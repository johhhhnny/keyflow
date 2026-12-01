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


def check_assets(deck: dict[str, Any], base_dir: str | Path) -> list[dict[str, str]]:
    """Findings about the deck's bitmaps: missing, drifted, or unexplained."""
    base = Path(base_dir)
    manifest = load_manifest(base)
    by_src = {str(a.get("src")): a for a in manifest.get("assets", [])}
    findings: list[dict[str, str]] = []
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

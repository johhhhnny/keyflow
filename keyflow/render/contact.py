"""Review tooling: a whole-deck contact sheet plus per-slide sanity findings.

The HTML preview answers "what does one slide look like". Reviewing a deck means
answering "do these twelve slides hold together", which is a different question:
empty slides, slides with no text at all, objects the renderer cannot draw, and
text too small to read in a room. This module produces both the sheet to look at
and the list of things to fix before anyone looks.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

# Kinds the HTML preview can draw. Anything else lands as a placeholder.
_RENDERABLE = {"shape", "textbox", "image", "table", "chart", "group", "movie", "audio"}
_READABLE_PT = 14.0


def _slide_text_pt(obj: dict[str, Any]) -> list[float]:
    """Collect the explicit font sizes a slide sets, for the small-type check."""
    sizes: list[float] = []
    for key in ("textbox", "shape"):
        payload = obj.get(key)
        if not isinstance(payload, dict):
            continue
        chars = ((payload.get("paragraph_properties") or {}).get("character_properties") or {})
        size = chars.get("font_size")
        if isinstance(size, (int, float)):
            sizes.append(float(size))
    return sizes


def inspect_slides(keyx_path: str | Path) -> list[dict[str, Any]]:
    """Per-slide findings that a human reviewer would otherwise catch by eye."""
    path = Path(keyx_path)
    with zipfile.ZipFile(path) as bundle:
        payload = json.loads(bundle.read("main.json"))

    findings: list[dict[str, Any]] = []
    for index, slide in enumerate(payload.get("slides") or [], start=1):
        contents = slide.get("contents") or []
        kinds = [next(iter(item["object"])) for item in contents if isinstance(item.get("object"), dict)]
        text_sizes = [size for item in contents
                      if isinstance(item.get("object"), dict)
                      for obj in item["object"].values() if isinstance(obj, dict)
                      for size in _slide_text_pt({k: obj for k in [next(iter(item["object"]))]})]

        if not contents:
            findings.append({"slide": index, "severity": "error", "code": "empty_slide",
                             "message": "Slide has no objects at all."})
            continue
        if not any(kind in ("textbox",) for kind in kinds):
            findings.append({"slide": index, "severity": "warning", "code": "no_textbox",
                             "message": "Slide has no textbox; check the title/labels survived layout."})
        unsupported = sorted({k for k in kinds if k not in _RENDERABLE})
        if unsupported:
            findings.append({"slide": index, "severity": "error", "code": "unsupported_kind",
                             "message": f"Preview cannot draw: {', '.join(unsupported)}."})
        too_small = [size for size in text_sizes if size < _READABLE_PT]
        if too_small:
            findings.append({"slide": index, "severity": "warning", "code": "tiny_type",
                             "message": f"Text as small as {min(too_small):g}pt; unreadable from the back of a room."})
        findings.append({"slide": index, "severity": "info", "code": "summary",
                         "message": f"{len(contents)} objects ({', '.join(sorted(set(kinds))) or 'none'})"})
    return findings


def build_contact_sheet(
    preview_path: str | Path,
    out_path: str | Path,
    *,
    title: str | None = None,
    scale: float = 0.24,
    columns: int = 3,
) -> Path:
    """Re-lay the per-slide preview into one page so a whole deck can be judged at once."""
    preview = Path(preview_path)
    html = preview.read_text(encoding="utf-8")
    style_match = re.search(r"<style>(.*?)</style>", html, re.S)
    styles = style_match.group(1) if style_match else ""
    sections = re.findall(r'<section class="slide"[^>]*>.*?</section>', html, re.S)
    if not sections:
        raise ValueError(f"No slides found in {preview}.")

    size_match = re.search(r'<section class="slide" style="width:([\d.]+)px;height:([\d.]+)px', html)
    width = float(size_match.group(1)) if size_match else 1920.0
    height = float(size_match.group(2)) if size_match else 1080.0
    cell_w = width * scale
    cell_h = height * scale

    cells = []
    for index, section in enumerate(sections, start=1):
        cells.append(
            f'<figure class="cell"><div class="frame" style="width:{cell_w:.0f}px;height:{cell_h:.0f}px">'
            f'<div class="scaler" style="transform:scale({scale});width:{width:.0f}px;height:{height:.0f}px">'
            f"{section}</div></div><figcaption>Slide {index}</figcaption></figure>"
        )

    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{(title or 'Contact sheet')} — contact sheet</title>
<style>
{styles}
body{{margin:24px;background:#101114;color:#e8eaed;font-family:system-ui,-apple-system,'PingFang SC',sans-serif}}
.grid{{display:grid;grid-template-columns:repeat({columns},{cell_w:.0f}px);gap:18px}}
.cell{{margin:0}}
.frame{{position:relative;overflow:hidden;border:1px solid #2c2f36;border-radius:6px;background:#0b0c0e}}
.scaler{{position:absolute;left:0;top:0;transform-origin:top left}}
.scaler .slide{{margin:0!important;box-shadow:none!important}}
figcaption{{margin-top:6px;font-size:12px;color:#9aa0a6}}
</style></head>
<body><h1 style="font-size:15px;font-weight:600;margin:0 0 14px;color:#c7cbd1">{len(sections)} slides — {(title or 'deck')}</h1>
<div class="grid">{''.join(cells)}</div>
</body></html>
"""
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(doc, encoding="utf-8")
    return destination

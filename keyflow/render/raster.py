"""Rasterise the HTML preview so a vision model (or a human) can actually look at it.

KeyFlow does not ship a renderer of its own and must not require one: the deck is
correct whether or not a browser exists. What it does do is *detect* what is
available and say so, so the review step can degrade honestly:

1. a rasteriser is found (Chrome/Chromium headless)  -> per-slide PNGs
2. no rasteriser, but Keynote is installed (macOS)   -> keyflow preview --keynote
3. neither                                            -> contact.html only, plus a note

The packet that comes out is plain files: slide PNGs, a checklist and a JSON
manifest. Whoever has eyes -- the drafting model, an agent's vision tool, or the
user -- reads the same artifacts.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

_CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
)

VISION_CHECKS = (
    "Text is not clipped, overlapping another element, or running off the safe area.",
    "Every slide reads at a glance: one obvious focal point, no competing messages.",
    "Contrast holds where text sits on a shape or image, not just on the background.",
    "Charts and tables carry readable labels and are not squeezed into their bounds.",
    "The deck holds together across slides: same margins, same type rhythm, no style drift.",
)


def find_rasterizer() -> str | None:
    """Path to a headless-capable browser, or None. Detection only, never an install."""
    env = os.environ.get("KEYFLOW_CHROME")
    if env and Path(env).is_file():
        return env
    for candidate in _CHROME_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _split_preview(html: str) -> tuple[str, list[str]]:
    styles = re.search(r"<style>(.*?)</style>", html, re.S)
    sections = re.findall(r'<section class="slide"[^>]*>.*?</section>', html, re.S)
    return (styles.group(1) if styles else ""), sections


def _single_slide_page(styles: str, section: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<style>{styles}\nhtml,body{{margin:0;padding:0;background:#000}}"
        "section.slide{margin:0!important;box-shadow:none!important}</style></head>"
        f"<body>{section}</body></html>"
    )


def rasterize_slides(
    preview_html: str | Path,
    out_dir: str | Path,
    *,
    width: int = 1920,
    height: int = 1080,
    timeout: float = 60.0,
) -> list[Path] | None:
    """Write ``slide_01.png`` per slide; ``None`` when no browser is available."""
    chrome = find_rasterizer()
    if chrome is None:
        return None

    html = Path(preview_html).read_text(encoding="utf-8")
    styles, sections = _split_preview(html)
    if not sections:
        return None

    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    pngs: list[Path] = []
    failed = False
    for index, section in enumerate(sections, start=1):
        page = target / f".slide_{index:02d}.html"
        page.write_text(_single_slide_page(styles, section), encoding="utf-8")
        png = target / f"slide_{index:02d}.png"
        result = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--no-first-run",
                "--disable-extensions",
                f"--screenshot={png}",
                f"--window-size={width},{height}",
                "--virtual-time-budget=1500",
                page.resolve().as_uri(),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        page.unlink(missing_ok=True)
        if png.is_file():
            pngs.append(png)
        else:
            failed = True
    # A partial packet is worse than none: the checklist would cover fewer slides
    # than the deck and read as "reviewed everything".
    if failed or len(pngs) != len(sections):
        return None
    return pngs


def write_vision_packet(
    out_dir: str | Path,
    pngs: list[Path],
    *,
    title: str | None = None,
    contact_sheet: str | Path | None = None,
) -> Path:
    """Checklist + manifest for whoever holds the vision capability."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    manifest = {
        "title": title or "deck",
        "slides": [{"index": i, "png": str(p)} for i, p in enumerate(pngs, start=1)],
        "contact_sheet": str(contact_sheet) if contact_sheet else None,
        "checks": list(VISION_CHECKS),
        "how_to_use": (
            "Read every slide_XX.png. If the drafting model has vision, look at them directly. "
            "If the agent provides a vision tool, hand each PNG to it with the checks below. "
            "If neither exists, ask the user to open contact.html, or skip this step and say so."
        ),
    }
    manifest_path = target / "vision.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [f"# Visual review — {manifest['title']}", "", "## How to use", manifest["how_to_use"], "", "## Slides"]
    lines += [f"- `{Path(p).name}`" for p in pngs]
    if contact_sheet:
        lines += ["", f"Contact sheet: `{Path(contact_sheet).name}`"]
    lines += ["", "## Checks"]
    lines += [f"- [ ] {check}" for check in VISION_CHECKS]
    (target / "vision.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest_path

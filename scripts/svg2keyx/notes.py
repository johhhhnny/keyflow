"""Speaker notes discovery and Markdown normalization for ppt-master projects."""

from __future__ import annotations

import re
from pathlib import Path

_HEADING_RE = re.compile(r"^#{1,6}\s+.*$")
_SLIDE_IDX_RE = re.compile(r"slide[_]?(\d+)")


def clean_note_markdown(raw: str) -> str:
    """Strip Markdown ATX headings and normalize blank lines for Keynote presenter notes."""
    lines: list[str] = []
    for line in raw.splitlines():
        if _HEADING_RE.match(line):
            continue
        lines.append(line.rstrip())
    text = "\n".join(lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _parse_total_md(total_path: Path, svg_files: list[Path]) -> dict[str, str]:
    """Fallback parser for notes/total.md split by top-level/second-level headings."""
    raw = total_path.read_text(encoding="utf-8")
    sections: list[tuple[str, list[str]]] = []
    cur_heading = ""
    cur_lines: list[str] = []
    for line in raw.splitlines():
        if re.match(r"^#{1,2}\s+", line):
            if cur_heading or cur_lines:
                sections.append((cur_heading, cur_lines))
            cur_heading = line
            cur_lines = []
        else:
            cur_lines.append(line)
    if cur_heading or cur_lines:
        sections.append((cur_heading, cur_lines))

    # Filter out non-slide preamble if section count > len(svg_files)
    slide_sections = [
        (h, "\n".join(ls).strip())
        for h, ls in sections
        if "\n".join(ls).strip()
    ]
    out: dict[str, str] = {}
    for idx, svg_path in enumerate(svg_files):
        if idx < len(slide_sections):
            out[svg_path.stem] = clean_note_markdown(slide_sections[idx][1])
    return out


def discover_notes(project_or_svg_dir: Path, svg_files: list[Path]) -> dict[str, str]:
    """Discover per-slide speaker notes matching ppt-master conventions.

    Priority:
      1. ``notes/<svg_stem>.md``
      2. ``notes/slide<NN>.md`` (1-based index)
      3. ``notes/total.md`` (fallback when split files are absent)
    """
    notes_dir = project_or_svg_dir / "notes"
    if not notes_dir.is_dir() and project_or_svg_dir.name in ("svg_output", "svg_final"):
        notes_dir = project_or_svg_dir.parent / "notes"
    if not notes_dir.is_dir():
        return {}

    stems = {p.stem for p in svg_files}
    index_to_stem = {i: p.stem for i, p in enumerate(svg_files, 1)}

    by_filename: dict[str, str] = {}
    by_index: dict[str, str] = {}

    for md_path in sorted(notes_dir.glob("*.md")):
        if md_path.name.lower() == "total.md":
            continue
        stem = md_path.stem
        content = clean_note_markdown(md_path.read_text(encoding="utf-8"))
        if not content:
            continue
        if stem in stems:
            by_filename[stem] = content
            continue
        m = _SLIDE_IDX_RE.search(stem)
        if m:
            mapped = index_to_stem.get(int(m.group(1)))
            if mapped:
                by_index[mapped] = content

    merged = dict(by_index)
    merged.update(by_filename)

    if not merged and (notes_dir / "total.md").is_file():
        return _parse_total_md(notes_dir / "total.md", svg_files)
    return merged

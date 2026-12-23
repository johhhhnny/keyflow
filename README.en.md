# KeyFlow — SVG straight to native Keynote (`.keyx`)

[中文](README.md) | English

Turn SVG slides into native, editable Apple Keynote (`.keyx`) files — no PPTX round-trip.
First-class support for [ppt-master](https://github.com/hugohe3/ppt-master) decks.

[![test](https://github.com/johhhhnny/keyflow/actions/workflows/test.yml/badge.svg)](https://github.com/johhhhnny/keyflow/actions/workflows/test.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.13-blue.svg)](pyproject.toml)

![KeyFlow pipeline: SVG slides → keyflow → native .keyx](docs/assets/pipeline.svg)

KeyFlow compiles SVG slides directly into **native, editable Keynote `.keyx`** files
(Keynote Interchange Format, Apple's open format).
Input can be a ppt-master project directory (it reads `svg_output/` and `notes/`
automatically, converts charts/tables to native objects and embeds speaker notes),
or an SVG directory / single SVG file produced by any tool.
ppt-master input is deeply optimized and gives the highest fidelity;
SVG from other sources is converted by the generic rules.

Unlike the indirect "SVG → PPTX → import into Keynote" route, KeyFlow builds the
document directly with Apple's official `creator-studio-doc-format` library and runs
the official `validate_document` check before saving.
Text, charts and tables in the output are native objects — not a pasted picture.

---

## Features

- **Native `.keyx` output**: skips the `.pptx` detour, builds a `KeyxDocument`
  directly and validates it with `validate_document` before saving.
- **Precise paths and tight bounding boxes** (`svg2keyx/svgpath.py`):
  - Handles compact number syntax (e.g. `-10-20`, `.5.3`).
  - Normalizes `H/V/S/T/Q/A` to absolute `M/L/C/Z` and computes tight bounding
    boxes by solving cubic Bézier extrema analytically, so Keynote does not
    stretch curves out of shape.
- **Full coordinate transforms and reuse** (`svg2keyx/transforms.py`, `converter.py`):
  - Propagates `translate`, `scale`, `rotate`, `skewX`, `skewY` and `matrix`
    transforms on `<g>`, shapes and text.
  - Expands `<use href="#...">` references and turns `<clipPath>` image clipping
    into native `Shape` objects with `ImageFill`.
- **Text layout calibrated on real Keynote** (`svg2keyx/text.py`, `fonts.py`):
  - Text box positions from measured baseline coefficients, with `PingFang SC` /
    `Arial` metric mapping and `text-anchor` alignment.
  - Glyph widths measured on real fonts with uharfbuzz; CSS font stacks and
    semantic fallbacks supported (`monospace` → Menlo, etc.).
  - `<tspan>` style inheritance (including parent `fill`) and multi-line
    splitting via `x`/`y`/`dy`.
- **Background compositing and asset dedup** (`svg2keyx/paint.py`, `converter.py`):
  - Full-page `data-pptx-role="background|decoration"` layers at the top of a
    slide are composited into `Slide.background` — a slide property, not a
    content object, so it takes no object slot and stays out of transitions.
  - Local-path and `data:` URI images, deduplicated by SHA-1 content hash:
    the same image referenced on many slides is stored once.
- **Speaker notes** (`svg2keyx/notes.py`):
  - Discovers notes by ppt-master convention (priority: `notes/<stem>.md` →
    `notes/slideNN.md` → `notes/total.md`), strips Markdown headings and
    writes them to `Slide.note`.
- **Native charts and tables** (`svg2keyx/native_data.py`):
  - Reads `<metadata type="application/json">` inside
    `<g data-pptx-replace-with="table|chart">` and maps it to native, editable
    Keynote `Table` and `Chart` objects (column/bar/stacked/line/area/pie/
    donut/scatter; unsupported types fall back gracefully to the SVG subtree).

---

## Install

**One command** (recommended):

```bash
uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
```

This gives you the `keyflow` command. Dependencies live in uv's own isolated
environment and never touch your system Python.

```bash
keyflow --version    # keyflow 0.7.1
```

Upgrade / reinstall with `--force`:

```bash
uv tool install --force --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
```

**Development** (editable install):

```bash
git clone https://github.com/johhhhnny/keyflow.git && cd keyflow
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q
```

Or use `uv sync` (locked versions from `uv.lock`):

```bash
uv sync --extra dev --python 3.14
uv run pytest -q
```

### Requirements

- Python `>= 3.13` (verified on `3.14.4`).
- All dependencies install by default: `creator-studio-doc-format`, `uharfbuzz`,
  `fonttools`.
  - Font metrics are not an "optional extra": without them, widths fall back to
    a heuristic (0.52em per character) and `text-anchor` alignment and line
    breaking get rough. The CLI warns explicitly instead of degrading silently.
- **Verification needs macOS + Keynote.** Other platforms can produce `.keyx`
  files fine, but cannot open them to check. The Keynote app may have been
  renamed, so don't look for it at `/Applications/Keynote.app`:

  ```bash
  mdfind "kMDItemCFBundleIdentifier == 'com.apple.Keynote'"
  ```

### Verified version combinations

| Component | Verified |
| --- | --- |
| Python | 3.13 / 3.14 (both in CI) |
| creator-studio-doc-format | `>=0.1.0,<0.2.0` |
| ppt-master | Based on the `svg_output/` + `notes/` layout and `data-pptx-*` metadata conventions |
| Generic SVG | Any directory / single file; complex CSS, filters and masks not yet supported |
| Verification | macOS + Keynote (import log warnings=0) |

## Let your agent install it

Just send your agent this sentence: Install KeyFlow (a tool that converts SVG
slides into native, editable Keynote .keyx files) with
`uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg`,
then run `keyflow --version` to verify and report the actual output;
if it fails, paste the full error and do not skip verification.

---

## Usage

```bash
# 1. Convert a ppt-master project directory (reads svg_output/ and notes/)
keyflow /path/to/ppt_project
#    -> /path/to/ppt_project/exports/<project-name>.keyx

# 2. Specify the output path
keyflow /path/to/ppt_project -o /path/to/output.keyx

# 3. Plain SVG directory or a single SVG file
keyflow /path/to/svg_dir -o deck.keyx
keyflow /path/to/slide.svg -o slide.keyx
```

The legacy `scripts/svg_to_keyx.py` entry point is kept as a thin wrapper;
`python scripts/svg_to_keyx.py …` still works (it forwards to `svg2keyx.cli`).

### Options

| Option | Description | Default |
| --- | --- | --- |
| `-o`, `--out` | Output `.keyx` path | `exports/<name>.keyx` for project dirs |
| `--version` | Print version and exit | — |
| `--with-notes` / `--no-notes` | Embed speaker notes from `notes/` | on |
| `--native-charts-and-tables` / `--no-native-charts-and-tables` | Convert chart/table JSON metadata to native Keynote objects | on |

---

## Example

`examples/minimal-deck/`: a three-slide minimal deck for a quick self-check
right after installing, no real deck needed.

```bash
keyflow examples/minimal-deck -o /tmp/example.keyx
# slides=3 objects=17 -> /tmp/example.keyx
```

| Slide | Demonstrates |
|---|---|
| 01_cover | Gradient background → `Slide.background`, accent bar, two-line title |
| 02_chart | `<g data-pptx-replace-with="chart">` + JSON metadata → **native editable chart** |
| 03_summary | Text card + `<tspan>` partial bold/color |

The layout matches a ppt-master project (`svg_output/` + `notes/`);
`notes/` are embedded as speaker notes.

---

## Install as an agent skill

The repo ships a skill definition at `skills/keyflow/SKILL.md` (with
`required_commands: [keyflow]`, so an agent that finds the command missing
knows to install it first). Drop it into your agent's skills directory:

```bash
ln -s "$(pwd)/skills/keyflow" ~/.hermes/skills/productivity/keyflow
```

The skill covers installation, usage, verification and known limitations.

---

## Verification

**Only macOS + Keynote can verify the output.** After opening the file, check
the import log — non-zero `warnings` means objects were silently dropped:

```bash
log show --predicate 'process == "Keynote"' --last 60s --style compact | grep "Argo import: finished"
# target: warnings=0, invalidValuesDropped=false
```

Measured so far:

| Input | Output | Keynote import |
|---|---|---|
| 31-slide research deck | 910 objects, 57 KB | `warnings=0` |
| 16-slide research deck | 689 objects, 38 KB | `warnings=0` |
| Example (3 slides) | 17 objects, 3 KB | `warnings=0` |
| Test suite | 8 cases | all passing |

---

## Project layout

```text
keyflow/
├── pyproject.toml            # packaging metadata and dependencies (single source of truth)
├── uv.lock                   # locked dependency versions
├── LICENSE                   # Apache-2.0
├── docs/assets/              # README pipeline diagram and other assets
├── README.md                 # Chinese README
├── README.en.md              # English README
├── .github/workflows/test.yml# macOS CI: 3.13/3.14 + example smoke + uv tool install smoke
├── examples/minimal-deck/    # three-slide example for self-checks
├── skills/keyflow/SKILL.md   # agent skill definition
├── requirements.txt          # thin wrapper: -e .
├── requirements-dev.txt      # thin wrapper: -e .[dev]
├── scripts/
│   ├── svg_to_keyx.py        # legacy entry point (thin wrapper around svg2keyx.cli)
│   └── svg2keyx/
│       ├── __init__.py       # public API: convert_deck / convert_page / ConvertContext
│       ├── cli.py            # keyflow command (--version, missing-metrics warning)
│       ├── context.py        # per-export isolated context (assets and warnings)
│       ├── converter.py      # page and deck conversion pipeline
│       ├── native_data.py    # native Table / Chart JSON conversion
│       ├── notes.py          # speaker-notes discovery and Markdown cleanup
│       ├── paint.py          # colors, gradients, dashes, image assets, patterns
│       ├── fonts.py          # font discovery, baseline calibration, uharfbuzz widths
│       ├── svgpath.py        # SVG path tokenizing, normalization, tight bbox
│       ├── text.py           # text boxes, baseline calibration, tspan line splitting
│       └── transforms.py     # 2D affine matrix parsing and composition
└── tests/
    └── test_svg_to_keyx.py   # unit tests and end-to-end .keyx checks
```

---

## Running tests

```bash
uv run pytest -q          # same as CI
# or
.venv/bin/python -m pytest tests/ -q
```

CI runs on **macOS only**: correctness depends on system fonts and Keynote
layout behavior; the font-metric tests would fail on Linux.

---

## Roadmap

- **`.keyx` → HTML preview (no Keynote needed)**: verification today means
  opening Keynote, waiting for the window and screenshotting — about 40s per
  slide, and windows/overlays/permissions are all fragile. A pure-stdlib
  renderer would cut self-checks to milliseconds.
  - Be clear about what it is: it draws what is **in** the `.keyx`, not what
    Keynote **will render** — font fallback, text insets and baseline offsets
    can only be verified in Keynote. It is a first-pass filter; final
    verification still happens in Keynote.
  - Acceptance bar: against Chrome-rendered SVG ground truth, per-slide diff
    should be < 2%; anything larger points at baseline or run-style mapping
    bugs (which also audits the converter itself).
- Animation/transition configuration (`animations.json`). Note `.keyx` has
  **no** transition field; what we can do is record "which slides group
  together, with which transition" as config for manual application in
  Keynote, or go through Keynote's MCP (macOS 27+ / Apple silicon).
- Narration audio embedding (`.keyx` has `movie`/`audio` objects, so this can
  genuinely land).
- ~~Splitting static pages into Magic Move frame sequences~~ **on hold**
  (reverted at the user's request). Two hard constraints for when it resumes:
  `identifier` must be **unique across the whole document** (enforced by the
  validator), so "the same object" across slides can only rely on Keynote's
  own heuristic matching, not on identifiers; `depth` controls navigator
  indentation and can fold a frame group into one entry.

---

## License

Apache-2.0 (same as the upstream `creator-studio-doc-format`), see `LICENSE`.

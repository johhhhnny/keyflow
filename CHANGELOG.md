# Changelog

All notable changes to **KeyFlow** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

## [0.6.4] - 2026-12-01

### Fixed: every chart was a column, because nothing ever suggested otherwise

The library shipped 13 chart types and demonstrated four: of all chart objects in the nine
style blueprints, five snippets and two examples, the types used were `column`, `line`,
`donut` and `waterfall`. **Nine types had zero worked examples** — `bar`, `pie`, `area`,
`stacked_column`, `stacked_bar`, `scatter`, `football_field`, `radar`, `progress_bars`.
The skill's own primitive table read "a magnitude on a scale → `chart` (`column`, `bar`,
`line`)", and no audit ever looked at `chart_type`. Three mechanisms therefore pointed one
way: the only copyable pattern was a column chart, the only written advice named column,
and a deck of twelve column charts passed every gate.

- **`chart_monotony`** (critique): three or more charts where 70 % share one form. The
  suggestion names the alternative for each question rather than saying "vary it".
- **A chart-choice table in the skill**: question → form → the shape of data each form
  needs (a trend is `line`/`area`, a range is `football_field`, progress toward a goal is
  `progress_bars`, a profile is `radar`, steps are `waterfall`, part-to-whole is
  `pie`/`donut`/`stacked_*`, correlation is `scatter`).
- **Three worked snippets** for the forms that had none: `trend_area_milestones` (area),
  `range_football_field` (Low/Mid/High + reference lines), `progress_to_target`
  (progress bars). Snippets 5 → 8, each validating, auditing strict and compiling.

The Starship test deck now runs `bar` → `column` → `area`, where the third page is a
satellite count over time — the question changed from "which is big" to "how did it grow",
so the form changed.


## [0.6.3] - 2026-12-01

### Removed: the kicker above a callout

0.6.1 banned epistemic *vocabulary* on badges; the deck still printed 范式 / 取舍 / 风险 / 结论
above every callout, which is the same thing in different words. A word list cannot close that:
the slot itself invites a genre label, because a callout is already "the page's conclusion" and
the line above it has nothing else to say.

The slot is gone in practice: `audit` raises `callout_badge` for **any** kicker on a callout,
regardless of wording, and the guidance, both READMEs and the example now define a callout as
`label` (the claim) + `sublabel` (the support). The one legitimate badge in the library — a
"52W LOW" price-range marker on the equity example — moved into the callout's label and
sublabel, where the content actually belongs. `epistemic_badge` keeps a wider net for **cards**,
now including 范式 / 取舍 / 洞察 / 结论 / 主张 / 观点 / 风险 / 机会 / 要点 / 核心.

An earlier attempt made `badge` a schema error on callouts; that broke thirteen fixtures which
exercise badge rendering and did not remove the pattern from decks that never run the schema
gate. A critique finding on every callout kicker is the enforceable version.


## [0.6.2] - 2026-12-01

### Removed: `epistemic_mismatch`

0.6.1 banned epistemic badges but kept the rule that read them: `epistemic_mismatch`
(error tier, so `--strict` failed on it) compared a factual badge against the claim type
it referenced. With badges no longer epistemic it was the last mechanism treating one as
a claim, it duplicated `epistemic_badge` with a harsher severity, and it could only fire
on a deck that was already wrong in a way the new rule catches. Deleted, along with
`_FACTUAL_BADGES` (declared twice, in `story_fidelity.py` and `report.py`) and the
`badge` parameter threaded into `_inspect_refs`.

Story-model classification is unchanged: `unsourced_fact`, `scope_mixing` and
`dropped_story_claim` still read `claims[].type`. `badge` is now a purely visual eyebrow.


## [0.6.1] - 2026-12-01

### Removed: epistemic badges from the slide

`badge` is an eyebrow slot: 16 free-text characters at the top of a card or callout. It has
no semantics of its own — the *story model* is what classifies a claim (`thesis`, `fact`,
`inference`, `counter_evidence`, `conclusion`). Three things nonetheless taught the deck to
print that classification on the slide, and they fed each other:

- `references/narrative_brief_template.md` mapped every claim type straight onto a badge —
  `thesis` → `badge: "THESIS"`, `fact` → `badge: "FACT"`, `inference` → `badge: "INFERENCE"`
  — in the table an agent reads before writing objects;
- `SKILL.md` repeated it ("mark them in `badge` (e.g. `"THESIS"`, `"CLAIM"`, `"INFERENCE"`)")
  while a later line in the same file banned it, so the instruction won by being specific;
- `epistemic_mismatch` — an *error*, so `--strict` fails on it — repaired a factual badge by
  telling the author to **change the badge to another epistemic label**, which reads as
  "badges carry claim types, get them right";
- the shipped example (`examples/freeform_canvas_stage1.json`) carried `badge: "THESIS"` on
  its closing callout, so every copy-and-adapt started from the bad shape.

The audience came for the subject, not for a statement about our own confidence; a slide that
says "推论" spends a line to make the deck sound careful instead of making the argument clear.

Now: `audit` raises `epistemic_badge` (critique tier) for any card or callout whose badge
starts with `FACT` / `THESIS` / `INFERENCE` / `CLAIM` / `HYPOTHESIS` / `COUNTER` / `EVIDENCE`
/ `OPINION` / `SPECULATION` / `ESTIMATE` or 事实 / 已证实 / 推论 / 推断 / 论点 / 假设 / 推测 /
反证 / 估计. The template, the SKILL and both READMEs state that
a badge names the subject (unit, year, segment), `type` stays in the story model, and the
example ships no epistemic badge.

`tests/test_primitive_contract.py` covers both directions: the vocabulary is flagged, subject
badges (`2023`, `PROFIT CENTER`, `成本`, `$/kg`) are not, and no shipped example contains one.


## [0.6.0] - 2026-12-01

### Changed: the card is one line, and the number is 26pt

Three complaints about a real 12-slide deck turned out to be three primitives shipping
the wrong default, not three authoring mistakes. Each one had a mechanism behind it.

**A card carried three lines because three layers were legal and nothing else was
available.** `kind: card` requires `label`, so a metric card is at least two lines;
`sublabel` makes three. `card_text_bloat` existed but exempted any card *with* a metric —
exactly the KPI shape — and the blueprint library itself shipped 26 three-line cards
(`kpi_row` k1–k3, `data_dashboard` kpi_strip, `mckinsey` kpi_row, …), which is what
`style stamp` handed to every new deck. Now: `label` alone renders at the card ladder's
display tier (44/36/30 pt) and fills its box instead of floating as a 30 pt caption in
empty space; the 26 blueprints were rewritten to one or two lines with the caption moved
into `note`; `card_text_bloat` fires on *any* card at three or more layers.

**Every page was cards because the deck's other primitives were never offered, and
nothing asked for them.** Of the 152 objects in the nine style blueprints, 60 were cards
and 5 were charts, 2 tables, 2 images and zero callouts — while six styles allow
`callout`. Cards are also the only primitive that fits a generic region slot gracefully,
and the audit only capped them (`max_cards`) without ever asking for variety; even
`visual_monotony` recommended *more card surfaces* (`accent_bar`, `borderless`) as the
remedy. Now the audit has `primitive_monotony` (3 consecutive scenes of cards and text,
no chart/table/image) and `no_structural_primitive` (5+ scenes, never a chart, table or
image), both critique-tier so they inform rather than block, and the skill carries an
explicit "which primitive answers which question" table.

**Chart numbers were 15pt because chart typography was a literal inside the painter.**
`style.type_scale` governs textboxes and the audit enforces it there; cards had a private
ramp (48/30/19/15) and charts had literals (15/16/17/18), so neither was reachable by a
style, a deck or a reviewer. The number a reader came for was the smallest text on the
slide while the card metric — the same number in a box — was 48 pt. Now
`chart.value_label_size` (default 26) and `chart.axis_label_size` (default 18) are part of
the chart contract, the preview reads the compiled sizes instead of guessing 12–16 px, and
the CSS-preview tick labels stop being invisible.

`tests/test_primitive_contract.py` pins the new contract from both sides: a lone line
renders at ≥40 pt, no shipped blueprint carries three layers, a metric card keeps the
number above its name, `primitive_monotony` fires on a card-only run and stays quiet when
a table appears, a long all-card deck raises `no_structural_primitive`, and a metric card
with a sublabel raises `card_text_bloat`. `tests/test_chart_layout.py` covers the label
sizes and their overrides.


## [0.5.1] - 2026-12-01

### Fixed: three chart-preview defects a real deck found

A 12-slide deck built from a 16k-character article went through
`keyflow verify --vision` and the page images were read one by one. Three defects
were only visible there — the structural audit passed the whole time, because all
three live in the HTML preview's chart painter, not in the `.keyx` geometry:

- **Horizontal bars were spaced by the plot width.** `slot` was `pw / rows` for
  every chart type, so a four-category bar chart put its rows 185 px apart in a
  356 px-tall plot: the last two bars rendered *below* the chart rect, straight
  through the body copy. The slot is now measured on the axis the rows advance
  along, and the tests assert every bar stays inside the plot frame.
- **The value axis had no scale.** No ticks, no gridlines, no numbers — four bars
  you could only compare by eye. Charts now draw 1/2/2.5/5×10ⁿ steps with
  gridlines and bar-end value labels, and the last tick no longer overhangs the
  plot's right edge.
- **The preview ignored `value_axis.title`.** `chart.unit` has always gone into
  the native value axis, where Keynote prints it under the axis: the preview
  simply never read it back, so a bar chart arrived with no unit on screen. The
  first attempt at this fix added a `单位：…` caption textbox instead — opening the
  compiled deck in Keynote then showed the unit **twice**, once from the axis and
  once from the caption. The caption is gone; the painter draws the axis title
  where Keynote does, and a test keeps anyone from re-adding the duplicate.

Two more defects only the real renderer showed, once the deck was opened in
Keynote and exported to PNG (`deck.keyx` in Keynote 16, not the preview):

- **Value labels were white on a light bar.** `#38BDF5` fill with white numbers is
  about 1.9:1 — invisible in a projector. The label ink now flips to near-black
  when the series fill is light, the same rule the donut chart already used.
  Keynote ignores a requested OUTSIDE position for bar charts, so the colour, not
  the position, is what fixes this.
- **Chart type was too small to project.** Axis labels were 16pt subtitle grey and
  value labels 15pt; both are 17–18pt in the text colour now. A one-character unit
  ("颗") as an axis title also read like a tick label, so the Starship deck names
  the measure instead: `单次发射卫星数（颗）`.

`tests/test_chart_layout.py` pins all of it: row spacing, bars inside the frame,
evenly spaced ticks, the axis title in the preview, dark value-label ink on a
light bar, and — from the `.keyx` side — that the unit lives on the value axis
*and nowhere else*. A second lesson came
free: after the caption was removed the golden deck's hash went back to its
original value, which is the check that this release did not change any `.keyx`.


### Changed: the health-check follow-ups

Four items from the repo sweep, in the order they were agreed.

**Gates.** `ruff` (E/F/I/UP/B, line length 120) and `pyright` run in CI before the
suite, so lint and type drift fail a build instead of accumulating. pyright went
from 184 errors to zero: the 157 that were the `.keyx` wire models' `Override[T]`
annotations are marked as an untyped boundary in the four modules that build those
models, and the rest were real — a 0..1 float compared against 128 when deciding
whether a palette's background is dark, an `ObjectPacer` type that disagreed with
every implementation, three optional geometries dereferenced without a check.

**Charts.** `_make_vector_chart_objects` was one 1,005-line function. It is now a
58-line dispatcher over nine emitters (pie, radar, progress bars, football field,
horizontal bars, columns, stacked columns, waterfall, line/area/scatter), with the
shared axes and grid left in `_vector_cartesian`. Golden decks hash identically.

**MCP.** The server exposed eight tools while the CLI had thirteen. `list_styles`,
`assets_report`, `compile_sample` and `verify_deck` close the gap; `list_palettes`
is the primary name with `list_themes` kept as an alias. Slide selection moved to
`keyflow/sampling.py` so the CLI and the server pick frames the same way.

**Validation tests.** 37 negative cases assert on the message, not just
`valid=False`: unknown keys, palette presets and hex, claims, ids, frames, chart
and table bounds, grid, shadow/reflection, palette files. `validation.py` coverage
73% -> 88%, `references.py` 75% -> 84%, package 85% -> 87%. Unknown-key errors now
name the object by id rather than index.

## [0.5.0] - 2026-12-01

### Changed: `theme` is `palette` now

`theme` and `style` looked like two competing design choices. They never were:
a theme carried 32 paint tokens (colors, fonts, texture) and knew nothing about
composition; a style carried the type scale, density, allowed primitives and
blueprints. What overlapped was the *name* — nine styles each pointed at a
same-named theme, so `keyflow themes` and `keyflow styles` printed two near
identical lists.

The paint layer is a **palette** now, and `style` is the only design choice:

```json
{"style": "mckinsey", "palette": "paper_light"}
{"style": "mckinsey", "palette": {"preset": "slate_dark", "bg_hex": "#0E1116"}}
```

- Deck and scene `palette` accept a preset name, `{preset, ...hex overrides}`, or
  plain hex overrides as before. A scene may name its own palette, and the
  background preset follows it.
- `keyflow palettes` lists them; `keyflow themes` still works as an alias, as do
  `--theme`, `"theme": ...` and `keyflow.themes` (which re-exports
  `keyflow.palettes`). The legacy key compiles identically and adds one
  deprecation warning, so old decks keep working and the migration is a rename.
- The module moved to `keyflow/palettes/`; `ThemePreset` is `PaletteSpec`.

### Fixed: packaging, and a health-check sweep

`pip install keyflow` shipped no styles: `[tool.setuptools.package-data]` listed
`themes/` and `snippets/` but not `styles/`, so `keyflow styles` came back empty
and `style show` raised a traceback in a clean virtualenv. Added, and guarded by
`tests/test_packaging.py`, which also pins the shipped schema to `schemas/`.

Also from the sweep: 126 unused imports removed across the package, two missing
typing imports (`Any` in `layouts/types.py`, `Sequence` in
`audit/story_fidelity.py`) fixed, a dead helper in `assets.py` deleted, and
`rasterize_slides` now refuses to return a partial packet — half a vision
checklist silently covers fewer slides than the deck.

### Added: `keyflow sample --slides` — compile the pages worth reviewing

`-n` only ever meant "the first N". `--slides 2,5,9` compiles the pages you name,
1-based across the whole deck, and wins over `-n`. Picks are validated against the
real slide count so a typo fails loudly instead of producing a deck with holes,
and the JSON now reports `selected` alongside `slides` / `of_slides`.

### Added: `low_resolution` asset check

A 320 px wide bitmap stretched across half of a 1920×1080 slide is being
upscaled 3×, and it reads as soft no matter how the page is styled. `keyflow
assets --check` (and therefore `verify`) now compares each image's real pixel
size — parsed from the PNG/JPEG/GIF/WebP header, no imaging dependency — with the
space it is placed in, and warns with both numbers.

### Added: `keyflow assets` — every image says where it came from

A bitmap gives up all its history the moment it becomes bytes, so the deck now
keeps it: `assets/manifest.json` records `sha256`, size and origin
(`generated`/`stock`/`screenshot`/`user`/`diagram`), and generated images must
also record the prompt and model that produced them — `--add` refuses otherwise.

```bash
keyflow assets -i deck.json --add hero.png --kind generated --prompt "..." --model "..."
keyflow assets -i deck.json --check
```

`check` reports missing files, files that no longer match their hash, generated
images without provenance, untracked files, orphan entries and inline data URIs
nobody can trace. `verify` runs the same checks and, when a bitmap is missing,
names the file instead of failing inside the compiler with a traceback.

## [0.4.2] - 2026-12-01

### Fixed: pie/donut slice labels

Two things a vision pass caught on the example deck. Slice labels now carry the
chart's unit (`55%`, `12 ms`) instead of a bare number — pie and donut have no
value axis in `.keyx`, so the compiler emits a `单位：X` caption and the preview
reads it back. Label colour is now chosen per slice from the fill's luminance
(dark text on pale slices, white on dark ones) instead of trusting one declared
label colour, which made the blue slice's `30` unreadable.

Charts also carry an identifier in the `.keyx` payload now, so a slice can be
matched to its caption (and Keynote gets a named object for Magic Move).

### Added: `keyflow sample` and `keyflow verify`

`sample` compiles only the first N slides (counting frames, not scenes) so a deck
can be approved before the rest is written. `verify` compiles, renders a
contact sheet with every slide as a thumbnail on one page, and reports the
problems a reviewer would otherwise catch by eye: empty slides, slides without a
textbox, kinds the preview cannot draw, and type below 14pt. It exits non-zero
when any of those appear.

### Fixed: contrast against a coloured backdrop

The audit measured a textbox against the slide background unless the textbox had
its own fill, so white text on a red banner read as 1.05:1. It now uses the
filled shape covering the text (>=60% of its area) as the backdrop.

### Added: typography, so styles differ by more than color

The `.keyx` format always carried `CharacterProperties.tracking` / `italic` and
`ParagraphProperties.line_spacing`; the DSL exposed none of them, which is why
the ported styles all looked alike once the palette was normalized. Text boxes
now accept `tracking`, `line_spacing`, `italic` and `font_name`, runs accept
`italic` and `tracking`, and a style can set `typography` defaults
(`line_spacing`, `title_tracking`, `body_tracking`, `title_font`) that the
compiler fills in for text that does not override them.

Each ported style also gained one signature blueprint that only works in its own
direction: `exhibit`, `side_rail`, `method_flow`, `hero_metric`, `pull_quote`,
`banner_opener`. Blueprints: 28 -> 34.

## [0.4.1] - 2026-12-01

### Added: ported styles from codex-ppt-skill

Six of the twelve reference directions now ship as styles: `clean_professional`,
`mckinsey`, `academic_defense`, `data_dashboard`, `teaching_courseware`,
`party_red`. Each has its own theme, a three-blueprint set, and a `provenance`
line. The six that were rejected (hand-drawn, illustration, paper-texture
directions) are documented with reasons in `keyflow/styles/README.md`.

`clean_professional` and `mckinsey` are ported from codex-ppt-skill's
`references/` (MIT): their palettes and avoidance rules came across directly,
but the borders and categorical colors had to be re-tuned — their palettes are
drawn for raster rendering, and a 1.23:1 border or a 1.06:1 series pair fails
our machine contract (2.2:1 borders, 1.35:1 adjacent series). Type scale, density
budgets and blueprints were authored here, because the source describes taste in
prose and a compiler needs numbers. Each style records its `provenance`.

### Added: design systems (`style`)

A theme says which colors; a style says how the deck looks. Three ship built in
(`slate_dark`, `paper_light`, `midnight_indigo`), each with a type scale, per-slide
density budgets, an allowed-primitive list, and two to four blueprints that the
CLI can stamp into a compilable scene skeleton.

`audit` now checks the deck against the style it names: `style_type_scale` for a
size off the ladder, `style_primitive` for a kind the direction does not carry,
`style_density` for a slide past its budget. Styles are JSON in
`keyflow/styles/`, so a new one needs no code change.

## [0.4.0] - 2026-12-01

### Removed: code left behind by the deleted layouts, and a field nothing read

Deleting the preset layouts removed their callers but not what sat underneath:
`compute_dag_layers` (50 lines) survived through an unused import, the textured
background generator (43 lines) outlived the `bg_noise_amp` key it fed, the audit
imported two helpers it never called, and five type aliases, three tokens, six
`layout:*` idiom keys and a duplicated `_step_counts` still described a model
that can no longer be authored. 292 lines are gone; vulture at 60% confidence
drops from 33 findings to 6, all decorator-registered pacers.

`story_model.claims[].confidence` was required-adjacent, documented, and never
read -- `type` already carries the same information. It is gone. The `claim`
sentence is now quoted in `unsourced_fact` / `dropped_story_claim` findings so a
reviewer sees which argument lacks a source.

The field-coverage guard no longer accepts "the name appears somewhere": a field
must be *read* -- attribute access or key lookup outside the schema package --
for the build to pass.

### Fixed: fields that accepted a value and then ignored it

Six mechanisms quietly pushed authors away from the richer primitives:

- `audit` dropped every `validate` warning, so `audit --strict` -- the gate tests
  and CI rely on -- never saw label density, mixed group steps, 1x1 merges or
  unsupported shadow kinds. They now arrive as `schema_warning` findings.
- `parent` only accepted shape/card/callout, so a caption on a photo was rejected
  outright; any drawable object can now own children.
- Text stacked on an image was an unconditional overlap error; a textbox fully
  inside an image rect now passes while a straddling one still fails.
- `runs` on a non-textbox kind and `grouping` on a scene with no parents compiled
  to nothing without saying so; both warn now.
- The geometry floor was 0.01 (~19px), which made rules, ticks and underlines
  impossible; shapes may now be hairlines (1px) while text and images keep the
  readable floor.
- The HTML preview drew only pie/donut charts; the nine native chart types now
  render from the compiled data grid.

Dead theme fields from the deleted preset layouts (`bg_noise_amp`, `divider_rgb`,
`flow_node_border_rgb`, `active_flow_*`, `chip_fill_rgb`, `action_banner_rgb`,
`takeaway_pill_rgb`, `trend_up_rgb`, `trend_down_rgb`) plus `source_section` and
`show_annotations` are gone, and `tests/test_field_coverage.py` fails the build
when a declared field has no consumer -- the trap `elevation_shadow` fell into.

### Added
- **Merged table cells (`merges`)**: `table.merges: [{row, col, row_span?, col_span?}]` (row 0 = header) compiles to native `.keyx` `CellRange` merges. Rows and column headers now carry stable identifiers (`<table>_r0`, `<table>_c0`) so the ranges resolve, the top-left cell keeps its content while covered cells are blanked, and the HTML preview draws one outline across the merged area instead of internal grid lines.
- **Rich text (`runs`)**: a `textbox` accepts `runs: [{text, bold?, color_hex?, font_size?}, …]` in place of a plain `text`. Each span compiles to a native `.keyx` `text_run` with its own character properties, inheriting the textbox style for anything it does not set; the overflow audit measures the concatenated string. The HTML preview renders the spans too.
- **`preview --html`**: the dependency-free HTML renderer now lives in-tree (`keyflow/render/html.py`) and renders `image` objects from their embedded Base64 payload, including mask cropping — a compiled deck can be reviewed in a browser without Keynote.
- **`image` object**: `kind: "image"` with `image: {src, fit, alt}` places a PNG/JPEG/WebP/GIF on the canvas. Bytes are embedded in the `.keyx` as Base64, so the compiled document stays a single self-contained file; `src` is either a path relative to the storyboard (or `--asset-root` / MCP `input_path` directory) or an inline `data:` URI. `fit: "fill"` covers the box and crops through a native Keynote mask, `"fit"` letterboxes, `"stretch"` distorts. Image dimensions are read from the file header, so no imaging dependency is needed. Image rects take part in bounds and overlap auditing.
- **Canvas `parent`**: an object can declare `parent: "<shape|card|callout id>"` to be drawn inside that container. Children stack one layer above their parent automatically (no manual `z_index`), the overlap audit stops flagging a container against its own children, and validation rejects unknown parents, self-parenting, cycles and non-container parents.
- **Shadow & reflection**: `shadow: true | {radius, offset, opacity, angle, color_hex}` and `reflection: true | {opacity, fade}` compile to native `Shadow.dropShadow` / `Reflection` on cards, callouts, shapes, textboxes and images. `shadow: false` cancels a theme's `elevation_shadow`, which now actually reaches the compiler (it was parsed but unused); tables and charts warn because the format has no field for them. The HTML preview renders the shadow as an SVG filter / CSS drop-shadow and mirrors reflections with a fading clip.
- **Native groups (`Group`)**: a `parent` cluster compiles into a real `.keyx` `Group` (children keep their absolute geometry; the group's box is the union, as the format requires), including nested groups. Membership follows the frame: `frames[i].grouping` is `"auto"` (group once every member is visible), `"grouped"` (demand completeness; validation fails otherwise) or `"split"` (keep the objects separate — for frames that pull a cluster apart).
- A portrait regression fixture (`tests/fixtures/onepager_compare.json`) that rebuilds a hand-placed two-column comparison page with nested pills and captions.

### Fixed
- `text_overflow` findings now report how much height the text actually needs, instead of only the box size that failed.
- Object ids `title` and `reg_*_title` are rejected up front: they collide with the compiler's generated scene/region title textbox and previously surfaced as an opaque duplicate-identifier error from the document layer.

### Removed (Breaking)
- **Preset layouts**: the ten scene layouts (`horizontal_flow`, `vertical_flow`, `comparison`, `hub_spoke`, `flow_dag`, `architecture_evolution`, `sequence_timeline`, `metrics_cards`, `proportion_bar`, `comparison_matrix`) and the scene-level `nodes` / `edges` / `pinned_flow` / `proportion_bar` / `matrix` fields are gone. Every scene is a freeform `canvas`: place typed objects (`card`, `callout`, `textbox`, `shape`, `chart`, `table`) in `regions` or by explicit geometry, and drive progressive reveals with object `step` plus chart/table `reveal` rules.
- **Inline `diagram` object**: removed together with the solvers it reused; compose flows from `card` + `connectors` instead.
- `audit/stability.py`, the eight preset pacers, five preset examples, the benchmark suite and the `unpack_breakdown` snippet were deleted with the layouts.
- **`use_templates` switch**: the deck field, `--use-templates` / `--no-templates` CLI flags and the MCP `use_templates` argument are gone. They only existed to force preset-only mode, which no longer exists.

### Changed (Breaking)
- **Object-First Scene Generation**: `SceneSpec.layout` is now required unless explicit non-null canvas keys (`objects`, `grid`, `regions`, `connectors`) are present; scenes no longer implicitly default to `horizontal_flow`.
- **`outline` Semantic Seed**: `extract_markdown_outline()` now emits an empty-canvas seed (`objects: []`) with `design_constraints` instead of pre-generating `horizontal_flow` cards.

---

## [0.3.3] - 2026-11-27

### Added
- **Editorial Cover Slide (`cover`)**:
  - Added optional root `cover: true | { kicker, title, subtitle, meta, align, accent_bar }` in schema, parsers, and compiler (`_render_cover_slide()`), with `audit_deck` slide-number offset alignment.
- **Agent-Directed Spatial Composition (`geometry`, `anchor`, `z_index`, `group`)**:
  - Added normalized `[0..1]` spatial positioning (`geometry` with `rotation`), 9-point relative `anchor` placement with topological resolution and cycle detection, `z_index` render ordering, and `group` composition identifiers across `keyflow/schema/`, `keyflow/layouts/canvas.py`, and `keyflow/compiler.py`.
  - Upgraded `keyflow/audit/geometry.py` to allow intentional overlap across distinct `z_index` layers while strictly catching same-layer collisions.
- **Three-Tier Audit & Visual Critic Diagnostics**:
  - Added `tier: "engineering" | "content" | "critique"` to `AuditFinding`; `--strict` now blocks only on `engineering` and `content` issues, keeping `critique` findings (`visual_monotony`, `card_text_bloat`, `design_critique`, `intent_form_alignment`) non-blocking.
  - Added non-blocking `design_critique` signals for uncrafted fallback stacks, unmarked forecast series (`2026E`), and flat dense tables.
- **Visual Director -> Critic Workflow**:
  - Replaced closed 10-way `visual_intent` enum with open-ended structured design briefs (`audience_takeaway`, `visual_metaphor`, `visual_focus`, `relationships`, `emotional_tone`).
  - Refactored `keyflow/outline.py` to emit objective `content_signals` without prescribing components, and added `skills/keyflow/references/visual_critic_rubric.md`.

---

## [0.3.2] - 2026-11-27

### Added
- **Batch 1 & Batch 2 Visual Building Blocks**:
  - Added `surface: "accent_bar"` for `card` / `callout` (borderless tinted fill + 4.5px left semantic accent bar).
  - Added `table.cell_tones` (`"good" | "bad" | "neutral" | null`) for semantic cell coloring with contrast-safe text and `table.target_rows` for left target-row accent bars.
  - Added `chart.highlight_categories` and `chart.estimate_from` across `bar`, `column`, `line`, and `area` charts (highlighting target categories, dimming/dashing forecast segments, and shading the forecast region on line/area charts).
  - Added `chart_type: "football_field"` horizontal min–median–max range bar chart with vertical `reference_lines` (`label`, `value`, `color_hex`) and top pill badges.
  - Added `chart_type: "radar"` multi-axis polygon spider chart with concentric grid rings, dashed benchmark polygons, and axis highlighting.
  - Added `chart_type: "progress_bars"` horizontal capsule proportion bars with automatic top-line percentage badges.
  - Added `gauge` mini-widgets on `card` / `callout` (`type: "ring"` circular arc progress gauge and `type: "range"` horizontal slider track with marker dot).
- **Visual Intent Contract & Diversity Audit**:
  - Added `scene.visual_intent` contract, `recommended_visual_intents` signals in [keyflow/outline.py](keyflow/outline.py), `intent_form_alignment` & `visual_monotony` checks in [keyflow/audit/](keyflow/audit/), and Stage 0 Visual Intent guidance in [skills/keyflow/SKILL.md](skills/keyflow/SKILL.md).
- **Design System & Magic Move Hardening**:
  - Added 1.25 modular typography scale, unified 80px margins, elevation tokens, and `border_visibility` / `series_distinguishability` aesthetic audits.
  - Emitted independent per-line textboxes on cards aligned with `group_dashed` Magic Move IDs and baseline stub anchors with unified `corner_px=0.0` paths for smooth Magic Move bar growth.
  - Added `unpack_breakdown` in-place group unpack snippet template.

### Fixed
- **Table & Typography Polish**: Unified table header row strokes, added alternating tint on `highlight_cols`, tightened text-fit factor, and prevented docked ribbon title clipping.
- **Chart & Audit Fidelity**: Fixed `waterfall` and `comparison_matrix` takeaway contrast, centered wide charts, added box textbox geometry audits, and resolved P0 story fidelity gaps.

---

## [0.3.1] - 2026-11-26

### Added
- **Modular Registry Architecture & Reusable Snippets**:
  - Modularized layout solvers, canvas object renderers, schema validators, and audit checks into registry-based packages (`keyflow/layouts/`, `keyflow/objects/`, `keyflow/schema/`, `keyflow/audit/`).
  - Added reusable freeform canvas snippets library (`keyflow/snippets.py`), `surface` styles (`filled`, `ghost`, `borderless`), `card.align`, and canvas `sequence` diagram arcs.
  - Unlocked custom `.json` theme paths and style overrides in `keyflow-mcp`, plus cross-page consistency checks and benchmark suite.

### Changed
- **Theme Visual Differentiation**: Differentiated `midnight_indigo`, `paper_light`, and `slate_dark` visual languages (including monochrome + single-accent refinement and `paper_light` orange contrast boost).

### Fixed
- **MCP Security Hardening**: Hardened MCP path boundaries, isolated builtin snippets, and capped JSON input limits.

---

## [0.3.0] - 2026-11-26

### Added
- **Freeform Compositional Canvas (`layout: "canvas"`, default `use_templates: false`)**:
  - Added 12-column `grid`, non-overlapping `regions` (`stack`, `row`, `grid`), custom `palette` overrides, and 7 composable canvas object types (`card`, `callout`, `textbox`, `shape`, `chart`, `table`, and inline `diagram`) plus cross-object `connectors`.
  - Added `use_templates` toggle (`--use-templates` in CLI, `use_templates: true` in MCP/JSON) to enforce preset-only layouts when desired.
  - Added [examples/freeform_canvas_stage1.json](examples/freeform_canvas_stage1.json) and updated `README.md` / `README.zh-CN.md` / `skills/keyflow/SKILL.md`.
- **10 Data-Driven Chart Types & Native Tables**:
  - Added dual-path chart compilation (`render_mode`: `auto` | `vector` | `native`): static `reveal: "whole"` charts compile as native editable `.keyx` `Chart` objects (including `COLUMNS_AS_SERIES` per-slice `PieChart`/`DonutChart` mapping), while progressive `by_series` / `by_category` charts compile as pure `Shape` + `Textbox` vectors with locked cluster widths for zero-jitter Keynote Magic Move.
  - Added progressive vector `waterfall` chart (`chart_type: "waterfall"`) with cumulative axis bounds, start/total vs. positive/negative delta styling, dashed bridge connectors, zero-baseline rendering, and collision-safe value labels.
  - Added native `.keyx` `Table` compilation with `by_row` / `by_column` progressive reveal and `highlight_rows` / `highlight_cols`.
- **Step Pacing & Inline Diagram Decomposition**:
  - Added `step`-based canvas pacing, progressive `chart` (`by_series` / `by_category`) and `table` (`by_row` / `by_column`) expansion, and node-by-node / layer-by-layer progressive decomposition for inline `diagram` objects in [keyflow/pace.py](keyflow/pace.py).
- **Regression & Packaging Hardening**:
  - Added P1-A Magic Move cross-frame geometry regression harness (`_assert_magic_move_stable`) in [tests/test_keyflow.py](tests/test_keyflow.py).
  - Bundled `keyflow/deck.schema.json` as wheel package data (`pyproject.toml`) with byte-identity test against `schemas/deck.schema.json`, and enabled feature-branch matrix CI in `.github/workflows/ci.yml`.

### Fixed
- **Bright Accent Auto-Contrast**: Added `_readable_text_rgb()` in [keyflow/compiler.py](keyflow/compiler.py) so bright `accent_fill_hex` or card fills automatically select dark legible text in `callout`/`card` payloads and `table.highlight_rows`.
- **Strict Schema Validation**: Added `_as_int()`, finite `_as_float()`, `_is_in()` unhashable enum/ref guards, chart axis/series checks, table highlight index bounds, region overlap detection, and `frames[].object_states` ref validation in [keyflow/schema.py](keyflow/schema.py).

---

## [0.2.0] - 2026-11-26

### Added
- **Stage 0 Narrative Brief & Structured `story_model` Contract**:
  - Formalized the three-stage narrative workflow (**Stage 0** Narrative Brief → **Stage 1** Scene Graph → **Stage 2** Progressive Pacing & Visual Audit) in [skills/keyflow/SKILL.md](skills/keyflow/SKILL.md) and [skills/keyflow/references/narrative_brief_template.md](skills/keyflow/references/narrative_brief_template.md).
  - Added optional root `story_model` (`core_question` + `claims` with `id`, `type`, `claim`, `source_quote`, `source_id`, `metric_scope`, `confidence`), per-scene `claim` & `metric_scope`, and element-level `evidence_refs` across [keyflow/schema.py](keyflow/schema.py) and [schemas/deck.schema.json](schemas/deck.schema.json).
- **Two-Tier Visual & Fidelity Audit Engine (`keyflow/audit.py`)**:
  - Added Tier 1 deterministic checks for canvas bounds, box/group/edge-label collisions, typography scale, text wrap overflow, narrow proportion segments, and cross-frame anchor stability (covering boxes, persistent edges, dividers, `proportion_bar`, `comparison_matrix`, and intra/cross-scene `pinned_flow` transitions).
  - Added automated `story_model` fidelity checks (`epistemic_mismatch`, `scope_mixing`, `unsourced_fact`, `dropped_story_claim`).
  - Added structured `target_id` and `suggested_action` hints on findings plus targeted `review_slides` / `review_pngs` routing across CLI (`keyflow audit`, `keyflow compile --preview-dir`) and MCP (`audit_storyboard`, `compile_keyx`).
  - Added compilation quality gates (`--fail-on-audit`, `--strict` in CLI; `fail_on_audit`, `strict` in MCP `compile_keyx`).
- **Mermaid & Single-Hero Layout Enhancements**:
  - Automatically folds 2–4 symmetric fan-out/convergence siblings in Mermaid flowcharts into grid/row group containers inside [keyflow/outline.py](keyflow/outline.py).
  - Added centerpiece sizing for single-card `metrics_cards` hero stat/thesis slides in [keyflow/layout.py](keyflow/layout.py).

### Changed
- **Compact Vector Master Backgrounds (~1,900× Smaller `.keyx`)**:
  - Replaced per-slide `1920×1080` inline base64 PNG noise backgrounds with a single shared vector gradient or solid `Fill` preset (`keyflow_bg_fill` in `presets.json`) while keeping `KeynoteTheme(name="White", locale="en_US")` metadata valid so Keynote opens decks cleanly with no theme warnings and ~15–25 KB archives instead of ~10–28 MB.
- **Single-Source Schema Contract**:
  - Updated `validate_deck()` in [keyflow/schema.py](keyflow/schema.py) to load allowed property sets directly from [schemas/deck.schema.json](schemas/deck.schema.json) and reject unknown fields across all object levels.
- **Documentation & Examples**:
  - Updated [examples/genres_showcase_stage1.json](examples/genres_showcase_stage1.json) to reflect all 10 supported layout modes and updated `README.md` / `SKILL.md`.

### Fixed
- **Topological Ordering & Cycle Detection (`flow_dag`)**: Replaced input-order-dependent parent resolution in `pace.py` and `layout.py` with Kahn's topological sort (`compute_dag_layers`) and rejected cyclic `flow_dag` dependencies during validation.
- **AppleScript Argument Safety**: Updated `export_slide_pngs()` in [keyflow/compiler.py](keyflow/compiler.py) to pass paths via `osascript -e ... <src> <out>` (`on run argv`) instead of string interpolation.
- **Defensive Schema Type Handling**: Hardened `validate_deck()` against malformed non-dict, non-list, boolean, or non-numeric LLM inputs so invalid payloads return clean `ValidationResult` errors.
- **YAML Frontmatter Stripping**: Updated [keyflow/outline.py](keyflow/outline.py) to strip leading YAML/Obsidian frontmatter (`--- ... ---`) before extracting titles and taglines.
- **MCP Pacing Status & Workspace Boundary**: Fixed `pace_storyboard` to return `paced: False` (and avoid writing invalid output) when post-pacing validation fails, and added optional `--workspace` / `KEYFLOW_MCP_WORKSPACE` root containment checks to [keyflow/mcp_server.py](keyflow/mcp_server.py).

---

## [0.1.0] - 2026-11-25

### Added
- **Two-Stage Article-to-Keynote Pipeline**:
  - Stage 1 Markdown skeleton & Mermaid extractor (`keyflow outline`) and full-state Scene Graph DSL.
  - Stage 2 deterministic progressive frame expansion (`keyflow pace`) supporting `standard` and `compact` densities.
- **10 Visual Layout Primitives & 3 Built-in Themes**:
  - Layouts: `horizontal_flow`, `vertical_flow`, `flow_dag`, `comparison`, `comparison_matrix`, `proportion_bar`, `metrics_cards`, `hub_spoke`, `architecture_evolution`, and `sequence_timeline`, plus deck-level `pinned_flow` context ribbon.
  - Themes: `slate_dark`, `midnight_indigo`, and `paper_light`.
- **Native `.keyx` Compiler & Magic Move Alignment**:
  - Layout-first geometry solver (`keyflow/layout.py`) ensuring zero element coordinate jitter across progressive steps.
  - Open-path `Shape` line and quadratic Bezier arc rendering (`keyflow/compiler.py`) for reliable Keynote Magic Move transitions.
- **CLI, Stdio MCP Server & CI**:
  - `keyflow` CLI and `keyflow-mcp` JSON-RPC 2.0 stdio server (`list_themes`, `extract_outline`, `pace_storyboard`, `validate_storyboard`, `compile_keyx`, `preview_keyx`).
  - Initial `pytest` suite and GitHub Actions CI matrix across Ubuntu & macOS (Python 3.13 / 3.14).
[0.4.0]: https://github.com/johhhhnny/keyflow/releases/tag/v0.4.0
[0.4.1]: https://github.com/johhhhnny/keyflow/releases/tag/v0.4.1
[0.4.2]: https://github.com/johhhhnny/keyflow/releases/tag/v0.4.2
[0.5.0]: https://github.com/johhhhnny/keyflow/releases/tag/v0.5.0

# KeyFlow

English | [简体中文](README.zh-CN.md)

> **Let KeyFlow tell the story behind your writing. KeyFlow turns your text into progressive, cleanly structured Apple Keynote presentations using visual language.**

Most presentation generators simply pack long paragraphs into bullet lists—hard to scan on screen and unhelpful while speaking. **KeyFlow takes the opposite route, letting clear visual structures and step-by-step pacing carry the explanation**:

- **Clean Slide Canvas**: Cards stay to 1–4 short words or key numbers; background explanations, full sentences, and supporting details move into Keynote Presenter Notes.
- **Step-by-Step Reveal Without Layout Shifts**: Nodes and connectors appear progressively across slides, and containers can unpack in place into dashed grids while keeping every existing element locked at the exact same coordinates.
- **Persistent Context Bar**: Multi-section decks can pin a compact overview flow at the top, automatically highlighting the active chapter in orange so the audience never loses the thread when zooming into details.
- **Native `.keyx` Output**: Compiles directly to Apple Keynote's open `.keyx` format without GUI scripting—ready to open, drag, tweak copy, or animate further in Keynote.

---

## Visual Preview

### With Apple Keynote Magic Move

KeyFlow builds every slide on locked coordinates and open-path vector shapes. Open the compiled `.keyx` in Keynote, select all slides, and add the **Magic Move** transition to get step-by-step progressive reveals:

<p align="center">
  <img src="docs/images/keyflow_readme_v5.gif" alt="KeyFlow + Apple Keynote Magic Move demo" width="100%" />
</p>

### Frame-by-Frame Coordinate Lock

Notice how every card stays locked in place while concepts, connectors, and curved branches unfold step by step:

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/preview_step1.jpg" alt="Step 1: Anchor node appears at its fixed position" width="100%" />
      <br />
      <sub><b>Step 1</b> · Anchor card (<code>STAGE 1</code>) locked at the starting coordinate</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/preview_step2.jpg" alt="Step 2: Backbone expands rightwards with transitions" width="100%" />
      <br />
      <sub><b>Step 2</b> · Main sequence grows right, anchor stays fixed</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/preview_step3.jpg" alt="Step 3: Fallback retry arc spotlighted" width="100%" />
      <br />
      <sub><b>Step 3</b> · Lower fallback arc spotlighted between check and draft</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/preview_step4.jpg" alt="Step 4: Full state-flow diagram revealed" width="100%" />
      <br />
      <sub><b>Step 4</b> · Full state timeline with forward spine and upper skip arc</sub>
    </td>
  </tr>
</table>

---

## Usage

### Option 1: Let Your AI Assistant Handle It (Recommended)

Copy and paste the prompt below to your AI assistant (Antigravity, Codex, Cursor, Harness, etc.) to install and configure KeyFlow automatically:

```text
Please install and configure KeyFlow for me (repository: https://github.com/johhhhnny/keyflow.git):
1. Clone the repository to an appropriate local folder and run `uv sync` to set up the Python environment (install `uv` first if it is not available);
2. Configure the KeyFlow MCP server in your client (stdio command: `uv run --directory <local-KeyFlow-path> keyflow-mcp`);
3. Install the Agent Skill from `<local-KeyFlow-path>/skills/keyflow/`;
4. Run one of the built-in examples afterward to confirm `.keyx` generation works cleanly.
```

KeyFlow ships with an **Agent Skill** ([skills/keyflow/SKILL.md](skills/keyflow/SKILL.md)) and an **MCP server** (`keyflow-mcp`). Once set up, hand any article, analysis report, or Markdown document to your AI assistant to follow the three-stage pipeline (**Stage 0** logical extraction & visual narrative brief → **Stage 1** full-state Scene Graph → **Stage 2** progressive pacing, Tier 1 visual audit, and `.keyx` compilation).

**MCP Client Configuration Example (stdio):**

```json
{
  "mcpServers": {
    "keyflow": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/KeyFlow", "keyflow-mcp"]
    }
  }
}
```

Available MCP tools:
- `extract_outline`: Extracts a semantic seed and source relationships from Markdown without selecting visual objects.
- `pace_storyboard`: Expands a Stage 1 full-state diagram into step-by-step presentation frames.
- `validate_storyboard`: Validates schema structure, node/edge references, and card text-density warnings.
- `audit_storyboard`: Runs deterministic visual self-checks (bounds, overlaps, cross-frame anchor lock across shapes, connectors and objects, scale, overflow) with structured `target_id` and `suggested_action` fix hints.
- `compile_keyx`: Compiles a deck into `.keyx`, returning visual `audit` metrics and optional `review_pngs` paths; supports `fail_on_audit` and `strict` quality gates.
- `preview_keyx`: Exports an existing `.keyx` presentation into per-slide PNG images.
- `list_palettes` (alias `list_themes`): Lists built-in palettes.
- `list_styles`: Lists design systems — type scale, density budget, allowed primitives, blueprints, default palette.
- `assets_report`: Inventories the deck's bitmaps and reports missing files, hash drift, generated images without a prompt, untracked files and low resolution.
- `compile_sample`: Compiles the first N slides, or the slides you name (`"slides": "2,5,9"`), so a deck can be judged before the rest exists.
- `verify_deck`: Compiles the whole deck, writes `contact.html`, and reports empty slides, unreadable kinds, tiny type and asset problems.

### Option 2: Two-Stage CLI Workflow

If you prefer full control over every scene—without manually maintaining dozens of intermediate frame lists—use KeyFlow's two-stage workflow (**design the full diagram first, then pace it automatically**):

1. **Extract a Stage 1 Full-State Structure (`--stage1`)**
   ```bash
   uv run keyflow outline -i path/to/article.md --stage1 -o stage1.json
   ```
   This extracts the narrative structure and source relationships without choosing cards or other visual objects for the agent. Canvas scenes may have an empty `objects` list until the agent selects explicit visual primitives; do that before pacing or compilation.

2. **Pace into Progressive Slides (`pace`)**
   ```bash
   uv run keyflow pace -i stage1.json -o storyboard.json --density standard
   ```
   `--density` supports `standard` (gradual step-by-step buildup) and `compact` (tighter pacing). Pass `--overwrite` to re-pace a deck that already has manual `frames`.

3. **Validate, Audit & Compile to `.keyx`**
   ```bash
   uv run keyflow validate -i storyboard.json
   uv run keyflow audit -i storyboard.json --strict
   uv run keyflow compile -i storyboard.json -o out/Presentation.keyx --palette slate_dark --fail-on-audit
   ```
   *(If you do not need custom frame edits, you can also pass `stage1.json` directly into `compile`, which auto-paces any scene without `frames`.)*

**Other Useful Commands:**
- `uv run keyflow palettes`: Inspect built-in palettes (alias: `keyflow themes`).
- `uv run keyflow preview -i out/Presentation.keyx -o out/png`: Export per-slide PNG previews from any existing `.keyx`.

### Requirements

- **Python 3.13+** ([uv](https://docs.astral.sh/uv/) is recommended for automatic Python and dependency management)
- **Apple Keynote** (for opening `.keyx` files, and optionally exporting per-slide PNG previews)

### Run the Built-in Examples

The repository includes 6 example storyboards across varying levels of complexity:

```bash
# Example 1: Minimal 6-frame concept walkthrough (direct Stage 1 compilation)
uv run keyflow compile -i examples/agent_skill_stage1.json -o out/AgentSkill.keyx

# Example 2: LLM sampling deep dive (pinned top flow + Softmax matrix + Top-p proportion bar)
uv run keyflow compile -i examples/llm_sampling_stage1.json -o out/LLM_Sampling.keyx

# Example 3: Freeform compositional canvas (vector progressive chart + native table)
uv run keyflow compile -i examples/freeform_canvas_stage1.json -o out/FreeformCanvas.keyx
```

Add `--preview-dir` on macOS to export per-slide PNG images via Keynote right after compilation:

```bash
uv run keyflow compile -i examples/llm_sampling_stage1.json -o out/LLM_Sampling.keyx --preview-dir out/preview
```

<details>
<summary>View all 2 built-in examples</summary>

- [examples/freeform_canvas_stage1.json](examples/freeform_canvas_stage1.json) — Canvas deck combining a custom `palette`, a pure-`Shape` progressive vector chart, a native `Table`, and a native `DonutChart` revealed step by step.
- [examples/equity_valuation_bespoke_stage1.json](examples/equity_valuation_bespoke_stage1.json) — Research-style canvas pages: a price-gap dashboard, a TTM waterfall, and a DCF fade curve with locked axes.

</details>

---

## Presentation Design Principles

KeyFlow's layouts and pacing rules are built around five practical presentation habits:

1. **Keep the Canvas Sparse; Put Details in Notes**
   Audiences struggle to read dense paragraphs while listening to a speaker. KeyFlow keeps card text to 1–4 words—structural anchors and key figures only—while pushing background context, constraints, and full prose into Keynote Presenter Notes.
2. **Grow Slide by Slide Without Moving Existing Elements**
   Complex workflows should not appear all at once, nor should older boxes jump around on the next click. KeyFlow builds from backbone to branches, or unpacks a node in place into a dashed child grid, while locking every visible element's position across frames.
3. **Keep the Big Picture Visible During Deep Dives**
   When diving into local data, formulas, or edge cases in a long talk, listeners easily lose track of where they are. Repeat the pipeline as a slim top-bar `card` row on detail slides, highlighting the current stage with the `accent` variant.
4. **Match the Visual Form to the Underlying Logic**
   Use topological DAGs for branches, segmented scales for proportions, trend-annotated matrices for multi-variable comparisons, and stacked columns for system evolution. Choosing the right visual structure removes half the verbal explanation.
5. **Designed to Pair Effortlessly with Magic Move**
   Because `.keyx` 1.0 focuses on static document structure without transition metadata, KeyFlow builds every slide specifically for zero-friction Magic Move in Keynote: existing cards stay locked at identical coordinates across progressive frames, and one `Cmd + A` → **Magic Move** turns the deck into a fluid animated walkthrough.

---

## Visual Layouts & Customization

### Freeform Compositional Canvas (the only scene layout)

Every scene is a canvas. Declare `grid` (12 columns by default), split it into non-overlapping `regions`
(`stack`, `row`, or `grid`), and place typed objects in them — or position objects explicitly with
`geometry` / `anchor`. KeyFlow solves the coordinates and locks them across progressive frames.

- **7 Object Types**: `card`, `callout`, `textbox`, `shape` (`rounded_rect`, `rect`, `ellipse`, `pill`, or
  a normalized `svg_path`), `chart` (13 chart types, including `waterfall`), `table` (native `.keyx` `Table`), and
  `image` (PNG/JPEG/WebP/GIF, carried inside the `.keyx` as Base64 so the file stays self-contained).
- **`image.fit`**: `fill` covers the box and crops the overhang through a native mask, `fit` letterboxes inside the
  box, `stretch` distorts. Images, and all nine native chart types, render in `keyflow preview --html`, so a deck can
  be reviewed without Keynote: bars carry value labels, the value axis is ticked on 1/2/2.5/5×10ⁿ steps, and a
  chart's `unit` is printed as the axis title — the same place Keynote puts it. `src` is a path relative to the deck JSON (or `--asset-root` / MCP `input_path`
  directory) or an inline `data:image/...;base64,...` URI, which is what you use for generated bitmaps.
- **Merged cells (`merges`)**: `table.merges` takes `[{row, col, row_span?, col_span?}, …]` where row `0` is the
  header row. The top-left cell keeps the content and the rest are blanked, matching Keynote's own rule.
- **Rich text (`runs`)**: a `textbox` may carry `runs: [{text, bold?, color_hex?, font_size?}, …]` instead of a plain
  `text`. Unset fields inherit the textbox style, and the audit still measures overflow against the concatenated
  string. Use it to emphasise one clause — `3.5×`, a product name, a warning — without breaking the line.
- **Nesting with `parent`**: set `parent: "<object id>"` on an object to place it inside that container — any drawable
  object works, so a caption can hang off a photo. Children stack one layer above their parent automatically, and a
  textbox fully covering an image is treated as a caption rather than a collision.
- **Shadow & reflection**: any `card`, `callout`, `shape`, `textbox` or `image` accepts `shadow: true` /
  `{radius, offset, opacity, angle, color_hex}` and `reflection: true` / `{opacity, fade}`. `shadow: false` opts out
  of the theme's `elevation_shadow`; leaving it unset inherits it. Tables and charts have no shadow in the `.keyx`
  format, so those settings warn instead of silently doing nothing.
- **Grouping is per frame (`grouping`)**: `parent` is the structural relationship; whether the cluster becomes one
  native `.keyx` `Group` is decided frame by frame. `"auto"` (default) groups a cluster once **every** member is
  visible and leaves it flat before that; `"grouped"` insists on grouping and fails validation if the frame is
  missing a member; `"split"` keeps the members as separate objects — use it on frames that pull a cluster apart so
  a child can move or appear on its own.
- **Hairlines are fine**: `shape` heights/widths may go down to `0.001` (~1pt), so rules, ticks and underlines are
  drawn at their real thickness instead of being floored to a 20pt block.
- **Geometry frame**: `geometry` is normalized inside the scene's **safe area** (x spans 80..1840pt of a 1920pt
  slide; y spans the area below the title band down to 72pt above the bottom). Porting a hand-placed layout means
  dividing by that safe width/height, not by the slide size.
- **Progressive reveal** comes from object `step` plus each object's own reveal rules: `chart.reveal`
  (`whole` / `by_series` / `by_category`) and `table.reveal` (`whole` / `by_row` / `by_column`).
- **Dual-path charts (`render_mode`: `auto` | `vector` | `native`)**: under `auto`, static `reveal: "whole"`
  charts compile to editable native Keynote `Chart` objects, while progressive charts and `waterfall` compile to
  pure `Shape` + `Textbox` vectors with pre-reserved series slots, so bar widths stay locked for Magic Move.
- **Custom palettes & story model**: `palette` tokens (with automatic light/dark text contrast) and the optional
  `story_model` evidence/scope auditing both work on any canvas scene.

The ten preset layouts (`horizontal_flow`, `vertical_flow`, `comparison`, `hub_spoke`, `flow_dag`,
`architecture_evolution`, `sequence_timeline`, `metrics_cards`, `proportion_bar`, `comparison_matrix`) were
removed in 0.4.0; old storyboards that declare them now fail validation with a migration hint.

### Sample First, Then Review the Whole Deck

Rebuilding twelve slides because the third one was wrong is the expensive failure. Two commands cut it:

```bash
uv run keyflow sample -i deck.json -n 3 -o out/sample   # compile the first 3 slides only
uv run keyflow verify -i deck.json -o out/verify       # whole deck + contact sheet + per-slide checks
```

`sample` truncates by **slides**, not scenes (pacing expands one scene into several frames) and writes `sample.keyx` plus `sample.html`, enough to judge style, type scale and density.

To review particular pages instead of the first few, name them:

```bash
uv run keyflow sample -i deck.json --slides 2,5,9 -o out/pick
```

`--slides` wins over `-n`. Numbers are 1-based slide positions across the whole deck; an out-of-range pick fails with `slide 9 out of range; this deck has 3 slides` instead of quietly compiling a deck with holes. The JSON reports `selected`, `slides` and `of_slides`.

`verify` writes `deck.keyx`, `deck.html`, and `contact.html` — every slide as a thumbnail on one page — and prints a per-slide report: empty slides, slides with no textbox, objects the preview cannot draw, type below 14pt. It exits non-zero when something is wrong, so it drops straight into CI.

Add `--vision` to rasterise one PNG per slide (headless Chrome/Chromium) plus a `slides/vision.json` checklist.

**Who looks at the images** — degrade in this order, and say which rung was used:

1. **The drafting model has vision** — read `slides/slide_XX.png` and answer the checklist in `vision.json`.
2. **The agent provides a vision tool** — hand over one PNG at a time with the same checklist.
3. **Neither** — ask the user to open `contact.html`, or state that the visual pass was skipped. Never claim a check you did not run.

`--vision` needs headless Chrome/Chromium (auto-detected, or set `KEYFLOW_CHROME`). When none is found the report says `"rasterizer": null`, which means: point the user at the contact sheet.

### Design Systems: `style`

Two layers, two questions. A **`palette`** answers "which colors and fonts" — 32 paint tokens, nothing about composition. A **`style`** answers "how this deck looks": which font sizes are allowed, how much a slide may hold, which primitives the visual direction can carry, and a few compositions worth starting from. That is why `style` is the only design choice you make; `palette` is the paint it starts from, overridable per deck or per scene.

```json
{ "title": "Q3 review", "style": "slate_dark", "scenes": [/* … */] }
```

Nine ship built in: `slate_dark` (dark technical/data), `paper_light` (light editorial/research), `midnight_indigo` (stage-lit narrative), plus six ported from [codex-ppt-skill](https://github.com/ningzimu/codex-ppt-skill) (MIT) — `clean_professional`, `mckinsey`, `academic_defense`, `data_dashboard`, `teaching_courseware`, `party_red`. The palettes and avoidance rules carried over; type scales, density and blueprints were authored for the compiler. The six directions that were not ported, and why, are in [`keyflow/styles/README.md`](keyflow/styles/README.md). Each carries:

- **`type_scale`** — the only sizes allowed, e.g. `92, 58, 40, 28, 22, 18`.
- **`density`** — `max_objects`, `max_cards`, plus `hero_max_objects` / `hero_font_size` for full-bleed statement slides.
- **`allowed_kinds`** — the primitives this direction carries (`paper_light` drops `callout`).
- **Audit on the card contract** — `card_text_bloat` (3+ text layers on one card),
  `primitive_monotony` (3 consecutive pages of cards and text only) and
  `no_structural_primitive` (5+ pages, no chart/table/image). A card is one line by
  default, two for a KPI (`metric + label`); the third layer belongs in `note`.
  Charts set their own data typography: `chart.value_label_size` (default 26 pt) and
  `chart.axis_label_size` (18 pt). A **callout takes no `badge`** — any kicker above a conclusion
raises `callout_badge`, because that line only ever repeated the genre (范式 / 论点 / 取舍).
- **`blueprints`** — reusable compositions such as `hero_statement`, `split_evidence`, `three_up`, `image_hero`, plus one signature composition per ported style (`exhibit`, `side_rail`, `method_flow`, `hero_metric`, `pull_quote`, `banner_opener`).
- **`typography`** — `line_spacing`, `title_tracking` / `body_tracking`, `title_font`, applied to text that does not override them (`tracking`, `line_spacing`, `italic`, `font_name` work per textbox and per run).

Naming a `style` also supplies its `palette` unless the deck sets one explicitly (`"palette": "paper_light"`, or `{"preset": "paper_light", "bg_hex": "#FBFAF7"}`). The old `"theme"` key still works and warns. The audit grows three checks: `style_type_scale` (a size off the ladder), `style_primitive` (a kind the style does not carry), `style_density` (a slide past its quota).

```bash
uv run keyflow styles                                          # list styles and their blueprints
uv run keyflow style show slate_dark                           # print the full spec
uv run keyflow style stamp slate_dark three_up -o draft.json   # stamp a compilable scene skeleton
```

Styles are plain JSON in `keyflow/styles/`; copy one and edit it to add your own — no code change required.

### Image Assets: Every Picture Says Where It Came From

Once a bitmap is bytes, a generated image, a stock photo, a screenshot and a hand-drawn sketch look identical. `keyflow assets` makes the deck account for itself:

```bash
keyflow assets -i deck.json                      # list every reference and its status
keyflow assets -i deck.json --add hero.png --kind generated \
  --prompt "dark blue gradient, no text" --model gpt-image-1
keyflow assets -i deck.json --check              # non-zero on errors, fits CI
```

The manifest (`assets/manifest.json`) records `sha256`, size, origin (`generated`/`stock`/`screenshot`/`user`/`diagram`), and for generated images the prompt and model. Errors: missing file, changed file, generated without provenance. Warnings: untracked file, orphan entry, inline data URI nobody can trace, and `low_resolution` — a bitmap smaller than the space it is stretched across (a 320 px file filling 960 px of a 1920×1080 slide will look soft). Sizes are read from the file header; no imaging library is involved. `keyflow verify` runs the same checks.

**Hard rule: never fake a substitute.** If generation is unavailable — no key, model can't do it, gateway errors — stop and tell the user this slide needs an image that cannot be produced right now. Do not draw a stand-in, drop in a grey box, or pretend the step happened.

### Themes, Card Elements & Global Flow Ribbon

- **9 Textured 1920×1080 Palettes** (via top-level `"palette"` or `--palette`):
  - `slate_dark` *(default)*: Matte charcoal-slate background with warm yellow titles and deep blue cards/dashed containers.
  - `midnight_indigo`: Midnight blue texture with amber headings and indigo cards.
  - `paper_light`: Warm off-white paper texture with crisp high-contrast blue cards for print or bright rooms.
- **Composable Card Elements**:
  Beyond the main `label`, cards accept an eyebrow `badge` (the subject — a unit, a year, a segment; never epistemic status such as `FACT`/`THESIS`, which `audit` rejects as `epistemic_badge`), hero `metric`, secondary `sublabel`, and semantic `variant` (`primary`, `accent`, `success`, `warn`, `muted`).

### Storyboard Authoring Tips

1. **Choose, Don't Default, Visual Objects**: Never turn headings, chapters, or logical nodes into cards automatically. Establish the scene's argument and focal relationship first, then explicitly choose `textbox`, `shape`, `chart`, `table`, or `card`; use a card only when a bounded information unit benefits from a container.
2. **Keep Intentional Card Text Concise**: When a card is deliberately selected, keep its main label to 1–4 words or ≤ 12 CJK characters; never put full prose paragraphs or bullet lists inside it.
3. **Use Presenter Notes**: Move background context, evidence, and full explanations into object/frame `note` fields, compiled into Keynote presenter notes.
4. **Lock Narrative First, Compose Second**: `outline --stage1` is a semantic seed, not a visual layout. Select object types and composition before running `pace`.

---

## Engineering Design

To keep presentations deterministic, reliable, and friendly to AI agents, KeyFlow makes five deliberate architectural choices:

1. **Declarative Compilation Pipeline, Zero GUI Automation**
   Instead of driving Keynote via fragile AppleScript clicks, KeyFlow runs as a pure compiler: Storyboard JSON → deterministic geometry (`layout.py`) → native `.keyx` archive (`compiler.py`, powered by `creator-studio-doc-format`). Building and validation require no Keynote window at all; Keynote is invoked only when exporting PNG previews.
2. **Two-Stage Split: Structure Design vs. Frame Pacing**
   Maintaining both final layout geometry and 10+ intermediate visibility states at once is error-prone for both humans and LLMs. `outline` (Stage 1) focuses strictly on target topology and layouts, while `pace.py` (Stage 2) deterministically derives step-by-step frames from topology order, container unpacking, and pacing density.
3. **Layout-First Geometry, Frame-by-Frame Visibility Projection**
   To eliminate element jitter across consecutive slides, the layout engine computes coordinates and collision-free routing **once** against the complete final scene. Each compiled slide is simply a visibility and emphasis slice of that fixed geometry. Moreover, instead of Keynote's dynamic `ConnectionLine` (which cross-fades unpredictably under Magic Move), `compiler.py` clips exact box-edge endpoints and quadratic Bezier curves into open-path `Shape` objects so lines match across slides just like cards.
4. **Schema Guardrails Let AI Focus on Semantics**
   Both the CLI and `keyflow-mcp` share strict validation via [schemas/deck.schema.json](schemas/deck.schema.json) and density checks (`schema.py`). AI agents decide structure, wording, and layout genre—while deterministic Python code handles pixel coordinates, typography hierarchy, theme palettes, and globally unique object IDs.
5. **Open, Editable Native Output**
   Because the output is a real `.keyx` document rather than flattened images, KeyFlow gives speakers a clean, structured 90%-finished deck they can freely adjust and polish inside Apple Keynote.

---

## Schema, License & Tests

- Repository: [https://github.com/johhhhnny/keyflow](https://github.com/johhhhnny/keyflow)
- Changelog: [CHANGELOG.md](CHANGELOG.md)
- License: [MIT License](LICENSE)
- Storyboard JSON Schema: [schemas/deck.schema.json](schemas/deck.schema.json)
- Run the automated test suite:
  ```bash
  uv run --extra dev pytest -v
  ```

---

## Acknowledgements

KeyFlow's visual storytelling approach and default matte-slate aesthetic (including the docked overview ribbon and zero-shift incremental builds) were deeply inspired by [马克的技术工作坊](https://www.youtube.com/@%E9%A9%AC%E5%85%8B%E7%9A%84%E6%8A%80%E6%9C%AF%E5%B7%A5%E4%BD%9C%E5%9D%8A) and the tutorial [Keynote 動畫製作全流程，以及我對 AI 動畫的一些看法](https://www.youtube.com/watch?v=5M0bwvHcFko).

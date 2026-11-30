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
- `audit_storyboard`: Runs deterministic visual self-checks (bounds, overlaps, cross-frame anchor lock across boxes/edges/`pinned_flow`/matrices, scale, overflow) with structured `target_id` and `suggested_action` fix hints.
- `compile_keyx`: Compiles a deck into `.keyx`, returning visual `audit` metrics and optional `review_pngs` paths; supports `fail_on_audit` and `strict` quality gates.
- `preview_keyx`: Exports an existing `.keyx` presentation into per-slide PNG images.
- `list_themes`: Lists built-in visual themes.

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
   uv run keyflow compile -i storyboard.json -o out/Presentation.keyx --theme slate_dark --fail-on-audit
   ```
   *(If you do not need custom frame edits, you can also pass `stage1.json` directly into `compile`, which auto-paces any scene without `frames`.)*

**Other Useful Commands:**
- `uv run keyflow themes`: Inspect built-in visual themes.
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

# Example 3: Freeform compositional canvas (vector progressive chart + native table + progressive inline diagram)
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
   When diving into local data, formulas, or edge cases in a long talk, listeners easily lose track of where they are. With `pinned_flow`, the opening slide centers the high-level pipeline, then docks it to the top bar on detail slides with the active stage highlighted in orange.
4. **Match the Visual Form to the Underlying Logic**
   Use topological DAGs for branches, segmented scales for proportions, trend-annotated matrices for multi-variable comparisons, and stacked columns for system evolution. Choosing the right visual structure removes half the verbal explanation.
5. **Designed to Pair Effortlessly with Magic Move**
   Because `.keyx` 1.0 focuses on static document structure without transition metadata, KeyFlow builds every slide specifically for zero-friction Magic Move in Keynote: existing cards stay locked at identical coordinates, `pinned_flow` transitions naturally from center overview to docked header, and one `Cmd + A` → **Magic Move** turns the deck into a fluid animated walkthrough.

---

## Visual Layouts & Customization

### Freeform Compositional Canvas (`layout: "canvas"`, default `use_templates: false`)

The freeform canvas is the object-first composition mode: every visible object must explicitly select `kind`. Explicitly select `layout` where possible; `canvas` may be inferred only from explicit `objects`, `grid`, `regions`, or `connectors` fields. A `nodes` list alone never implies a card flow. Partition the slide on a 12-column `grid` into non-overlapping `regions` (`stack`, `row`, or `grid`) and compose heterogeneous `.keyx` primitives:

- **6 Object Types**: `card`, `callout`, `textbox`, `shape` (`rounded_rect`, `rect`, `ellipse`, `pill`, or normalized `svg_path`), `chart` (13 chart types, including `waterfall`), and `table` (native `.keyx` `Table`).
- **Dual-Path Charts (`render_mode`: `auto` | `vector` | `native`)**: Under `auto` (default), static `reveal: "whole"` standard charts compile as editable native Keynote `Chart` objects, while progressive `by_series` / `by_category` charts and `waterfall` charts compile as pure `Shape` + `Textbox` vectors with pre-reserved series slots—keeping earlier bar widths and coordinates 100% locked for Apple Keynote **Magic Move**.
- **Custom Palette & Story Model**: `palette` tokens with automatic light/dark text contrast, plus optional `story_model` evidence/scope-purity auditing, apply to every canvas scene.

### Freeform Compositional Canvas (the only scene layout)

Every scene is a canvas. Declare `grid` (12 columns by default), split it into non-overlapping `regions`
(`stack`, `row`, or `grid`), and place typed objects in them — or position objects explicitly with
`geometry` / `anchor`. KeyFlow solves the coordinates and locks them across progressive frames.

- **6 Object Types**: `card`, `callout`, `textbox`, `shape` (`rounded_rect`, `rect`, `ellipse`, `pill`, or a
  normalized `svg_path`), `chart` (13 chart types, including `waterfall`), and `table` (native `.keyx` `Table`).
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

### Themes, Card Elements & Global Flow Ribbon

- **3 Textured 1920×1080 Themes** (via top-level `"theme"` or `--theme`):
  - `slate_dark` *(default)*: Matte charcoal-slate background with warm yellow titles and deep blue cards/dashed containers.
  - `midnight_indigo`: Midnight blue texture with amber headings and indigo cards.
  - `paper_light`: Warm off-white paper texture with crisp high-contrast blue cards for print or bright rooms.
- **Composable Card Elements**:
  Beyond the main `label`, cards accept an eyebrow `badge`, hero `metric`, secondary `sublabel`, and semantic `variant` (`primary`, `accent`, `success`, `warn`, `muted`).
- **Deck-Level Persistent Ribbon (`pinned_flow`)**:
  Define top-level pipeline nodes and dashed legend `groups`; bind each scene via `active_flow_node` so the docked header automatically highlights the current chapter in orange.

### Storyboard Authoring Tips

1. **Choose, Don't Default, Visual Objects**: Never turn headings, chapters, or logical nodes into cards automatically. Establish the scene's argument and focal relationship first, then explicitly choose `textbox`, `shape`, `chart`, `table`, `diagram`, or `card`; use a card only when a bounded information unit benefits from a container.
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

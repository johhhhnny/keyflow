---
name: keyflow
description: Distill technical articles, analytical essays, or README files into narrative-first, progressive Apple Keynote (.keyx) presentations using a three-stage workflow (Stage 0 Narrative Brief -> Stage 1 Full-State Scene Graph -> Stage 2 Progressive Pacing & Visual Audit).
---

# KeyFlow: Narrative-First Article-to-Keynote Storytelling

KeyFlow separates **story & logical architecture** (Stage 0) from **visual scene topology** (Stage 1) and **progressive animation & verification** (Stage 2). Never mirror a document's table of contents blindly as bullet cards; extract the underlying argument and design a visual arc.

---

## Stage 0: Content Logic & Visual Narrative Planning (Before Writing JSON)

Before authoring any Scene Graph JSON, produce a concise **Stage 0 Narrative Brief** (see `references/narrative_brief_template.md`):

1. **Extract Logical Structure With Source Grounding (Not Section Headings)**:
   Tag source material into explicit epistemic units, each tied to a verifiable `source_quote` (or explicit calculation assumptions if derived):
   - `thesis`: core claim or central question the article argues
   - `fact` / `metric`: verifiable numbers, benchmarks, or primary-source observations — **never introduce unsourced figures to make a chart look complete**
   - `relation`: supply-chain, causal, or resource-allocation links between entities
   - `inference`: author interpretation or hypothesis — **never flatten inferences into settled facts**; record the `type` in the story model and put the qualifier in `note`, never as an on-slide badge (`audit` raises `epistemic_badge`)
   - `counter_evidence`: caveats, bottlenecks, or competing explanations
   - `conclusion`: synthesized takeaway conditioned strictly on the stated qualifiers
2. **Direct Like a Documentary Visual Designer (Open `visual_intent`, Not Component Lookup)**:
   Think like a commercial documentary director: understand the author's core conflict, causal mechanism, or surprising contrast, then **invent the visual language** that makes the audience *see* it immediately.
   - **Never map logic types mechanically to fixed templates**: Do not treat "profit -> waterfall" or "risks -> hub_spoke" as rules. You have full agency to **reject every preset layout and snippet** and compose freely with raw typography, shapes, charts, tables, and connectors.
   - **Express `visual_intent` as an open design brief** on each scene (instead of picking from a closed enum):
     ```json
     "visual_intent": {
       "audience_takeaway": "What the viewer must grasp in 3 seconds",
       "visual_metaphor": "Spatial or visual analogy (e.g. profit pool vs upstream/downstream squeeze)",
       "visual_focus": "What commands primary visual weight",
       "relationships": ["Entity A -> Entity B tension or flow"],
       "emotional_tone": "Investigative, restrained, high-contrast"
     }
     ```
   - **Full Visual Vocabulary Available When Needed**:
     - **Object-First Canvas (`layout: "canvas"`)**: Every visible primitive is an explicit object with an explicit `kind`. Supports two parallel spatial modes on the same slide:
       1. **Auto-Region Mode**: 12-column `grid` + non-overlapping `regions` (`stack`, `row`, `grid`) for structured cards, tables, and charts.
       2. **Agent-Directed Spatial Composition Mode**: Place any object freely via normalized `geometry` (`{"x", "y", "width", "height", "rotation"}` in `[0..1]` safe canvas), `anchor` (`{"to", "point", "offset_x", "offset_y", "width", "height"}`), `z_index` (layering order), and `group` (logical composition unit). Different `z_index` layers may overlap intentionally (e.g., background `shape` behind foreground `textbox`/callouts).
       Available primitives: `card` / `callout` (`surface`: `"filled" | "ghost" | "borderless" | "accent_bar"`, optional `gauge`: `{"type": "ring" | "range", ...}`), `textbox` (`font_size` in `10–140`), `shape` (`rounded_rect`, `rect`, `ellipse`, `pill`, or custom `svg_path`), `chart` (13 types: `column`, `bar`, `pie`, `donut`, `line`, `area`, `stacked_column`, `stacked_bar`, `scatter`, `waterfall`, `football_field`, `radar`, `progress_bars`, with `highlight_categories`, `estimate_from`, `reference_lines`), `table` (`cell_tones`, `target_rows`, `highlight_cols`, `highlight_rows`, `merges: [{row, col, row_span, col_span}]` where row 0 is the header), `textbox` rich text (`runs: [{text, bold?, color_hex?, font_size?}]` overrides the box style per span), `image` (`image: {src, fit, alt}`; `fit` = `fill` (cover + native mask crop) / `fit` (contain) / `stretch`; `src` is a path relative to the storyboard or a `data:image/...;base64,...` URI), `connectors`, and custom `palette`.
     - **Preset layouts were removed**: every scene is a freeform canvas. There is no `layout` other than `"canvas"`, and no `nodes` / `pinned_flow` / `proportion_bar` / `comparison_matrix`; compose the same ideas with typed objects (`card`, `callout`, `chart`, `table`, `shape`, `textbox`) inside `regions`.
3. **Design the Narrative Arc Across Scenes**:
   For each scene in the Stage 0 brief, define:
   - `visual_intent`: open-ended design description (`audience_takeaway`, `visual_metaphor`, `visual_focus`, `relationships`, `emotional_tone`)
   - `claim`: the single takeaway the audience must remember from this scene
   - `metric_scope`: exact denominator/unit/era when numbers appear
   - `source_quote`: verbatim anchor from the source text backing every metric or factual claim
   - `protagonist` & `supporting`: what takes visual focus (`variant: "accent"`, `active_flow_node`, `focus_nodes`) vs muted context
   - `transition_intent`: how this scene connects to the previous/next scene
4. **Content-to-Visual Fidelity & Anti-Overclaim Check (Gate Before Stage 1)**:
   Verify against the source before writing JSON:
   - Did any scene omit the central thesis, key competitors/market context, or counter-evidence?
   - **Source Traceability**: Does every number and fact trace to an explicit `source_quote` in the input (no ungrounded filler stats)?
   - **Metric-Scope Purity**: Does each numeric scene stick to one denominator/timeframe without mixing incompatible percentages?
   - **Anti-Overclaim Alignment**: Do titles, badges, and headlines preserve original qualifiers ("partially stopped", "gradually phasing out", "design target") rather than escalating them into absolutes?
   - Are author claims/inferences visually distinguished from verified data, with zero redundant restatements or fabricated padding nodes?

---

## Stage 1: Design Full-State Scene Graphs (Visual Director -> Critic Loop)

Before finalizing Stage 1 JSON, run the **Director -> Critic** loop (see `references/visual_critic_rubric.md`):
- **Sketch 2–3 Visual Metaphors for Pivotal Scenes**: For central thesis, value-chain conflict, or valuation synthesis slides, briefly compare 2–3 distinct compositions (e.g., asymmetric `geometry`/`anchor`/`z_index` spatial gravity vs. `football_field`/`progress_bars` scale vs. `radar`/matrix) and pick the one with the fastest 3-second comprehension.
- **Critique Before Tweaking**: If a slide looks like "boxes stacked in a grid" with no focal point, **redesign the spatial composition** rather than tweaking font sizes.

Translate the Stage 0 brief into clean Stage 1 scenes. Do **not** hand-write `frames` unless custom choreography is required:

1. **No Default Visual Primitive**: Explicitly choose `layout` and, for every visible canvas primitive, `kind`. Canvas may be inferred only from explicit canvas fields; a `nodes` list never implies a card layout. Do not turn headings, claims, or entities into cards by default. Begin with the argument and choose among typography (`textbox`), spatial geometry (`shape`), data displays (`chart`/`table`), diagrams, or a card only when a bounded information unit genuinely benefits from a container. A card is an opt-in choice, not a generic node renderer. If a composition is not yet justified, leave `objects` empty in the Stage 1 seed rather than inventing cards.
   **A card's default is one line; a KPI card is two.** `label` alone renders at the display tier of the
   card ladder (44/36/30 pt) and fills the card — it is a *statement*, not a caption in an empty box.
   `metric + label` is the KPI form, with the number at 48 pt and the name beneath it. A third layer
   (`sublabel`, or `badge + label + sublabel`) is the exception: `audit` raises `card_text_bloat` on any
   card with three or more layers, and the fix is to move that text into `note` (presenter notes). The
   library used to ship 26 three-line KPI cards; it now ships 59 one- or two-line cards and zero
   three-line ones, so `style stamp` cannot teach the bad shape either.

   Which primitive answers which question (choose before writing objects — a card is not the default
   container):

   | The point is… | Primitive |
   | --- | --- |
   | a magnitude on a scale | `chart` — pick the form from the table below, not by habit |
   | a set of enumerated rows / a comparison matrix | `table` (`highlight_rows`, `merges`, `cell_tones`) |
   | a subject, product, screenshot or photo | `image` (`fit: fill/fit/stretch`) |
   | one claim, or two lines of prose | `textbox` — plain typography, no container |
   | 2–5 discrete items that each need a frame | `card` (one line) |
   | one conclusion that closes a page | `callout` |

   **Chart forms are not interchangeable.** `column`/`bar` answer "how do these quantities compare",
   and they are the only form a two-column table of numbers can become — which is why decks that start
   from a table end up with twelve column charts. Read the question first:

   | The page asks… | Form | Shape of the data |
   | --- | --- | --- |
   | how do these categories compare now? | `column` / `bar` | one series, 3–7 categories |
   | how did it change over time? | `line` (points) / `area` (a stock or share) | ordered categories, 4+ periods |
   | what composes the total, and how does it shift? | `stacked_column` / `stacked_bar` | 2–3 series that sum per category |
   | what share is each part? | `pie` / `donut` | one series, ≤5 slices, sums to a whole |
   | which step contributed how much? | `waterfall` | deltas around a start and an end |
   | what is the plausible range, and where do we sit? | `football_field` | Low / Mid / High series + `reference_lines` |
   | how far along a goal are we? | `progress_bars` | one series of amounts or targets |
   | how does a profile compare across dimensions? | `radar` | 2 series over 5+ axes |
   | do two measures move together? | `scatter` | paired series |

   Three consecutive scenes built only from cards and text raise `primitive_monotony`; a deck of five or
   more scenes that never uses a chart, table or image raises `no_structural_primitive`; three or more
   charts where 70 % share one form raise `chart_monotony`. All three are critique-tier: they do not
   fail `--strict`, but they are the reviewer's "万物皆卡 / 万物皆柱" detector.

   When a card is intentionally selected, keep it to **one short `label` line** (1–4 words / ≤ 12 CJK chars). Do **not** pack `badge + label + sublabel` onto cards, and do **not** add epistemic badges (`"FACT"`, `"INFERENCE"`, `"THESIS"`, `"COUNTER"`)—express the author's intent through visual hierarchy, contrast, and spatial relationships, and move all explanations into `note` (Presenter Notes). A `badge` is an eyebrow naming the subject — a unit, a year, a segment — never an epistemic
label; `audit` raises `epistemic_badge` for `FACT` / `THESIS` / `INFERENCE` / `论点` / `推测` and
the rest of that vocabulary. A **callout carries no badge at all** (`callout_badge`): the kicker
above a conclusion only ever repeated the genre — 范式 / 论点 / 取舍 / 风险 — so the callout is
`label` (the claim) plus `sublabel` (the support), nothing above it. Add extra layers only when they serve an explicit visual purpose:
   - object `step` pacing for total -> parts decomposition across frames;
   - `metric`: hero number/stat for KPI or single-thesis centerpiece blocks (e.g., `"75%"`, `"10×"`, `"0 依赖"`);
   - `variant`: `"primary"` | `"accent"` (yellow highlight) | `"success"` (teal-green) | `"warn"` (amber) | `"muted"`
   - `surface`: `"filled"` (solid container) | `"ghost"` (border-only lightweight frame) | `"borderless"` (no fill/border; prefer open editorial typography for hero stats and core thesis statements instead of wrapping them in cards)
   Put all prose explanations, caveats, citations, and presenter context into each node/child's **`note`** field (and scene `intro_note`).
2. **Break Out of the Fixed Top-Header & 12-Col Grid Skeleton**:
   - **Full-Canvas Freedom (`show_title: false`)**: Set `"show_title": false` on `canvas` scenes whenever a centered hero statement, asymmetric split, or full-bleed visual should own the top of the slide instead of the fixed `y=86` header bar.
   - **Depth Without Noise**: `shadow` and `reflection` are per-object (`shadow: {radius, offset, opacity, angle, color_hex}`, `reflection: {opacity, fade}`); `shadow: false` cancels a palette's `elevation_shadow`. Use one focal card with a real shadow instead of shadowing every box — tables and charts cannot carry either.
   - **Captions Ride Their Image**: any drawable object can be a container, so put a caption on a photo with `parent: "<image id>"` and place it fully inside the image rect; a textbox fully covering an image is not an overlap.
   - **Name A Style First**: set root `"style": "slate_dark" | "paper_light" | "midnight_indigo"` before writing objects. It fixes the type scale (e.g. 92/58/40/28/22/18), the per-slide object and card budgets, and which primitives the direction carries; `audit` fails strict on any size or kind that breaks it. Start from `keyflow style stamp <style> <blueprint>` instead of a blank canvas.
   - **Rules Are Shapes, Not Boxes**: a `shape` may be 0.001 (~1pt) thick, so dividers, ticks and underlines are drawn at their real weight; do not fake them with 20pt bars.
   - **`audit --strict` Now Fails On Schema Warnings**: label density, mixed group steps, 1x1 merges and unsupported shadow kinds block a strict audit. Run `keyflow validate` and fix every warning instead of treating a green audit as complete.
   - **Containers Use `parent`**: declare `parent` on a pill/caption that sits inside a panel; the compiler stacks it above the container, the overlap audit treats the pair as nesting, and the cluster compiles into one native `Group` once all members are on the slide. **Grouping is per frame**: `frames[i].grouping` = `"auto"` (default, group only when complete), `"grouped"` (must be complete or validation fails), `"split"` (keep members separate — use it for frames that move or reveal a child on its own). Reserve `z_index` for layering between unrelated objects.
   - **`geometry` Is Safe-Area Relative**: normalized 0..1 inside the safe box (80..1840pt wide; below the title band to 72pt above the bottom), so a pixel-exact port divides by that box, not by 1920x1080.
   - **Spatial `geometry` / `anchor` / `z_index` First**: Prefer normalized `[0..1]` `geometry` (`{x, y, w, h, rotation}`) and relative `anchor` (`object_id`, `point`, `offset`) over `12-col grid + regions` so slides do not collapse into identical rectangular grid boxes.
   - **Break Component & Color Uniformity**: Vary `style_config.card_corner_px`, `surface` (`borderless`, `accent_bar`, `ghost`), custom SVG `shape` paths, and custom `palette` / `fill_hex` / `color_hex` instead of leaving every deck in identical rounded-rect theme defaults.
3. **Structured Story Model & Evidence Grounding (Recommended for Analytical Decks)**:
   Include optional `story_model` at the deck root (`core_question`, `claims`: `id`, `type`, `claim`, `source_quote`, `source_id`, `metric_scope`), set per-scene `claim` & `metric_scope`, and link elements via `evidence_refs: [...]`. `keyflow audit` keeps the classification in the story model: it flags `scope_mixing` across incompatible denominators, warns on `unsourced_fact`, catches dropped `thesis` / `counter_evidence` claims, and raises `epistemic_badge` if that classification is printed on the slide instead.
3. **Optional Cover Slide (`cover`)**:
   Set root `"cover": true` or `"cover": {"kicker": "...", "title": "...", "subtitle": "...", "meta": "...", "align": "left" | "center", "accent_bar": true}` to generate an editorial cover slide as Slide 1 (omitted by default).
4. **Optional Structural Seed for Long Articles**:
   Run `uv run keyflow outline -i article.md --stage1 -o starter.json` (or MCP `extract_outline`) only as a mechanical starting skeleton — replace generic chapter summaries with your Stage 0 narrative plan.
5. **Optional Reference Snippets (`keyflow snippets`)**:
   `uv run keyflow snippets` (or `--show <id>` / MCP `list_snippets`) provides **optional structural reference examples only** (`chart_with_takeaway`, `two_column_counter`, `kpi_waterfall_breakdown`, `architecture_with_table`, `thesis_evidence_matrix`, `trend_area_milestones`, `range_football_field`, `progress_to_target`)—the last three exist because `column` was the only chart form with a worked example. Do **not** reuse them as a default skeleton across slides.
   - **Whole -> Parts**: When decomposing a concept into 2–4 sub-capabilities, compose the parent and the parts as independently typed canvas objects (`card`, `callout`, `shape` + `connectors`) rather than defaulting to nested cards or node trees.
   - **Nonlinear Flows**: Sequence/retry semantics must be expressed with explicit `connectors` plus `card` objects (the inline `diagram` primitive was removed).

---

## Review Loop: Sample First, Then The Whole Deck

Do not author twelve slides blind.

- `keyflow sample -i deck.json -n 3 -o out/sample` compiles only the first N slides (frames, not scenes) and writes `sample.html` — judge style, type scale and density here before writing more. `--slides 2,5,9` picks named pages instead and wins over `-n`; out-of-range numbers fail with the deck's real slide count.
- `keyflow verify -i deck.json -o out/verify` compiles the whole deck, writes `contact.html` (every slide as a thumbnail on one page) and prints a per-slide report: empty slides, slides with no textbox, kinds the preview cannot draw, type below 14pt. It exits non-zero on those findings.
- `keyflow verify ... --vision` also rasterises one PNG per slide (Chrome/Chromium headless) and writes `slides/vision.json` + `slides/vision.md`: the checklist plus the manifest of images.

**Who looks at the images** — degrade in this order, and say which rung you used:

1. **The drafting model has vision** — read `slides/slide_XX.png` directly and answer the checks in `vision.json`.
2. **The agent provides a vision tool** — hand each PNG to it one at a time with the same checklist; never batch a whole deck into one call and invent per-slide verdicts.
3. **Neither** — tell the user to open `contact.html` and review it themselves, or state plainly that the visual pass was skipped. Do not claim a visual check you did not perform.

If `verify --vision` reports `"rasterizer": null`, no headless browser was found: point the user at `contact.html` rather than silently dropping the check.

## Images: Record The Origin, Never Fake The Picture

Every `image` an object points at must have a manifest entry in `assets/manifest.json`:

```bash
keyflow assets -i deck.json                     # what the deck references, and its status
keyflow assets -i deck.json --add hero.png --kind generated --prompt "..." --model "..."
keyflow assets -i deck.json --check             # error-level findings exit non-zero
```

`--kind` is one of `generated` / `stock` / `screenshot` / `user` / `diagram`. Generated images **must** record `--prompt` and `--model`; the command refuses otherwise. Replacing a file without re-adding it is `asset_changed` and fails the check.

Resolution is checked against the slide: at 1920×1080, `geometry.width: 0.5` needs 960 real pixels. A `low_resolution` warning means the picture is being upscaled — ask for a larger render rather than shipping a soft one.

**When you cannot produce the image, say so and stop.** No local drawing, no gradient rectangle passed off as a hero image, no placeholder that reads as a finished slide. Report which slide needs what, and what blocked generation (no key, model lacks image support, gateway error). A deck with an honest hole is reviewable; a deck with a fake picture is not.

## Stage 2: Progressive Pacing, Quality-Gated Compile & Fidelity Loop

Once the Stage 1 topology satisfies your Stage 0 narrative check, run the **2-tier verification loop**:

1. **Three-Tier Audit (Engineering vs. Content vs. Critique)**:
   - Run `audit_storyboard` (MCP) or `uv run keyflow audit -i stage1.json --strict` before rendering.
   - `engineering` (bounds, collisions, coordinate stability) and `content` (`story_model` fidelity, scope mixing) findings block `--strict` compilation and must be fixed.
   - `critique` findings (`visual_monotony`, `card_text_bloat`, `primitive_monotony`, `no_structural_primitive`, `intent_form_alignment`) are **non-blocking design reflections**: if repeating a layout serves rigorous horizontal comparison across entities, keep it intentionally; otherwise use it as a cue to sharpen visual hierarchy.
2. **Tier 2 Keynote Render & Targeted PNG Inspection (macOS)**:
   - Expand and compile with audit gate enabled via `pace_storyboard` -> `compile_keyx(..., preview_dir=..., fail_on_audit=True)`, or CLI:
     ```bash
     uv run keyflow pace -i stage1.json -o storyboard.json --density standard
     uv run keyflow compile -i storyboard.json -o output.keyx --fail-on-audit --preview-dir ./preview
     ```
   - Inspect the PNGs listed in `audit.review_pngs` (all flagged slides plus slide 1 and each scene's final slide) for real Keynote text wrapping, breathing room, visual balance, connector clarity, and fidelity to the Stage 0 argument; make targeted node/scene edits and recompile once if needed.

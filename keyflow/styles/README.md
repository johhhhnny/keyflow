# Styles

Each `*.json` here is a design system: a type scale, per-slide density budgets,
the primitives the direction can carry, and a few named blueprints the CLI can
stamp (`keyflow style stamp <style> <blueprint>`). The paint lives in the palette the
style points at; `provenance` records where the direction came from.

Styles are data. Copy one, change the numbers, drop it back in — no code change.

## Built in

| Style | Palette | Look | Best for |
|---|---|---|---|
| `slate_dark` | slate_dark | deep graphite, ice-cyan accent, hairlines | technical reviews, data-heavy internal decks |
| `paper_light` | paper_light | warm paper, charcoal text, long-form body copy | research notes, read-later documents |
| `midnight_indigo` | midnight_indigo | deep indigo, gold accent, stage-lit | strategy narratives, roadmaps, fundraising |
| `clean_professional` | clean_professional | white field, one blue focus, teal secondary | product/ops reporting, proposal reviews |
| `mckinsey` | mckinsey | pale field, ink blue-gray, dense structure | consulting-style board material |
| `academic_defense` | academic_defense | white field, academic blue, formal red for conclusions | grant reviews, thesis defenses |
| `data_dashboard` | data_dashboard | white field, data blue with status colors | KPI reviews, operational analysis |
| `teaching_courseware` | teaching_courseware | navy teaching structure, light blue panels | courses, training, concept explainers |
| `party_red` | party_red | warm ivory, Chinese red, matte gold | government / state-owned enterprise reporting |

## Typography

Each style can set typographic defaults that the compiler applies to any textbox
that does not override them:

| Field | Meaning |
|---|---|
| `line_spacing` | line height as a multiple of the font size (`1.15` consulting-dense → `1.55` courseware-airy) |
| `title_tracking` | letter spacing in points for text at or above the second-largest scale step; negative tightens |
| `body_tracking` | letter spacing for everything smaller |
| `title_font` | optional family override for display text |

Objects may override any of them per textbox (`tracking`, `line_spacing`,
`italic`, `font_name`) or per run (`italic`, `tracking`). This is what makes two
styles look different beyond color: McKinsey runs at 1.15 leading with −0.9pt
title tracking, teaching courseware at 1.55 leading with +0.2pt.

Each ported style also carries one **signature blueprint** that only makes sense
in that direction — `exhibit` (chart + source line), `side_rail` (numbered left
rail), `method_flow` (three-step method), `hero_metric` (one oversized number),
`pull_quote` (editorial quote page), `banner_opener` (red banner opener).

## Ported from codex-ppt-skill

Six of the twelve directions in
[codex-ppt-skill](https://github.com/ningzimu/codex-ppt-skill) `references/` (MIT)
were ported: `clean_professional` (清爽专业风), `mckinsey` (麦肯锡风格),
`academic_defense` (科研答辩风), `data_dashboard` (数据仪表盘风),
`teaching_courseware` (教学课件风), `party_red` (党政红风格).

What carried over: the palettes, the avoidance rules ("orange is not a default
accent"), the density posture (consulting is dense, editorial is airy), and the
slide-role thinking behind the blueprints.

What did not: their `typography` and `canvas` sections are prose for an image
model — no point sizes, no budgets — so the type scale, density numbers and
blueprint geometry were authored here. Their palettes also assume raster
rendering: a `#E2E8F0` border on white is 1.23:1 and a blue/teal pair is 1.06:1,
both of which fail the theme contract (2.2:1 borders, 1.35:1 adjacent series), so
borders were darkened and series colors re-ordered until they passed.

## Not ported, and why

| Reference | Why not |
|---|---|
| 创意杂志风 (creative magazine) | Its identity is photographic: full-bleed imagery with editorial type layered over it. Our primitives cannot produce the imagery, so a deck in this style would be a wireframe. Revisit once generated bitmaps land (direction C). |
| 电子墨水杂志风 (e-ink magazine) | Built on paper grain, halftone and grayscale printing texture. We removed the noise-texture background in 0.4.0 precisely because nothing consumed it; reproducing this needs a texture pipeline we do not have. |
| 复古扁平插画风 (retro flat illustration) | The style *is* the illustration. Copy, cards and hairlines cannot carry it. |
| 手绘技术解释风 (hand-drawn technical) | Depends on hand-drawn strokes, arrows and annotation marks. Our `shape` paths are crisp vector geometry; faking a sketch look with clean lines is worse than not doing it. |
| 手绘白板风 (hand-drawn whiteboard) | Same as above plus a handwriting typeface — we compile real text with a system font, so the metaphor breaks immediately. |
| 温暖手工风 (warm handmade) | Paper cut-outs, tape, stitched edges, handmade collage. Needs authored assets per slide. |

The common thread: those six encode **imagery and material texture**, not
layout discipline. Porting them without the material produces a hollow imitation,
which is the failure mode we refuse (see the no-fake-fallback rule in the
codex-ppt skill itself).

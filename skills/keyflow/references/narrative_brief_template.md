# Stage 0 Narrative Brief Template & Fidelity Checklist

Use this template **before** writing Stage 1 Scene Graph JSON. Keep it concise — the goal is crisp argumentative clarity, not prose bloat.

## 1. Epistemic Extraction & Source-Grounding Schema

Distill the article into atomic semantic units, binding every number or factual claim to its source quote so hypotheses or unverified stats never leak in:

```json
{
  "claim": "Starlink accounts for ~79% of Falcon 9 missions in 2026 (up from ~54% in 2020)",
  "evidence_type": "reported_fact",
  "metric_scope": "Falcon 9 launch mission count share (%)",
  "source_quote": "2026年，Starlink 已经占到猎鹰9号任务的大约79%，而2020年这一比例约为54%。",
  "source_id": "10-K-2025"
}
```

| Type | Meaning | Visual Treatment in KeyFlow |
| :--- | :--- | :--- |
| `thesis` | Core question or central claim of the piece | Highlight early (an `accent` `card` with a hero `metric`); revisit at conclusion |
| `fact` / `metric` | Verifiable numbers, dates, or primary observations with explicit `source_quote` | Put exact numbers in a `card` `metric`, a `chart`, or a `table`; enforce one `metric_scope` per slide |
| `relation` | Upstream/downstream dependencies, resource contention, causal forks | `connectors` between typed objects, with labeled edges |
| `inference` | Author deduction, attribution, or projection | Say it plainly on the slide and qualify in `note`; the `type` stays in the story model |
| `counter_evidence` | Bottlenecks, exceptions, or rival explanations | A dedicated contrast `card` column (`variant: "warn"`) beside the baseline card |
| `conclusion` | Synthesized verdict preserving source qualifiers | Final scene keeping exact scope qualifiers (`"partially"`, `"gradually"`) instead of overclaiming absolutes |

`type` is a property of the claim, not a label to print. **Never** put it on the slide as
`badge: "FACT"` / `"THESIS"` / `"INFERENCE"` — the audience came for the subject, not for a
statement about our own confidence, and `audit` raises `epistemic_badge` when you do. A badge
names the subject: a unit (`$`, `%`), a period (`2023`), a segment (`PROFIT CENTER`).

---

## 2. Design Questions (Before Choosing Any Visual Form)

Ask these questions for each scene instead of looking up a fixed layout table:
- **What is the viewer's 3-second takeaway?** (`audience_takeaway`)
- **What visual metaphor makes the tension, gap, or mechanism obvious without reading prose?** (`visual_metaphor`)
- **What single element deserves primary visual weight, and what should recede?** (`visual_focus`)
- **If repeating the same layout across consecutive scenes, does it serve deliberate horizontal comparison?** (If yes, keep it intentionally; if not, rethink the composition.)

---

## 3. Worked Narrative Brief Sketch (Example: Industry Value-Chain Profit Debate)

```yaml
article_question: "Does one chip leader capture most AI infrastructure profits, and why?"
deck_arc:
  - scene_id: macro_chain
    role: overview
    claim: "AI compute value flows through five linked stages from lithography to cloud."
    visual_form: "pinned_flow (centered macro overview, no scene body cards)"
    protagonist: "Full 5-node value chain"
    transition_intent: "Establish shared mental map before zooming in."

  - scene_id: hero_margin_claim
    role: thesis
    claim: "Core hypothesis: compute silicon captures ~70%+ of incremental hardware gross profit."
    visual_form: "canvas: one hero metric card + one supporting figure"
    protagonist: "Hero gross-margin stat, qualified in the note"
    transition_intent: "Pin macro chain to top ribbon; highlight GPU node."

  - scene_id: profit_split
    role: evidence
    claim: "Compare estimated profit pool share across lithography, foundry, HBM, GPU, and cloud."
    visual_form: "canvas: stacked_column chart in the lower region, headline textbox above"
    protagonist: "GPU segment vs memory/foundry segments"
    transition_intent: "Ground the thesis quantitatively."

  - scene_id: pricing_power_vs_counter
    role: contrast
    claim: "High margin reflects CUDA lock-in & scarcity, offset by hyperscaler custom ASIC pressure."
    visual_form: "canvas: two column cards (Bull vs Counter-Evidence) with a table of dimensions"
    protagonist: "Moat metrics vs CapEx/ASIC risk rows"
    transition_intent: "Prevent one-sided cherry-picking before synthesis."

  - scene_id: causal_verdict
    role: synthesis
    claim: "Profit concentration holds near-term while ecosystem lock-in outpaces ASIC substitution."
    visual_form: "flow_dag (or comparison verdict)"
    protagonist: "Causal condition leading to verdict"
    transition_intent: "Close loop back to original thesis."
```

---

## 4. Pre-Compile Fidelity Checklist

Before finalizing Stage 1 JSON, confirm all seven checks:
1. **No Dropped Spine**: Core thesis, decisive metrics, competitor/market context, and strongest counter-evidence are all represented.
2. **Source Grounding**: Every key statistic or factual statement traces to an explicit `source_quote` (or explicit model assumption).
3. **Metric-Scope Isolation**: Each chart/slide enforces one denominator/era (`metric_scope`); revenue share and unit share are never blurred into one visual claim.
4. **Anti-Overclaim Alignment**: Headlines, badges, and takeaways preserve original qualifiers (`"partially"`, `"gradually"`, `"design target"`) without escalating them into absolutes.
5. **Fact vs. Inference Separation**: Speculative claims carry their qualifier in `note` and in the wording, never as an on-slide epistemic badge; the `type` field carries the classification.
6. **Visual Variety with Intent**: Consecutive scenes vary layout form from logic first (fork/split DAG, proportion, scale contrast, synthesis).
7. **Zero Filler Nodes & Magic Move Continuity**: Every card earns its pixels, and `pinned_flow` preserves IDs cleanly across scenes.

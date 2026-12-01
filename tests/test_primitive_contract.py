"""The primitive contract: how many lines a card carries, and how big a number is.

These pin the three review findings that came out of a real 12-slide deck:

* a card's default is one line — the 3-layer stack is the exception, and the
  library itself used to ship 26 three-line KPI cards;
* a deck that only ever uses cards is flagged, because the other primitives were
  never the problem — they were never chosen;
* the number a reader came for is set by the chart, not left at a 15pt literal.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from keyflow.audit import audit_deck
from keyflow.compiler import compile_deck


def _categories(report) -> set[str]:
    return {finding.category for finding in (*report.errors, *report.warnings)}


def _deck(scenes: list[dict], *, style: str = "slate_dark") -> dict:
    return {"title": "contract", "style": style, "scenes": scenes}


def _scene(sid: str, objects: list[dict], **extra) -> dict:
    return {"id": sid, "title": sid, "layout": "canvas", "show_title": False, "objects": objects, **extra}


def _textboxes(keyx: Path, slide: int = 0) -> list[dict]:
    with zipfile.ZipFile(keyx) as archive:
        main = json.loads(archive.read("main.json"))
    return [
        item["object"]["textbox"]
        for item in main["slides"][slide]["contents"]
        if "textbox" in item["object"] and item["object"]["textbox"].get("identifier", "").startswith("s1_")
    ]


def _font(textbox: dict) -> float:
    return textbox["paragraph_properties"]["character_properties"]["font_size"]


def test_single_line_card_is_a_statement_not_a_caption(tmp_path: Path) -> None:
    deck = _deck([_scene("s1", [{"id": "a", "kind": "card", "label": "只有一行"}] )])
    keyx = compile_deck(deck, tmp_path / "one.keyx")
    boxes = [tb for tb in _textboxes(keyx) if tb["identifier"].endswith("_a_caption")]
    assert len(boxes) == 1, [tb["identifier"] for tb in _textboxes(keyx)]
    assert _font(boxes[0]) >= 40.0, f"a lone line should take the display tier, got {_font(boxes[0])}"


def test_three_line_card_is_not_the_default_shape(tmp_path: Path) -> None:
    """label + sublabel stays legal, but it is no longer the shipped KPI shape."""
    styles = Path(__file__).resolve().parents[1] / "keyflow" / "styles"
    offenders = []
    for path in sorted(styles.glob("*.json")):
        style = json.loads(path.read_text())
        for blueprint in style.get("blueprints", []) or []:
            for obj in blueprint.get("objects", []) or []:
                if obj.get("kind") not in ("card", "callout"):
                    continue
                layers = [key for key in ("badge", "metric", "label", "sublabel") if obj.get(key)]
                if len(layers) >= 3:
                    offenders.append(f"{style.get('id')}/{blueprint.get('id')}/{obj.get('id')}: {layers}")
    assert offenders == [], "blueprints must ship 1- or 2-line cards:\n" + "\n".join(offenders)


def test_metric_card_keeps_the_number_above_the_name(tmp_path: Path) -> None:
    deck = _deck([_scene("s1", [{"id": "a", "kind": "card", "label": "成本", "metric": "3900 万"}])])
    keyx = compile_deck(deck, tmp_path / "kpi.keyx")
    boxes = {tb["identifier"].rsplit("_", 1)[-1]: tb for tb in _textboxes(keyx)}
    assert _font(boxes["metric"]) > _font(boxes["caption"])


def _card_scenes(n: int) -> list[dict]:
    return [
        _scene(f"c{i}", [{"id": f"k{j}", "kind": "card", "label": f"要点 {j}"} for j in range(3)])
        for i in range(n)
    ]


def test_primitive_monotony_flags_a_run_of_card_only_scenes() -> None:
    report = audit_deck(_deck(_card_scenes(3)))
    assert "primitive_monotony" in _categories(report)


def test_primitive_monotony_is_quiet_when_a_table_shows_up() -> None:
    scenes = _card_scenes(3)
    scenes[1]["objects"] = [
        {"id": "t", "kind": "table",
         "table": {"headers": ["a", "b"], "rows": [["1", "2"]]}},
    ]
    report = audit_deck(_deck(scenes))
    assert "primitive_monotony" not in _categories(report)


def _chart_scene(sid: str, chart_type: str) -> dict:
    return _scene(sid, [{
        "id": f"c_{sid}", "kind": "chart",
        "chart": {"chart_type": chart_type, "categories": ["A", "B"],
                  "series": [{"name": "S", "values": [1, 2]}]},
    }])


def test_chart_monotony_flags_one_form_for_every_question() -> None:
    deck = _deck([_chart_scene("a", "column"), _chart_scene("b", "column"), _chart_scene("c", "column")])
    assert "chart_monotony" in _categories(audit_deck(deck))


def test_chart_monotony_is_quiet_when_forms_differ() -> None:
    deck = _deck([_chart_scene("a", "column"), _chart_scene("b", "line"), _chart_scene("c", "waterfall")])
    assert "chart_monotony" not in _categories(audit_deck(deck))


def test_deck_without_any_structural_primitive_is_flagged() -> None:
    report = audit_deck(_deck(_card_scenes(5)))
    assert "no_structural_primitive" in _categories(report)


def test_every_callout_badge_is_flagged() -> None:
    """Any kicker on a callout repeats the genre; the rule does not depend on wording."""
    for badge in ("范式", "论点", "取舍", "HERO", "风险"):
        deck = _deck([_scene("s1", [{"id": "a", "kind": "callout", "label": "价格是唯一约束",
                                     "sublabel": "便宜才谈得上多行星", "badge": badge}])])
        assert "callout_badge" in _categories(audit_deck(deck)), badge


def test_callout_without_badge_is_clean() -> None:
    deck = _deck([_scene("s1", [{"id": "a", "kind": "callout", "label": "价格是唯一约束",
                                 "sublabel": "便宜才谈得上多行星"}])])
    assert "callout_badge" not in _categories(audit_deck(deck))


def test_framing_badge_on_a_card_is_flagged() -> None:
    """The vocabulary is a net, not the fix: the fix is that callouts have no kicker."""
    for badge in ("范式", "取舍", "洞察"):
        deck = _deck([_scene("s1", [{"id": "a", "kind": "card", "label": "要点", "badge": badge}])])
        assert "epistemic_badge" in _categories(audit_deck(deck)), badge


def test_epistemic_badge_is_flagged_on_slides() -> None:
    """Claim type is a story-model property; printing it spends a line on our own confidence."""
    for badge in ("FACT", "THESIS", "推论", "推测"):
        deck = _deck([_scene("s1", [{"id": "a", "kind": "card", "label": "要点", "badge": badge}])])
        report = audit_deck(deck)
        assert "epistemic_badge" in _categories(report), badge


def test_subject_badges_are_not_flagged() -> None:
    for badge in ("2023", "PROFIT CENTER", "成本", "$/kg"):
        deck = _deck([_scene("s1", [{"id": "a", "kind": "card", "label": "要点", "badge": badge}])])
        report = audit_deck(deck)
        assert "epistemic_badge" not in _categories(report), badge


def test_examples_do_not_ship_epistemic_badges() -> None:
    examples = Path(__file__).resolve().parents[1] / "examples"
    offenders = []
    for path in sorted(examples.glob("*.json")):
        raw = path.read_text()
        for token in ("THESIS", "INFERENCE", "FACT\"", "论点\"", "推测\""):
            if token in raw:
                offenders.append(f"{path.name}: {token}")
    assert offenders == [], offenders


def test_card_text_bloat_covers_metric_cards_too() -> None:
    deck = _deck([_scene("s1", [{
        "id": "a", "kind": "card", "metric": "3900 万", "label": "发动机", "sublabel": "39 台 × 100 万",
    }])])
    report = audit_deck(deck)
    assert "card_text_bloat" in _categories(report)

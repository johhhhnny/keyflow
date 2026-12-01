"""Review tooling: sample-first compile, the contact sheet, and the backdrop-aware audit."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from keyflow.audit import audit_deck
from keyflow.cli import main as cli_main
from keyflow.render.contact import build_contact_sheet, inspect_slides
from keyflow.schema import validate_deck


def _deck(scenes: int = 3, *, oversized: bool = False) -> dict:
    sc = []
    for i in range(scenes):
        sc.append({
            "id": f"s{i}", "title": f"Scene {i}", "layout": "canvas", "show_title": False,
            "objects": [
                {"id": f"h{i}", "kind": "textbox", "step": 1, "text": f"第 {i} 页",
                 "font_size": 58, "align": "left",
                 "geometry": {"x": 0.06, "y": 0.10, "width": 0.60, "height": 0.12}},
                {"id": f"c{i}", "kind": "card", "step": 1, "label": f"要点 {i}", "metric": str(i),
                 "geometry": {"x": 0.06, "y": 0.34, "width": 0.28, "height": 0.24}},
            ],
        })
    return {"title": "Review deck", "style": "slate_dark", "scenes": sc}


def test_sample_keeps_whole_scenes_until_the_slide_budget(tmp_path: Path, capsys) -> None:
    deck = _deck(4)
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")

    assert cli_main(["sample", "-i", str(src), "-n", "1", "-o", str(tmp_path / "one")]) == 0
    capsys.readouterr()

    with zipfile.ZipFile(tmp_path / "one" / "sample.keyx") as bundle:
        slides_one = len(json.loads(bundle.read("main.json"))["slides"])
    assert slides_one == 1

    assert cli_main(["sample", "-i", str(src), "-n", "3", "-o", str(tmp_path / "three")]) == 0
    with zipfile.ZipFile(tmp_path / "three" / "sample.keyx") as bundle:
        slides_three = len(json.loads(bundle.read("main.json"))["slides"])
    assert slides_three == 3
    assert (tmp_path / "three" / "sample.html").is_file()


def test_verify_writes_contact_sheet_and_reports_clean_slides(tmp_path: Path, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_deck(2), ensure_ascii=False), encoding="utf-8")

    code = cli_main(["verify", "-i", str(src), "-o", str(tmp_path / "out")])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["slides"] == 2
    assert Path(payload["contact_sheet"]).is_file()
    assert not [f for f in payload["slides_report"] if f["severity"] == "error"]


def test_contact_sheet_embeds_every_slide(tmp_path: Path) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_deck(3), ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    assert cli_main(["verify", "-i", str(src), "-o", str(out)]) == 0

    html = (out / "contact.html").read_text(encoding="utf-8")
    assert html.count('class="cell"') == 3
    assert html.count("<section") == 3


def test_inspect_slides_flags_empty_and_unsupported(tmp_path: Path) -> None:
    deck = _deck(1)
    keyx = tmp_path / "d.keyx"
    from keyflow.compiler import compile_deck

    compile_deck(deck, keyx)
    findings = inspect_slides(keyx)
    assert all(f["severity"] in ("info", "warning") for f in findings)
    assert any(f["code"] == "summary" for f in findings)


def test_text_on_a_coloured_band_is_measured_against_the_band() -> None:
    """White text on a red band must not be compared with the slide background."""
    from keyflow.styles import get_style

    style = get_style("party_red")
    blueprint = style.blueprint("banner_opener")
    deck = {
        "title": "Banner", "style": "party_red",
        "scenes": [{
            "id": "banner", "title": "banner", "layout": "canvas", "show_title": False,
            "objects": [
                {"id": "band", "kind": "shape", "shape_type": "rect", "fill_hex": "#C41E3A", "step": 1,
                 "geometry": {"x": 0.0, "y": 0.0, "width": 1.0, "height": 0.22}},
                {"id": "banner_title", "kind": "textbox", "step": 1, "parent": "band",
                 "text": "白字压在红底上", "font_size": 42, "color_hex": "#FFFFFF",
                 "geometry": {"x": 0.06, "y": 0.06, "width": 0.80, "height": 0.10}},
            ],
        }],
    }
    assert validate_deck(deck).valid is True
    rep = audit_deck(deck, strict=True)
    assert not [e for e in rep.errors if e.category == "low_contrast"], [e.message for e in rep.errors]

    # The same white text on paper would be unreadable, so the check still bites.
    bad = json.loads(json.dumps(deck))
    bad["style"] = "paper_light"
    bad["scenes"][0]["objects"][0]["fill_hex"] = "#FFFFFF"
    rep_bad = audit_deck(bad)
    assert any(e.category == "low_contrast" for e in rep_bad.errors)
    del blueprint


def _stepped_deck() -> dict:
    """One scene whose three steps become three slides once paced."""
    objects = []
    for step in (1, 2, 3):
        objects.append({
            "id": f"t{step}", "kind": "textbox", "step": step, "text": f"第 {step} 步",
            "font_size": 32, "align": "left",
            "geometry": {"x": 0.06, "y": 0.10 + 0.16 * step, "width": 0.6, "height": 0.1},
        })
    return {"title": "Stepped", "style": "slate_dark", "scenes": [{
        "id": "s0", "title": "Stepped", "layout": "canvas", "show_title": False,
        "objects": objects,
    }]}


def _slide_object_counts(keyx: Path) -> list[int]:
    with zipfile.ZipFile(keyx) as bundle:
        payload = json.loads(bundle.read("main.json"))
    return [len(slide["contents"]) for slide in payload["slides"]]


def test_sample_can_pick_slides_by_number(tmp_path: Path, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_stepped_deck(), ensure_ascii=False), encoding="utf-8")

    assert cli_main(["verify", "-i", str(src), "-o", str(tmp_path / "full")]) == 0
    capsys.readouterr()
    full = _slide_object_counts(tmp_path / "full" / "deck.keyx")
    assert len(full) == 3

    assert cli_main(["sample", "-i", str(src), "--slides", "2", "-o", str(tmp_path / "pick")]) == 0
    picked = json.loads(capsys.readouterr().out)
    assert picked["selected"] == [2] and picked["slides"] == 1 and picked["of_slides"] == 3
    # The picked slide is the *second* progressive state, not the first one.
    assert _slide_object_counts(tmp_path / "pick" / "sample.keyx") == [full[1]]


def test_sample_slides_take_precedence_over_count(tmp_path: Path, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_stepped_deck(), ensure_ascii=False), encoding="utf-8")

    assert cli_main(["sample", "-i", str(src), "-n", "1", "--slides", "1,3",
                     "-o", str(tmp_path / "both")]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["selected"] == [1, 3] and payload["slides"] == 2


def test_sample_rejects_slides_out_of_range(tmp_path: Path, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_stepped_deck(), ensure_ascii=False), encoding="utf-8")

    assert cli_main(["sample", "-i", str(src), "--slides", "2,9", "-o", str(tmp_path / "bad")]) == 1
    assert "slide 9 out of range" in capsys.readouterr().err
    assert not (tmp_path / "bad" / "sample.keyx").exists()


def test_sample_rejects_a_non_numeric_slide(tmp_path: Path, capsys) -> None:
    src = tmp_path / "deck.json"
    src.write_text(json.dumps(_stepped_deck(), ensure_ascii=False), encoding="utf-8")

    assert cli_main(["sample", "-i", str(src), "--slides", "2,x", "-o", str(tmp_path / "bad2")]) == 1
    assert "'x' is not a slide number" in capsys.readouterr().err

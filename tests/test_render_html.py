"""Tests for the dependency-free HTML preview renderer and its CLI wiring."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from keyflow.cli import main as cli_main
from keyflow.compiler import compile_deck
from keyflow.render import RenderResult, render_keyx_html

_PRESET_BG = {
    "identifier": "keyflow_bg_fill",
    "properties": {
        "gradient": {
            "stops": [
                {"fraction": 0.0, "color": {"rgba": {"red": 0.2, "green": 0.2, "blue": 0.2, "alpha": 1.0}}},
                {"fraction": 1.0, "color": {"rgba": {"red": 0.05, "green": 0.05, "blue": 0.06, "alpha": 1.0}}},
            ],
            "flavor": {"linear": {"angle": 135.0}},
        }
    },
}


def _write_keyx(path: Path, contents: list[dict], *, with_bg: bool = True) -> Path:
    slide = {"contents": [{"object": obj} for obj in contents]}
    if with_bg:
        slide["background"] = {"standard": {"preset_identifier": "keyflow_bg_fill"}}
    main = {"slide_size": {"width": 1920.0, "height": 1080.0}, "slides": [slide]}
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("main.json", json.dumps(main))
        archive.writestr("presets.json", json.dumps([_PRESET_BG]))
    return path


def _textbox(identifier: str, text: str, *, size: float = 32.0, font_name: str = "PingFang SC") -> dict:
    return {
        "textbox": {
            "identifier": identifier,
            "geometry": {"position": {"x": 100.0, "y": 100.0}, "size": {"width": 600.0, "height": 80.0}},
            "paragraph_properties": {
                "alignment": "center",
                "character_properties": {
                    "font_size": size,
                    "bold": True,
                    "font_name": font_name,
                    "character_fill": {"color": {"rgba": {"red": 1.0, "green": 1.0, "blue": 1.0, "alpha": 1.0}}},
                },
            },
            "layout_properties": {"vertical_alignment": "center"},
            "text": {"string": text},
        }
    }


def _shape(identifier: str, *, dash: str = "medium_dash") -> dict:
    return {
        "shape": {
            "identifier": identifier,
            "geometry": {"position": {"x": 50.0, "y": 300.0}, "size": {"width": 200.0, "height": 100.0}},
            "path": {"bezier": {"path": "M 0,0 H 1 V 1 H 0 Z"}},
            "fill": {"color": {"rgba": {"red": 0.1, "green": 0.2, "blue": 0.3, "alpha": 0.5}}},
            "stroke": {
                "line": {
                    "color": {"rgba": {"red": 0.9, "green": 0.3, "blue": 0.2, "alpha": 1.0}},
                    "width": 2.0,
                    "pattern": dash,
                }
            },
            "opacity": 0.75,
        }
    }


def _table() -> dict:
    header_cell = {
        "value": "Mode",
        "column_index": 0,
        "cell_properties": {
            "vertical_alignment": "center",
            "fill": {"color": {"rgba": {"red": 0.1, "green": 0.1, "blue": 0.2, "alpha": 1.0}}},
        },
        "text_properties": {
            "alignment": "center",
            "character_properties": {
                "font_size": 18.0,
                "bold": True,
                "character_fill": {"color": {"rgba": {"red": 1.0, "green": 0.8, "blue": 0.2, "alpha": 1.0}}},
            },
        },
    }
    body_cell = {
        "value": "Native Chart",
        "column_index": 0,
        "cell_properties": {"vertical_alignment": "center"},
        "text_properties": {"alignment": "left", "character_properties": {"font_size": 16.0}},
    }
    return {
        "table": {
            "identifier": "tbl",
            "geometry": {"position": {"x": 400.0, "y": 400.0}, "size": {"width": 600.0, "height": 200.0}},
            "number_of_columns": 1,
            "number_of_rows": 2,
            "default_column_width": 600.0,
            "default_row_height": 100.0,
            "column_headers": [{"title": "Mode", "column_width": 600.0}],
            "content": [
                {"row_index": 0, "row_height": 100.0, "cells": [header_cell]},
                {"row_index": 1, "row_height": 100.0, "cells": [body_cell]},
            ],
            "visual_properties": {
                "body_stroke_properties": {
                    "border_stroke": {
                        "line": {
                            "color": {"rgba": {"red": 0.5, "green": 0.5, "blue": 0.5, "alpha": 1.0}},
                            "width": 1.0,
                            "pattern": "solid",
                        }
                    }
                }
            },
        }
    }


def _donut() -> dict:
    return {
        "chart": {
            "donut": {
                "identifier": "donut",
                "geometry": {"position": {"x": 900.0, "y": 200.0}, "size": {"width": 400.0, "height": 400.0}},
                "data": {
                    "column_labels": ["Shapes", "Textboxes"],
                    "row_labels": ["Share"],
                    "rows": [{"values": [{"number": 70.0}, {"number": 30.0}]}],
                },
                "series": [{"series_index": 0, "show_value_labels": True}],
                "chart_colors": [
                    {"fill": {"color": {"rgba": {"red": 0.95, "green": 0.77, "blue": 0.31, "alpha": 1.0}}}},
                    {"fill": {"color": {"rgba": {"red": 0.17, "green": 0.42, "blue": 0.69, "alpha": 1.0}}}},
                ],
            }
        }
    }


def test_render_compiled_deck_reports_counts(tmp_path: Path) -> None:
    deck = {
        "title": "HTML preview",
        "palette": "slate_dark",
        "scenes": [
            {
                "id": "one",
                "title": "One",
                "layout": "canvas",
                "objects": [
                    {"id": "a", "kind": "card", "label": "甲", "step": 1,
                     "geometry": {"x": 0.05, "y": 0.3, "width": 0.3, "height": 0.2}},
                    {"id": "b", "kind": "card", "label": "乙", "step": 2,
                     "geometry": {"x": 0.55, "y": 0.3, "width": 0.3, "height": 0.2}},
                ],
                "connectors": [{"id": "e", "from": "a", "to": "b"}],
            },
            {
                "id": "two",
                "title": "Two",
                "layout": "canvas",
                "objects": [
                    {"id": "m", "kind": "card", "label": "指标", "metric": "10×", "step": 1,
                     "geometry": {"x": 0.2, "y": 0.3, "width": 0.5, "height": 0.25}},
                ],
            },
        ],
    }
    keyx = tmp_path / "deck.keyx"
    compile_deck(deck, keyx)

    result = render_keyx_html(keyx, tmp_path / "preview.html")
    assert isinstance(result, RenderResult)
    with zipfile.ZipFile(keyx) as archive:
        expected = len(json.loads(archive.read("main.json"))["slides"])
    assert result.slide_count == expected >= 2
    html = result.html_path.read_text(encoding="utf-8")
    assert html.count('class="slide"') == result.slide_count
    assert "linear-gradient(135deg" in html
    assert result.object_count > 0
    assert result.unsupported == {}


def test_render_escapes_text_and_keeps_geometry(tmp_path: Path) -> None:
    keyx = _write_keyx(tmp_path / "deck.keyx", [_textbox("t1", "<b>不是标签</b>"), _shape("s1")])
    html = render_keyx_html(keyx, tmp_path / "out.html").html_path.read_text(encoding="utf-8")
    assert "&lt;b&gt;不是标签&lt;/b&gt;" in html
    assert "<b>不是标签</b>" not in html
    assert "left:100px;top:100px;width:600px;height:80px" in html
    assert 'stroke-dasharray="6 4"' in html  # medium_dash at width 2
    assert 'opacity="0.75"' in html
    # PingFang SC lives in the default stack already, so it must not be prepended twice.
    assert "font-family:'Helvetica Neue', 'PingFang SC', 'Hiragino Sans GB'" in html
    assert html.count("'PingFang SC', 'PingFang SC'") == 0


def test_render_prepends_custom_font(tmp_path: Path) -> None:
    keyx = _write_keyx(tmp_path / "deck.keyx", [_textbox("t1", "自定义字体", font_name="Source Han Serif")])
    html = render_keyx_html(keyx, tmp_path / "out.html").html_path.read_text(encoding="utf-8")
    assert "font-family:'Source Han Serif', 'Helvetica Neue'" in html


def test_render_table_and_donut(tmp_path: Path) -> None:
    keyx = _write_keyx(tmp_path / "deck.keyx", [_table(), _donut()])
    result = render_keyx_html(keyx, tmp_path / "out.html")
    html = result.html_path.read_text(encoding="utf-8")
    assert result.unsupported == {}
    assert "Native Chart" in html
    assert "#ffcc33" in html.lower() or "rgba(242,196,79,1.0)" in html
    assert html.count("<line") == 0  # only border_stroke was declared
    assert html.count("<path") >= 2  # two donut slices
    assert ">70<" in html and ">30<" in html


def test_render_reports_unsupported_chart_kind(tmp_path: Path) -> None:
    waterfall = {
        "chart": {
            "waterfall": {
                "identifier": "wf",
                "geometry": {"position": {"x": 100.0, "y": 100.0}, "size": {"width": 300.0, "height": 200.0}},
                "data": {"column_labels": ["A"], "rows": [{"values": [{"number": 1.0}]}]},
            }
        }
    }
    keyx = _write_keyx(tmp_path / "deck.keyx", [waterfall, _textbox("t", "hello")])
    result = render_keyx_html(keyx, tmp_path / "out.html")
    html = result.html_path.read_text(encoding="utf-8")
    assert result.unsupported == {"chart": 1}
    assert "waterfall not rendered" in html
    assert result.to_dict()["unsupported"] == {"chart": 1}


def test_render_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        render_keyx_html(tmp_path / "nope.keyx", tmp_path / "out.html")


def test_cli_preview_html(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    deck = {
        "title": "CLI",
        "palette": "paper_light",
        "scenes": [{"id": "s", "title": "S", "layout": "canvas",
                    "objects": [
                        {"id": "l", "kind": "card", "label": "左", "step": 1,
                         "geometry": {"x": 0.05, "y": 0.3, "width": 0.35, "height": 0.2}},
                        {"id": "r", "kind": "card", "label": "右", "step": 2,
                         "geometry": {"x": 0.55, "y": 0.3, "width": 0.35, "height": 0.2}},
                    ]}],
    }
    keyx = tmp_path / "deck.keyx"
    compile_deck(deck, keyx)

    with zipfile.ZipFile(keyx) as archive:
        expected = len(json.loads(archive.read("main.json"))["slides"])
    assert cli_main(["preview", "-i", str(keyx), "-o", str(tmp_path / "html"), "--html"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["slides"] == expected
    assert Path(payload["html"]).exists()
    assert payload["html"].endswith("preview.html")
    assert payload["unsupported"] == {}


def _image_obj(identifier: str, *, with_mask: bool = True) -> dict:
    obj = {
        "image": {
            "identifier": identifier,
            "geometry": {"position": {"x": 200.0, "y": 150.0}, "size": {"width": 480.0, "height": 270.0}},
            "resource": {
                "base64_encoded": {
                    "string": "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAECAIAAAA8r+mnAAAAGUlEQVR42mO8Y2PDAAMJNgvgbCYGHIB0CQDupAKY6FyRogAAAABJRU5ErkJggg==",
                    "filename": "px.png",
                }
            },
            "opacity": 1.0,
            "description": "红蓝方块",
        }
    }
    if with_mask:
        obj["image"]["mask"] = {
            "geometry": {"position": {"x": 210.0, "y": 160.0}, "size": {"width": 460.0, "height": 200.0}}
        }
    return obj


def test_render_image_embeds_data_uri_and_clips_to_mask(tmp_path: Path) -> None:
    keyx = _write_keyx(tmp_path / "img.keyx", [_image_obj("s1_photo")])
    result = render_keyx_html(keyx, tmp_path / "preview.html")
    assert result.unsupported == {}
    html = result.html_path.read_text(encoding="utf-8")
    assert 'src="data:image/png;base64,' in html
    assert 'alt="红蓝方块"' in html
    # mask 收在 460x200，图片本体 480x270，按偏移量铺进裁剪框
    assert "width:460px;height:200px" in html, html[html.find('class="img"') :][:220]
    assert "left:-10px;top:-10px;width:480px;height:270px" in html


def test_render_image_without_mask_uses_own_box(tmp_path: Path) -> None:
    keyx = _write_keyx(tmp_path / "img2.keyx", [_image_obj("s1_photo", with_mask=False)])
    html = render_keyx_html(keyx, tmp_path / "p.html").html_path.read_text(encoding="utf-8")
    assert "width:480px;height:270px" in html
    assert "left:0px;top:0px;width:480px;height:270px" in html


def test_render_text_runs_emits_styled_spans(tmp_path: Path) -> None:
    obj = {
        "textbox": {
            "identifier": "s1_headline",
            "geometry": {"position": {"x": 100.0, "y": 100.0}, "size": {"width": 900.0, "height": 90.0}},
            "paragraph_properties": {
                "alignment": "left",
                "character_properties": {
                    "font_size": 40.0,
                    "bold": False,
                    "font_name": "PingFang SC",
                    "character_fill": {"color": {"rgba": {"red": 0.9, "green": 0.91, "blue": 0.93, "alpha": 1.0}}},
                },
            },
            "text": {
                "text_runs": [
                    {"string": "普通 ", "style": {"font_size": 40.0, "bold": False,
                                                "character_fill": {"color": {"rgba": {"red": 0.9, "green": 0.91, "blue": 0.93, "alpha": 1.0}}}}},
                    {"string": "重点", "style": {"font_size": 48.0, "bold": True,
                                                "character_fill": {"color": {"rgba": {"red": 0.96, "green": 0.77, "blue": 0.31, "alpha": 1.0}}}}},
                ]
            },
        }
    }
    keyx = _write_keyx(tmp_path / "runs.keyx", [obj])
    html = render_keyx_html(keyx, tmp_path / "p.html").html_path.read_text(encoding="utf-8")
    assert html.count("<span style=") == 2
    assert "重点" in html and "普通 " in html
    assert "font-size:48px;font-weight:700" in html
    assert "rgba(245,196,79,1.0)" in html or "rgba(244.8,196.35,79.05,1.0)" in html or "244.8" in html


def test_render_table_merge_draws_one_wide_cell(tmp_path: Path) -> None:
    def cell(value: str, index: int) -> dict:
        return {"value": value, "column_index": index,
                "cell_properties": {"fill": {"color": {"rgba": {"red": 0.2, "green": 0.2, "blue": 0.2, "alpha": 1.0}}}},
                "text_properties": {"alignment": "center",
                                    "character_properties": {"font_size": 18.0, "bold": False,
                                                             "character_fill": {"color": {"rgba": {"red": 1.0, "green": 1.0, "blue": 1.0, "alpha": 1.0}}}}}}

    obj = {
        "table": {
            "identifier": "s1_grid",
            "geometry": {"position": {"x": 0.0, "y": 0.0}, "size": {"width": 300.0, "height": 200.0}},
            "number_of_columns": 3,
            "number_of_rows": 2,
            "default_column_width": 100.0,
            "default_row_height": 100.0,
            "column_headers": [
                {"column_identifier": "c0", "title": "A", "column_width": 100.0},
                {"column_identifier": "c1", "title": "B", "column_width": 100.0},
                {"column_identifier": "c2", "title": "C", "column_width": 100.0},
            ],
            "content": [
                {"row_identifier": "r0", "row_height": 100.0,
                 "cells": [cell("A", 0), cell("B", 1), cell("C", 2)]},
                {"row_identifier": "r1", "row_height": 100.0,
                 "cells": [cell("D", 0), cell("E", 1), cell("F", 2)]},
            ],
            "merges": [{"row_column_id_range": {
                "top_left_row_identifier": "r0", "top_left_column_identifier": "c0",
                "bottom_right_row_identifier": "r0", "bottom_right_column_identifier": "c1",
            }}],
            "visual_properties": {},
        }
    }
    keyx = _write_keyx(tmp_path / "merge.keyx", [obj])
    html = render_keyx_html(keyx, tmp_path / "p.html").html_path.read_text(encoding="utf-8")
    # 合并后的单元格宽 200（两列），且被覆盖的 "B" 不再单独绘制
    assert 'width="200.0" height="100.0" fill="rgba(51.0,51.0,51.0,1.0)"' in html or 'width="200" height="100"' in html
    assert ">C<" in html and ">D<" in html


def test_render_shape_shadow_and_reflection(tmp_path: Path) -> None:
    def shape(ident: str, *, shadow: bool, reflection: bool) -> dict:
        payload = {
            "identifier": ident,
            "geometry": {"position": {"x": 100.0, "y": 100.0}, "size": {"width": 200.0, "height": 120.0}},
            "path": {"bezier": {"path": "M 0,0 H 1 V 1 H 0 Z"}},
            "fill": {"color": {"rgba": {"red": 0.2, "green": 0.3, "blue": 0.4, "alpha": 1.0}}},
            "opacity": 1.0,
        }
        if shadow:
            payload["shadow"] = {"dropShadow": {"angle": 270.0, "offset": 8.0, "radius": 16.0, "opacity": 0.5}}
        if reflection:
            payload["reflection"] = {"opacity": 0.4, "fade_acceleration": 1.5}
        return {"shape": payload}

    keyx = _write_keyx(tmp_path / "decor.keyx", [shape("s1_a", shadow=True, reflection=False),
                                                shape("s1_b", shadow=False, reflection=True)])
    html = render_keyx_html(keyx, tmp_path / "p.html").html_path.read_text(encoding="utf-8")
    assert 'filter="drop-shadow(-0px 8px 16px rgba(0,0,0,0.5))"' in html
    assert 'id="rc_s1_b"' in html and 'clip-path="url(#rc_s1_b)"' in html
    assert 'id="rf_s1_b"' in html


def test_render_native_charts_draw_geometry_not_placeholders(tmp_path: Path) -> None:
    from keyflow.compiler import compile_deck

    series = [{"name": "甲", "values": [12, 18, 15, 24]}, {"name": "乙", "values": [8, 11, 10, 13]}]
    kinds = ["column", "bar", "line", "area", "stacked_column", "scatter"]
    deck = {
        "title": "Charts", "palette": "slate_dark",
        "scenes": [{
            "id": "s", "title": "Charts", "layout": "canvas", "show_title": False,
            "objects": [
                {"id": f"c{i}", "kind": "chart", "step": 1,
                 "geometry": {"x": 0.04 + (i % 3) * 0.32, "y": 0.12 + (i // 3) * 0.44,
                              "width": 0.28, "height": 0.32},
                 "chart": {"chart_type": kind, "categories": ["Q1", "Q2", "Q3", "Q4"],
                           "series": series}}
                for i, kind in enumerate(kinds)
            ],
            "frames": [{"visible_objects": [f"c{i}" for i in range(len(kinds))], "notes": "图表"}],
        }],
    }
    keyx = tmp_path / "charts.keyx"
    compile_deck(deck, keyx)
    result = render_keyx_html(keyx, tmp_path / "charts.html")
    assert result.unsupported == {}
    html = (tmp_path / "charts.html").read_text(encoding="utf-8")
    assert html.count("<polyline") >= 2
    assert "not rendered" not in html


def test_pie_labels_carry_the_unit_and_pick_a_readable_colour(tmp_path: Path) -> None:
    from keyflow.compiler import compile_deck

    deck = {
        "title": "Donut",
        "palette": {"preset": "paper_light", "series_colors": ["#F3DFA2", "#5B61D6", "#1F2328"]},
        "scenes": [{
            "id": "s", "title": "s", "layout": "canvas", "show_title": False,
            "objects": [{
                "id": "d", "kind": "chart", "step": 1,
                "geometry": {"x": 0.12, "y": 0.12, "width": 0.72, "height": 0.72},
                "chart": {"chart_type": "donut", "title": "构成", "unit": "%",
                          "categories": ["浅", "中", "深"],
                          "series": [{"name": "占比", "values": [55, 30, 15]}]},
            }],
        }],
    }
    keyx = tmp_path / "donut.keyx"
    compile_deck(deck, keyx)

    with zipfile.ZipFile(keyx) as bundle:
        payload = json.loads(bundle.read("main.json"))
    units = [c["object"]["textbox"]["text"]["string"]
             for c in payload["slides"][0]["contents"] if "textbox" in c["object"]
             and str(c["object"]["textbox"].get("identifier", "")).endswith("_unit")]
    assert units == ["单位：%"], units

    html = render_keyx_html(keyx, tmp_path / "donut.html").html_path.read_text(encoding="utf-8")
    # 55 sits on a pale slice -> dark label; 30/15 sit on dark slices -> light labels.
    assert 'color:#111111' in html and ">55%<" in html
    assert ">30%<" in html and ">15%<" in html
    assert html.count("color:#FFFFFF") >= 2

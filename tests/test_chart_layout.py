"""Regression tests for native-chart geometry in the HTML preview.

These cover three defects found by putting a real 12-slide deck through
``keyflow verify --vision``:

* horizontal bars were spaced by the plot *width*, so every row after the
  first spilled out of the chart rect and over the body copy below it;
* the value axis had no ticks or gridlines, so a bar chart showed no scale;
* a declared ``chart.unit`` was only emitted for pie/donut charts, silently
  dropping the unit on every bar / column / line chart.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

from keyflow.compiler import compile_deck
from keyflow.render import render_keyx_html

_CHART_RECT = (160.0, 180.0, 900.0, 420.0)


def _deck(chart_type: str, *, unit: str | None = "百万美元") -> dict:
    chart: dict = {
        "chart_type": chart_type,
        "categories": ["猛禽发动机", "劳动力", "结构与隔热", "航电设备"],
        "series": [{"name": "成本", "values": [39.0, 35.0, 13.0, 3.0]}],
    }
    if unit is not None:
        chart["unit"] = unit
    x, y, w, h = _CHART_RECT
    return {
        "title": "chart layout",
        "style": "slate_dark",
        "scenes": [
            {
                "id": "cost",
                "title": "成本",
                "layout": "canvas",
                "objects": [
                    {
                        "id": "split",
                        "kind": "chart",
                        "chart": chart,
                        "geometry": {"x": x / 1920.0, "y": y / 1080.0, "width": w / 1920.0, "height": h / 1080.0},
                    }
                ],
            }
        ],
    }


def _preview(tmp_path: Path, deck: dict) -> str:
    keyx = compile_deck(deck, tmp_path / "deck.keyx")
    return render_keyx_html(keyx, tmp_path / "deck.html").html_path.read_text(encoding="utf-8")


def _plot_frame(html: str) -> tuple[float, float, float, float]:
    """The unfilled rect that frames the plot area."""
    match = re.search(
        r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="none"/>', html
    )
    assert match is not None, "no plot frame in the preview"
    return tuple(float(group) for group in match.groups())  # type: ignore[return-value]


def _bar_rects(html: str) -> list[tuple[float, float, float, float]]:
    """Bars are the filled rects that are not the (unfilled) plot frame."""
    out: list[tuple[float, float, float, float]] = []
    for match in re.finditer(
        r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="rgba?\(([^)]*)\)"', html
    ):
        x, y, w, h = (float(group) for group in match.groups()[:4])
        if w <= 0 or h <= 0:
            continue
        out.append((x, y, w, h))
    return out


def test_horizontal_bars_stay_inside_the_chart_rect(tmp_path: Path) -> None:
    html = _preview(tmp_path, _deck("bar"))
    bars = _bar_rects(html)
    assert len(bars) == 4, bars
    _x, top, _w, height = _plot_frame(html)
    bottom = top + height
    for _x, y, _w, h in bars:
        assert y >= top - 1.0, f"bar drawn above the plot frame: {y} < {top}"
        assert y + h <= bottom + 1.0, f"bar spills below the plot frame: {y + h} > {bottom}"


def test_horizontal_bars_are_spaced_by_plot_height(tmp_path: Path) -> None:
    html = _preview(tmp_path, _deck("bar"))
    bars = _bar_rects(html)
    gaps = [bars[index + 1][1] - bars[index][1] for index in range(len(bars) - 1)]
    plot_h = _plot_frame(html)[3]
    expected = plot_h / len(bars)
    for gap in gaps:
        assert abs(gap - expected) < 2.0, f"row spacing {gap} should be about {expected}"


def test_category_labels_sit_in_the_left_gutter(tmp_path: Path) -> None:
    html = _preview(tmp_path, _deck("bar"))
    left_edge = _CHART_RECT[0]
    labels = re.findall(r'<div class="tb" style="left:([\d.]+)px;[^"]*">(猛禽发动机|劳动力|结构与隔热|航电设备)</div>', html)
    assert len(labels) == 4, labels
    for left, name in labels:
        assert float(left) >= left_edge - 130.0, f"label {name} starts at {left}, outside the gutter"


def test_value_axis_draws_nice_ticks(tmp_path: Path) -> None:
    html = _preview(tmp_path, _deck("column"))
    # Axis ticks are the 50px-wide, right-aligned labels in the left gutter; bar
    # value labels are 80px wide and centred, so the two never mix.
    ticks = sorted(
        {
            float(text)
            for style, text in re.findall(r'<div class="tb" style="([^"]*)">([\d.]+)</div>', html)
            if "width:50px" in style
        }
    )
    assert len(ticks) >= 3, ticks
    steps = [round(ticks[index + 1] - ticks[index], 6) for index in range(len(ticks) - 1)]
    assert len(set(steps)) == 1, f"uneven tick spacing: {steps}"
    assert ticks[-1] >= 39.0, f"axis stops before the largest value: {ticks}"


def test_cartesian_chart_unit_reaches_the_value_axis(tmp_path: Path) -> None:
    """The unit belongs on the axis, where Keynote draws it — not on a second caption."""
    for chart_type in ("bar", "column", "line"):
        html = _preview(tmp_path, _deck(chart_type))
        assert "百万美元" in html, chart_type
        assert "单位：" not in html, f"{chart_type} invented a caption Keynote does not draw"


def test_compiled_chart_puts_the_unit_on_the_value_axis_only(tmp_path: Path) -> None:
    keyx = compile_deck(_deck("bar"), tmp_path / "deck.keyx")
    with zipfile.ZipFile(keyx) as archive:
        main = json.loads(archive.read("main.json"))
    contents = main["slides"][0]["contents"]
    charts = [item["object"]["chart"] for item in contents if "chart" in item["object"]]
    assert len(charts) == 1
    payload = charts[0]["bar"]
    assert payload["value_axis"]["title"] == "百万美元"
    captions = [
        item["object"]["textbox"]
        for item in contents
        if "_unit" in str((item["object"].get("textbox") or {}).get("identifier", ""))
    ]
    assert captions == [], "a unit caption would duplicate Keynote's own axis title"


def _series(payload: list[dict], kind: str) -> dict:
    return [item["object"]["chart"][kind]["series"] for item in payload if "chart" in item["object"]][0][0]


def _ink(series: dict) -> tuple[float, float, float]:
    colour = series["value_label_text_style"]["character_properties"]["character_fill"]["color"]["rgba"]
    return (colour["red"], colour["green"], colour["blue"])


def test_bar_value_labels_switch_to_dark_ink_on_a_light_bar(tmp_path: Path) -> None:
    """Keynote keeps the label inside the bar; white-on-light-blue is unreadable."""
    with zipfile.ZipFile(compile_deck(_deck("bar"), tmp_path / "bar.keyx")) as archive:
        payload = json.loads(archive.read("main.json"))["slides"][0]["contents"]
    series = _series(payload, "bar")
    assert series["value_label_position"] == "inside"
    assert sum(_ink(series)) / 3 < 0.4, f"expected dark label ink, got {_ink(series)}"


def test_pie_chart_unit_still_renders_on_the_caption(tmp_path: Path) -> None:
    html = _preview(tmp_path, _deck("donut"))
    assert "单位：百万美元" in html


def test_charts_without_a_unit_emit_no_caption(tmp_path: Path) -> None:
    for chart_type in ("bar", "donut"):
        html = _preview(tmp_path, _deck(chart_type, unit=None))
        assert "单位：" not in html, chart_type
        assert "百万美元" not in html, chart_type

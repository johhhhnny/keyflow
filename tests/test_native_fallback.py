"""Regression tests for native chart/table fallback (PR #4).

Split out of test_svg_to_keyx.py when PR #4 was synced onto main after
PR #5/#3 merged, to avoid append-at-EOF merge conflicts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from svg2keyx import ConvertContext, convert_page  # noqa: E402


def test_chart_axis_minimum_maximum_floats_become_native(tmp_path: Path):
    """ppt-master emits axes.value.minimum/maximum as plain floats; .keyx
    requires ChartDataValue objects. Regression: this used to crash with a
    pydantic ValidationError on real ppt-master output."""
    chart_json = json.dumps(
        {
            "x": 72,
            "y": 200,
            "width": 760,
            "height": 380,
            "type": "bar",
            "categories": ["Deck A", "Deck B", "Example"],
            "series": [{"name": "Objects", "values": [910, 689, 17]}],
            "axes": {
                "category": {"label_position": "low"},
                "value": {
                    "minimum": 0.0,
                    "maximum": 1000.0,
                    "major_unit": 200.0,
                    "major_gridlines": False,
                },
            },
        }
    )
    svg = tmp_path / "axis.svg"
    svg.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <g data-pptx-replace-with="chart">
    <metadata type="application/json">{chart_json}</metadata>
    <rect x="72" y="200" width="760" height="380" fill="#F8FAFC"/>
  </g>
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    _, _, objs, _ = convert_page(ctx, svg, 1)
    charts = [o.object.chart for o in objs if o.object.chart is not None]
    assert len(charts) == 1
    axis = charts[0].bar.value_axis
    assert axis.min is not None and axis.min.number == 0.0
    assert axis.max is not None and axis.max.number == 1000.0
    assert not [i for i in ctx.issues if i.kind == "native-fallback"]


def test_native_chart_failure_falls_back_to_vector_and_reports(tmp_path: Path):
    """A native chart/table failure must never sink the whole conversion:
    fall back to the SVG vector rendering and record it in the report."""
    chart_json = json.dumps(
        {
            "x": 100,
            "y": 100,
            "width": 400,
            "height": 240,
            "type": "column",
            "categories": ["A", "B"],
            # Non-numeric values make native conversion raise.
            "series": [{"name": "S", "values": ["oops", 20]}],
        }
    )
    svg = tmp_path / "bad_chart.svg"
    svg.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
  <g data-pptx-replace-with="chart">
    <metadata type="application/json">{chart_json}</metadata>
    <rect x="100" y="100" width="400" height="240" fill="#F8FAFC"/>
    <rect x="140" y="160" width="40" height="120" fill="#2563EB"/>
  </g>
</svg>""",
        encoding="utf-8",
    )
    ctx = ConvertContext()
    _, _, objs, _ = convert_page(ctx, svg, 1)  # must not raise
    assert all(o.object.chart is None for o in objs)
    assert len(objs) == 2  # both rects survive as vector shapes
    fallbacks = [i for i in ctx.issues if i.kind == "native-fallback"]
    assert len(fallbacks) == 1
    assert fallbacks[0].slide == 1

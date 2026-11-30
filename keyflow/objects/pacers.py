"""Progressive sub-stage pacers for freeform canvas object kinds."""

from __future__ import annotations

from typing import Any, Callable

from keyflow.objects.registry import register_object_pacer

_DIAGRAM_LAYOUT_MAP = {
    "horizontal": "horizontal_flow",
    "vertical": "vertical_flow",
    "dag": "flow_dag",
    "hub_spoke": "hub_spoke",
    "sequence": "sequence_timeline",
}


def step_counts(total: int, max_steps: int = 4) -> list[int]:
    """Return strictly increasing cumulative counts ending at total, capped at max_steps."""
    if total <= 1:
        return [total] if total == 1 else []
    if total <= max_steps:
        return list(range(1, total + 1))
    counts: list[int] = []
    for i in range(1, max_steps + 1):
        c = max(1, round(total * i / max_steps))
        if not counts or c > counts[-1]:
            counts.append(c)
    if counts[-1] != total:
        counts[-1] = total
    return counts


@register_object_pacer("chart")
def pace_chart(
    obj: dict[str, Any],
    base_note: str,
    *,
    expand_frames_fn: Callable[..., list[dict[str, Any]]] | None = None,
) -> tuple[list[tuple[dict[str, dict[str, Any]], str]], dict[str, Any] | None]:
    oid = str(obj["id"])
    ch = obj.get("chart") or {}
    rev = ch.get("reveal", "whole")
    stages: list[tuple[dict[str, dict[str, Any]], str]] = []
    if rev == "by_series" and len(ch.get("series", [])) > 1:
        for k in range(1, len(ch["series"]) + 1):
            sr_name = ch["series"][k - 1].get("name", f"Series {k}")
            stages.append(({oid: {"series_count": k}}, f"{base_note}（{sr_name}）"))
        return stages, {"series_count": len(ch["series"])}
    if rev == "by_category" and len(ch.get("categories", [])) > 1:
        for k in step_counts(len(ch["categories"]), max_steps=6):
            cat_name = ch["categories"][k - 1]
            stages.append(({oid: {"category_count": k}}, f"{base_note}（{cat_name}）"))
        return stages, {"category_count": len(ch["categories"])}
    return [], None


@register_object_pacer("table")
def pace_table(
    obj: dict[str, Any],
    base_note: str,
    *,
    expand_frames_fn: Callable[..., list[dict[str, Any]]] | None = None,
) -> tuple[list[tuple[dict[str, dict[str, Any]], str]], dict[str, Any] | None]:
    oid = str(obj["id"])
    tb = obj.get("table") or {}
    rev = tb.get("reveal", "whole")
    stages: list[tuple[dict[str, dict[str, Any]], str]] = []
    if rev == "by_row" and len(tb.get("rows", [])) > 1:
        for k in step_counts(len(tb["rows"]), max_steps=4):
            stages.append(({oid: {"row_count": k}}, f"{base_note}（前 {k} 行）"))
        return stages, {"row_count": len(tb["rows"])}
    if rev == "by_column" and len(tb.get("headers", [])) > 1:
        for k in step_counts(len(tb["headers"]), max_steps=4):
            hdr = tb["headers"][k - 1]
            stages.append(({oid: {"col_count": k}}, f"{base_note}（{hdr}）"))
        return stages, {"col_count": len(tb["headers"])}
    return [], None

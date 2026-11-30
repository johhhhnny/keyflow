"""Scene resolution for freeform canvas layouts.

Every scene is a canvas: objects are placed on a 12-column grid, either by
explicit normalized geometry, by grid coordinates, or by named regions. This
module computes the title/subtitle/body areas and hands the scene to the canvas
solver, which returns anchor-locked geometry for each progressive frame.
"""

from __future__ import annotations

from keyflow.layouts.canvas import (
    _compute_chart_axis_bounds,
    _partition_region_slots,
    _resolve_canvas_scene,
)
from keyflow.layouts.types import (
    BoxRect,
    PlacedBox,
    PlacedChart,
    PlacedChartSeries,
    PlacedDivider,
    PlacedEdge,
    PlacedRegionFrame,
    PlacedShape,
    PlacedTable,
    PlacedTextbox,
    ResolvedFrame,
)
from keyflow.schema import SceneSpec
from keyflow.tokens import (
    SAFE_AREA_BOTTOM_MARGIN,
    SLIDE_HEIGHT,
    SLIDE_WIDTH,
    SUBTITLE_MARGIN_X,
    TITLE_MARGIN_X,
)

__all__ = [
    "BoxRect",
    "PlacedBox",
    "PlacedChart",
    "PlacedChartSeries",
    "PlacedDivider",
    "PlacedEdge",
    "PlacedRegionFrame",
    "PlacedShape",
    "PlacedTable",
    "PlacedTextbox",
    "ResolvedFrame",
    "resolve_scene",
]


def resolve_scene(
    scene: SceneSpec,
    canvas_w: int = SLIDE_WIDTH,
    canvas_h: int = SLIDE_HEIGHT,
) -> list[ResolvedFrame]:
    """Resolve every progressive frame of a canvas scene into positioned geometry."""
    show_title = getattr(scene, "show_title", True)
    has_subtitle = show_title and bool(
        scene.subtitle or any(frame.subtitle for frame in scene.frames)
    )
    title_rect = (
        BoxRect(TITLE_MARGIN_X, 86.0, canvas_w - 2 * TITLE_MARGIN_X, 112.0)
        if show_title
        else None
    )
    subtitle_rect = (
        BoxRect(SUBTITLE_MARGIN_X, 198.0, canvas_w - 2 * SUBTITLE_MARGIN_X, 50.0)
        if has_subtitle
        else None
    )
    area_top = (262.0 if has_subtitle else 225.0) if show_title else 60.0
    area_bottom = float(canvas_h) - SAFE_AREA_BOTTOM_MARGIN
    return _resolve_canvas_scene(
        scene,
        float(canvas_w),
        area_top,
        area_bottom,
        title_rect=title_rect,
        subtitle_rect=subtitle_rect,
    )
"""Final-bounds anchor-preserving layout solver for progressive Keynote scenes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from keyflow.schema import EdgeStyle, NodeVariant, SurfaceStyle, TextAlign


@dataclass(frozen=True, slots=True)
class BoxRect:
    """Axis-aligned rectangle in slide points (origin top-left)."""

    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0


@dataclass(frozen=True, slots=True)
class PlacedBox:
    """A visual card or container placed on a slide."""

    id: str
    label: str
    rect: BoxRect
    kind: str  # "card" | "group_dashed" | "subcard" | "callout"
    variant: NodeVariant
    sublabel: str | None = None
    badge: str | None = None
    metric: str | None = None
    opacity: float = 1.0
    caption: str | None = None
    caption_rect: BoxRect | None = None
    fill_hex: str | None = None
    border_hex: str | None = None
    color_hex: str | None = None
    font_scale: float | None = None
    surface: SurfaceStyle = "filled"
    align: TextAlign = "center"
    gauge: dict[str, Any] | None = None
    z_index: int = 0
    group: str | None = None
    shadow: PlacedShadow | None = None
    reflection: PlacedReflection | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class PlacedEdge:
    """A visual directed connector between two placed objects."""

    id: str
    from_id: str
    to_id: str
    curve_control: tuple[float, float] | None = None
    label: str | None = None
    label_rect: BoxRect | None = None
    style: EdgeStyle = "solid"
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class PlacedChartSeries:
    name: str
    values: list[float | None]
    color_hex: str | None = None
    active: bool = True
    full_values: list[float] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PlacedChart:
    id: str
    chart_type: str
    title: str | None
    rect: BoxRect
    categories: list[str]
    series: list[PlacedChartSeries]
    unit: str | None = None
    show_title: bool | None = None
    show_legend: bool = True
    show_value_labels: bool = True
    value_label_size: float | None = None
    axis_label_size: float | None = None
    axis_min: float | None = None
    axis_max: float | None = None
    opacity: float = 1.0
    render_mode: str = "auto"
    use_vector: bool = False
    highlight_categories: tuple[str, ...] = ()
    estimate_from: int | None = None
    reference_lines: tuple[dict[str, Any], ...] = ()
    z_index: int = 0
    group: str | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class PlacedTable:
    id: str
    title: str | None
    rect: BoxRect
    headers: list[str]
    rows: list[list[str]]
    visible_rows: int
    visible_cols: int
    highlight_cols: tuple[int, ...] = ()
    highlight_rows: tuple[int, ...] = ()
    target_rows: tuple[int, ...] = ()
    cell_tones: tuple[tuple[str | None, ...], ...] = ()
    merges: tuple[tuple[int, int, int, int], ...] = ()
    opacity: float = 1.0
    z_index: int = 0
    group: str | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class PlacedShadow:
    """A drop shadow attached to a placed object."""

    radius: float = 16.0
    offset: float = 6.0
    opacity: float = 0.35
    angle: float = 270.0
    color_hex: str | None = None


@dataclass(frozen=True, slots=True)
class PlacedReflection:
    """A mirrored copy drawn under a placed object."""

    opacity: float = 0.45
    fade: float = 1.6


@dataclass(frozen=True, slots=True)
class PlacedRun:
    """One styled span inside a placed textbox."""

    text: str
    bold: bool | None = None
    italic: bool | None = None
    color_hex: str | None = None
    font_size: float | None = None
    tracking: float | None = None


@dataclass(frozen=True, slots=True)
class PlacedTextbox:
    id: str
    text: str
    rect: BoxRect
    font_size: float = 28.0
    bold: bool = False
    italic: bool = False
    align: str = "center"
    tracking: float | None = None
    line_spacing: float | None = None
    font_name: str | None = None
    color_hex: str | None = None
    fill_hex: str | None = None
    runs: tuple[PlacedRun, ...] = ()
    opacity: float = 1.0
    z_index: int = 0
    group: str | None = None
    shadow: PlacedShadow | None = None
    reflection: PlacedReflection | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class PlacedImage:
    """A bitmap placed on the slide."""

    id: str
    rect: BoxRect
    src: str
    fit: str = "fill"
    alt: str = ""
    border_hex: str | None = None
    opacity: float = 1.0
    z_index: int = 0
    group: str | None = None
    shadow: PlacedShadow | None = None
    reflection: PlacedReflection | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class PlacedShape:
    id: str
    shape_type: str
    rect: BoxRect
    svg_path: str | None = None
    label: str | None = None
    fill_hex: str | None = None
    border_hex: str | None = None
    color_hex: str | None = None
    font_scale: float | None = None
    surface: SurfaceStyle = "filled"
    align: TextAlign = "center"
    gauge: dict[str, Any] | None = None
    dashed: bool = False
    variant: NodeVariant = "primary"
    opacity: float = 1.0
    z_index: int = 0
    group: str | None = None
    shadow: PlacedShadow | None = None
    reflection: PlacedReflection | None = None
    rotation: float = 0.0


@dataclass(frozen=True, slots=True)
class PlacedRegionFrame:
    id: str
    title: str | None
    rect: BoxRect
    title_rect: BoxRect | None = None


@dataclass(frozen=True, slots=True)
class ResolvedFrame:
    """Fully positioned visual elements for one slide frame."""

    scene_id: str
    frame_index: int
    title: str
    subtitle: str | None
    title_rect: BoxRect | None
    subtitle_rect: BoxRect | None
    scale: float = 1.0
    boxes: list[PlacedBox] = field(default_factory=list)
    edges: list[PlacedEdge] = field(default_factory=list)
    region_frames: list[PlacedRegionFrame] = field(default_factory=list)
    charts: list[PlacedChart] = field(default_factory=list)
    tables: list[PlacedTable] = field(default_factory=list)
    shapes: list[PlacedShape] = field(default_factory=list)
    textboxes: list[PlacedTextbox] = field(default_factory=list)
    images: list[PlacedImage] = field(default_factory=list)
    palette: dict[str, object] | None = None
    notes: str = ""
    grouping: str = "auto"
    depth: int = 1




def _text_units(text: str) -> float:
    return sum(1.8 if ord(ch) > 127 else 1.0 for ch in text)



















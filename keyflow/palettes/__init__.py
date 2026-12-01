"""Palette presets: the paint layer (colors, fonts, texture) loaded from JSON.

A palette answers "which colors". A style answers "how this deck looks" -- the
type scale, density and composition it allows. Styles name a default palette;
`--palette` overrides it without changing the style.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{6})$")
_PALETTES_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True, slots=True)
class PaletteSpec:
    """Color, typography, and texture tokens for a KeyFlow presentation."""

    name: str
    description: str
    bg_rgb: tuple[int, int, int]
    title_rgb: tuple[float, float, float]
    subtitle_rgb: tuple[float, float, float]
    card_fill_rgb: tuple[float, float, float]
    card_border_rgb: tuple[float, float, float]
    subcard_fill_rgb: tuple[float, float, float]
    accent_fill_rgb: tuple[float, float, float]
    accent_border_rgb: tuple[float, float, float]
    success_fill_rgb: tuple[float, float, float]
    success_border_rgb: tuple[float, float, float]
    warn_fill_rgb: tuple[float, float, float]
    warn_border_rgb: tuple[float, float, float]
    group_fill_rgba: tuple[float, float, float, float]
    group_border_rgb: tuple[float, float, float]
    arrow_rgb: tuple[float, float, float]
    text_rgb: tuple[float, float, float]
    sublabel_rgb: tuple[float, float, float]
    badge_text_rgb: tuple[float, float, float]
    metric_text_rgb: tuple[float, float, float]
    accent_text_rgb: tuple[float, float, float]
    flow_node_fill_rgb: tuple[float, float, float]
    segment_palette: tuple[tuple[float, float, float], ...]
    font_title: str = "Helvetica Neue"
    font_body: str = "PingFang SC"
    bg_gradient_end_rgb: tuple[int, int, int] | None = None
    bg_gradient_angle: float = 135.0
    card_corner_px: float | None = None
    elevation_surface_delta: float = 0.035
    elevation_border_width: float = 1.5
    elevation_shadow: bool = False


def _rgb_int_tuple(val: Any, field_name: str) -> tuple[int, int, int]:
    if not isinstance(val, Sequence) or isinstance(val, (str, bytes)) or len(val) != 3:
        raise ValueError(f"Palette field '{field_name}' must be a 3-element integer RGB list.")
    return (int(val[0]), int(val[1]), int(val[2]))


def _rgb_float_tuple(val: Any, field_name: str) -> tuple[float, float, float]:
    if not isinstance(val, Sequence) or isinstance(val, (str, bytes)) or len(val) != 3:
        raise ValueError(f"Palette field '{field_name}' must be a 3-element float RGB list.")
    return (float(val[0]), float(val[1]), float(val[2]))


def _rgba_float_tuple(val: Any, field_name: str) -> tuple[float, float, float, float]:
    if not isinstance(val, Sequence) or isinstance(val, (str, bytes)) or len(val) != 4:
        raise ValueError(f"Palette field '{field_name}' must be a 4-element float RGBA list.")
    return (float(val[0]), float(val[1]), float(val[2]), float(val[3]))


def palette_from_dict(raw: Mapping[str, Any]) -> PaletteSpec:
    """Construct a PaletteSpec from a parsed JSON dictionary."""
    if not isinstance(raw, Mapping):
        raise ValueError("Theme JSON must be an object.")
    seg_raw = raw.get("segment_palette")
    if not isinstance(seg_raw, Sequence) or isinstance(seg_raw, (str, bytes)) or not seg_raw:
        raise ValueError("Palette field 'segment_palette' must be a non-empty list of RGB tuples.")
    segments = tuple(_rgb_float_tuple(c, "segment_palette[]") for c in seg_raw)

    end_raw = raw.get("bg_gradient_end_rgb")
    bg_end = _rgb_int_tuple(end_raw, "bg_gradient_end_rgb") if end_raw is not None else None

    return PaletteSpec(
        name=str(raw["name"]),
        description=str(raw.get("description", "")),
        bg_rgb=_rgb_int_tuple(raw["bg_rgb"], "bg_rgb"),
        title_rgb=_rgb_float_tuple(raw["title_rgb"], "title_rgb"),
        subtitle_rgb=_rgb_float_tuple(raw["subtitle_rgb"], "subtitle_rgb"),
        card_fill_rgb=_rgb_float_tuple(raw["card_fill_rgb"], "card_fill_rgb"),
        card_border_rgb=_rgb_float_tuple(raw["card_border_rgb"], "card_border_rgb"),
        subcard_fill_rgb=_rgb_float_tuple(raw["subcard_fill_rgb"], "subcard_fill_rgb"),
        accent_fill_rgb=_rgb_float_tuple(raw["accent_fill_rgb"], "accent_fill_rgb"),
        accent_border_rgb=_rgb_float_tuple(raw["accent_border_rgb"], "accent_border_rgb"),
        success_fill_rgb=_rgb_float_tuple(raw["success_fill_rgb"], "success_fill_rgb"),
        success_border_rgb=_rgb_float_tuple(raw["success_border_rgb"], "success_border_rgb"),
        warn_fill_rgb=_rgb_float_tuple(raw["warn_fill_rgb"], "warn_fill_rgb"),
        warn_border_rgb=_rgb_float_tuple(raw["warn_border_rgb"], "warn_border_rgb"),
        group_fill_rgba=_rgba_float_tuple(raw["group_fill_rgba"], "group_fill_rgba"),
        group_border_rgb=_rgb_float_tuple(raw["group_border_rgb"], "group_border_rgb"),
        arrow_rgb=_rgb_float_tuple(raw["arrow_rgb"], "arrow_rgb"),
        text_rgb=_rgb_float_tuple(raw["text_rgb"], "text_rgb"),
        sublabel_rgb=_rgb_float_tuple(raw["sublabel_rgb"], "sublabel_rgb"),
        badge_text_rgb=_rgb_float_tuple(raw["badge_text_rgb"], "badge_text_rgb"),
        metric_text_rgb=_rgb_float_tuple(raw["metric_text_rgb"], "metric_text_rgb"),
        accent_text_rgb=_rgb_float_tuple(raw["accent_text_rgb"], "accent_text_rgb"),
        flow_node_fill_rgb=_rgb_float_tuple(raw["flow_node_fill_rgb"], "flow_node_fill_rgb"),
        segment_palette=segments,
        font_title=str(raw.get("font_title", "Helvetica Neue")),
        font_body=str(raw.get("font_body", "PingFang SC")),
        bg_gradient_end_rgb=bg_end,
        bg_gradient_angle=float(raw.get("bg_gradient_angle", 135.0)),
        card_corner_px=float(raw["card_corner_px"]) if raw.get("card_corner_px") is not None else None,
        elevation_surface_delta=float(raw.get("elevation_surface_delta", 0.035)),
        elevation_border_width=float(raw.get("elevation_border_width", 1.5)),
        elevation_shadow=bool(raw.get("elevation_shadow", False)),
    )


def load_palette_file(path: str | Path) -> PaletteSpec:
    """Load and validate a PaletteSpec from an external JSON file."""
    p = Path(path)
    if not p.exists():
        raise ValueError(f"Theme file not found: '{p}'.")
    raw = json.loads(p.read_text(encoding="utf-8"))
    return palette_from_dict(raw)


def _load_builtin_palettes() -> dict[str, PaletteSpec]:
    themes: dict[str, PaletteSpec] = {}
    for p in sorted(_PALETTES_DIR.glob("*.json")):
        preset = load_palette_file(p)
        themes[preset.name] = preset
    return themes


PALETTES: dict[str, PaletteSpec] = _load_builtin_palettes()


def get_palette(name_or_path: str) -> PaletteSpec:
    """Resolve a built-in theme preset by name or load an external theme JSON file."""
    if name_or_path in PALETTES:
        return PALETTES[name_or_path]
    p = Path(name_or_path)
    if p.suffix.lower() == ".json" or p.exists():
        return load_palette_file(p)
    available = ", ".join(sorted(PALETTES))
    raise ValueError(f"Unknown theme '{name_or_path}'. Available themes: {available} (or path to a .json file)")


def is_valid_hex_color(value: str) -> bool:
    """Return True when value is a #RRGGBB hex color string."""
    return isinstance(value, str) and bool(_HEX_COLOR_RE.match(value.strip()))


def hex_to_rgb_float(value: str) -> tuple[float, float, float]:
    """Convert a #RRGGBB hex string into normalized (r, g, b) floats in [0.0, 1.0]."""
    cleaned = value.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color '{value}'; expected #RRGGBB.")
    r = int(cleaned[0:2], 16) / 255.0
    g = int(cleaned[2:4], 16) / 255.0
    b = int(cleaned[4:6], 16) / 255.0
    return (round(r, 4), round(g, 4), round(b, 4))


def hex_to_rgb_int(value: str) -> tuple[int, int, int]:
    """Convert a #RRGGBB hex string into integer (r, g, b) channels in [0, 255]."""
    cleaned = value.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color '{value}'; expected #RRGGBB.")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def relative_luminance(rgb: Sequence[float]) -> float:
    """Compute WCAG 2.x relative luminance for an sRGB (0..1) tuple."""
    def _lin(ch: float) -> float:
        return ch / 12.92 if ch <= 0.03928 else ((ch + 0.055) / 1.055) ** 2.4

    r, g, b = (_lin(max(0.0, min(1.0, c))) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: Sequence[float], bg: Sequence[float]) -> float:
    """Compute WCAG contrast ratio (>= 1.0) between foreground and background sRGB colors."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def apply_palette_overrides(
    base: PaletteSpec,
    palette: Mapping[str, object] | None,
) -> PaletteSpec:
    """Return a PaletteSpec with optional freeform hex token overrides applied."""
    if not palette:
        return base

    updates: dict[str, object] = {}
    bg_hex = palette.get("bg_hex")
    gradient_end_hex = palette.get("bg_gradient_end_hex")
    if isinstance(bg_hex, str):
        updates["bg_rgb"] = hex_to_rgb_int(bg_hex)
        if not isinstance(gradient_end_hex, str):
            updates["bg_gradient_end_rgb"] = None
    if isinstance(gradient_end_hex, str):
        updates["bg_gradient_end_rgb"] = hex_to_rgb_int(gradient_end_hex)

    float_map = {
        "title_hex": "title_rgb",
        "subtitle_hex": "subtitle_rgb",
        "text_hex": "text_rgb",
        "card_fill_hex": "card_fill_rgb",
        "card_border_hex": "card_border_rgb",
        "accent_fill_hex": "accent_fill_rgb",
        "accent_border_hex": "accent_border_rgb",
        "success_fill_hex": "success_fill_rgb",
        "warn_fill_hex": "warn_fill_rgb",
        "arrow_hex": "arrow_rgb",
    }
    for src_key, dst_field in float_map.items():
        val = palette.get(src_key)
        if isinstance(val, str):
            updates[dst_field] = hex_to_rgb_float(val)

    # ``hex_to_rgb_float`` yields 0..1 but ``base.bg_rgb`` is 0..255; comparing the
    # wrong one made every bg_hex override read as dark and flipped the accent delta.
    bg_value = updates.get("bg_rgb")
    if isinstance(bg_value, tuple) and len(bg_value) == 3:
        is_dark_bg = float(bg_value[0]) < 0.5
    else:
        is_dark_bg = base.bg_rgb[0] < 128

    if "accent_fill_rgb" in updates and "accent_border_rgb" not in updates:
        af = updates["accent_fill_rgb"]
        if isinstance(af, tuple) and len(af) == 3:
            delta = 0.12 if is_dark_bg else -0.12
            updates["accent_border_rgb"] = tuple(max(0.0, min(1.0, c + delta)) for c in af)

    if "card_fill_rgb" in updates and isinstance(updates["card_fill_rgb"], tuple):
        cf = updates["card_fill_rgb"]
        s_delta = base.elevation_surface_delta if is_dark_bg else -base.elevation_surface_delta
        updates["subcard_fill_rgb"] = tuple(max(0.0, min(1.0, c + s_delta)) for c in cf)

    if "accent_border_rgb" in updates and isinstance(updates["accent_border_rgb"], tuple):
        ab = updates["accent_border_rgb"]
        updates["accent_text_rgb"] = ab
        updates["metric_text_rgb"] = ab
    elif "accent_fill_rgb" in updates and isinstance(updates["accent_fill_rgb"], tuple):
        af = updates["accent_fill_rgb"]
        t_delta = 0.25 if is_dark_bg else -0.25
        derived = tuple(max(0.0, min(1.0, c + t_delta)) for c in af)
        updates["accent_text_rgb"] = derived
        updates["metric_text_rgb"] = derived

    series = palette.get("series_colors")
    if isinstance(series, Sequence) and not isinstance(series, (str, bytes)):
        parsed_series = tuple(hex_to_rgb_float(c) for c in series if isinstance(c, str) and is_valid_hex_color(c))
        if parsed_series:
            updates["segment_palette"] = parsed_series

    return replace(base, **updates) if updates else base


# ---- back-compat: the module used to be called "themes" -------------------
ThemePreset = PaletteSpec
THEMES = PALETTES
get_theme = get_palette
theme_from_dict = palette_from_dict
load_theme_file = load_palette_file

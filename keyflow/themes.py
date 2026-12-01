"""Deprecated shim: this package is ``keyflow.palettes`` now.

A theme was always the paint layer -- colors, fonts, texture -- while ``style``
carried the type scale, density and composition. Keeping both names invited the
reading that they were two competing choices, so the paint layer is a *palette*
now. Everything here re-exports the real module.
"""

from __future__ import annotations

from keyflow.palettes import (  # noqa: F401
    PALETTES,
    THEMES,
    PaletteSpec,
    ThemePreset,
    apply_palette_overrides,
    contrast_ratio,
    get_palette,
    get_theme,
    hex_to_rgb_float,
    hex_to_rgb_int,
    is_valid_hex_color,
    load_palette_file,
    load_theme_file,
    palette_from_dict,
    relative_luminance,
    theme_from_dict,
)

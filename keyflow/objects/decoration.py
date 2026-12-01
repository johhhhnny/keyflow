"""Shared shadow / reflection helpers.

Both decorations exist per object in the .keyx format, so the compiler funnels
every primitive through these two builders to keep the numbers in one place.
"""

from __future__ import annotations

from creator_studio_doc_format.core import RGBA, Color, DropShadow, Reflection, Shadow

from keyflow.layouts.types import PlacedReflection, PlacedShadow
from keyflow.palettes import hex_to_rgb_float

# Elevation a theme asks for when a card opts into shadows by leaving `shadow` unset.
THEME_SHADOW = PlacedShadow(radius=18.0, offset=8.0, opacity=0.30, angle=270.0)


def shadow_model(spec: PlacedShadow | None, *, theme_default: bool = False) -> Shadow | None:
    """Build a .keyx drop shadow, optionally falling back to the theme's elevation."""
    placed = spec
    if placed is None and theme_default:
        placed = THEME_SHADOW
    if placed is None:
        return None
    return Shadow(
        dropShadow=DropShadow(
            radius=max(0.0, min(100.0, float(placed.radius))),
            offset=max(0.0, min(50.0, float(placed.offset))),
            opacity=max(0.0, min(1.0, float(placed.opacity))),
            angle=max(0.0, min(360.0, float(placed.angle))),
            color=(
                Color(
                    rgba=RGBA(
                        red=hex_to_rgb_float(placed.color_hex)[0],
                        green=hex_to_rgb_float(placed.color_hex)[1],
                        blue=hex_to_rgb_float(placed.color_hex)[2],
                        alpha=1.0,
                    )
                )
                if placed.color_hex
                else None
            ),
        )
    )


def reflection_model(spec: PlacedReflection | None) -> Reflection | None:
    """Build a .keyx reflection (fades downward from 40% of the object's height)."""
    if spec is None:
        return None
    return Reflection(
        opacity=max(0.0, min(1.0, float(spec.opacity))),
        fade_acceleration=max(1.0, float(spec.fade)),
    )

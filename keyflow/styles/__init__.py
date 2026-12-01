"""Reusable design systems: palette + type scale + density + allowed primitives.

A theme answers "which colors". A style answers "how this deck looks", which is
the part that used to live only in prose: the sizes that are allowed, how many
objects a slide may hold, which primitives the visual direction can carry, and a
few named compositions worth starting from.

Styles are data (``keyflow/styles/*.json``) so an author can read them, diff them
and add one without touching code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_STYLES_DIR = Path(__file__).resolve().parent
_STYLE_KEYS = {
    "id",
    "name",
    "palette",
    "theme",
    "best_for",
    "visual_direction",
    "type_scale",
    "grid",
    "density",
    "allowed_kinds",
    "blueprints",
    "provenance",
    "typography",
}
_DENSITY_KEYS = {"max_objects", "max_cards", "hero_max_objects", "hero_font_size"}
_BLUEPRINT_KEYS = {"id", "description", "objects"}
# Blueprint objects are ordinary DSL objects; only the essentials are required
# here, and `test_every_blueprint_stamps_a_valid_scene` proves the rest.


@dataclass(frozen=True, slots=True)
class DensityRule:
    """How much a single slide may hold before it stops being readable."""

    max_objects: int = 9
    max_cards: int = 5
    hero_max_objects: int = 5
    hero_font_size: float = 60.0


@dataclass(frozen=True, slots=True)
class TypeStyle:
    """Typographic defaults a style applies to text that does not set its own."""

    line_spacing: float | None = None
    title_tracking: float | None = None
    body_tracking: float | None = None
    title_font: str | None = None


@dataclass(frozen=True, slots=True)
class Blueprint:
    """A named starting composition, stamped into a scene by the CLI."""

    id: str
    description: str
    objects: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class StyleSpec:
    """One reusable visual system."""

    id: str
    name: str
    palette: str
    best_for: str = ""
    visual_direction: str = ""
    type_scale: tuple[float, ...] = (58.0, 40.0, 28.0, 22.0, 18.0)
    grid: dict[str, Any] = field(default_factory=dict)
    density: DensityRule = field(default_factory=DensityRule)
    allowed_kinds: frozenset[str] = frozenset()
    blueprints: tuple[Blueprint, ...] = ()
    provenance: str = ""
    typography: TypeStyle = field(default_factory=TypeStyle)

    def blueprint(self, blueprint_id: str) -> Blueprint:
        for bp in self.blueprints:
            if bp.id == blueprint_id:
                return bp
        available = ", ".join(bp.id for bp in self.blueprints) or "<none>"
        raise ValueError(
            f"Style '{self.id}' has no blueprint '{blueprint_id}'. Available: {available}."
        )

    def on_scale(self, font_size: float, tolerance: float = 0.51) -> bool:
        """True when a font size sits on the style's type scale."""
        return any(abs(font_size - size) <= tolerance for size in self.type_scale)


def _as_float(value: Any, where: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{where}: expected a number, got {value!r}.") from exc


def _check_keys(raw: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(raw) - allowed
    if unknown:
        raise ValueError(f"{where}: unknown field(s) {sorted(unknown)}.")


def style_from_dict(raw: dict[str, Any], *, source: str = "<memory>") -> StyleSpec:
    """Parse and validate one style document."""
    if not isinstance(raw, dict):
        raise ValueError(f"{source}: style must be a JSON object.")
    _check_keys(raw, _STYLE_KEYS, source)

    if not raw.get("palette") and raw.get("theme"):
        raw = {**raw, "palette": raw["theme"]}  # legacy style files named it "theme"
    for required in ("id", "name", "palette", "type_scale"):
        if not raw.get(required):
            raise ValueError(f"{source}: missing required field '{required}'.")

    type_scale = tuple(sorted((_as_float(v, f"{source}.type_scale") for v in raw["type_scale"]), reverse=True))
    if any(size <= 8.0 or size > 200.0 for size in type_scale):
        raise ValueError(f"{source}.type_scale: sizes must be within (8, 200].")

    density_raw = raw.get("density") or {}
    _check_keys(density_raw, _DENSITY_KEYS, f"{source}.density")
    density = DensityRule(
        max_objects=int(density_raw.get("max_objects", 9)),
        max_cards=int(density_raw.get("max_cards", 5)),
        hero_max_objects=int(density_raw.get("hero_max_objects", 5)),
        hero_font_size=_as_float(density_raw.get("hero_font_size", 60.0), f"{source}.density"),
    )

    blueprints: list[Blueprint] = []
    for idx, bp_raw in enumerate(raw.get("blueprints") or []):
        where = f"{source}.blueprints[{idx}]"
        _check_keys(bp_raw, _BLUEPRINT_KEYS, where)
        if not bp_raw.get("id"):
            raise ValueError(f"{where}: missing 'id'.")
        objects: list[dict[str, Any]] = []
        for o_idx, obj in enumerate(bp_raw.get("objects") or []):
            if not isinstance(obj, dict) or "id" not in obj or "kind" not in obj or "geometry" not in obj:
                raise ValueError(f"{where}.objects[{o_idx}]: 'id', 'kind' and 'geometry' are required.")
            objects.append(dict(obj))
        blueprints.append(
            Blueprint(
                id=str(bp_raw["id"]),
                description=str(bp_raw.get("description", "")),
                objects=tuple(objects),
            )
        )
    if len({bp.id for bp in blueprints}) != len(blueprints):
        raise ValueError(f"{source}.blueprints: duplicate blueprint ids.")

    typo_raw = raw.get("typography") or {}
    typography = TypeStyle(
        line_spacing=float(typo_raw["line_spacing"]) if typo_raw.get("line_spacing") is not None else None,
        title_tracking=float(typo_raw["title_tracking"]) if typo_raw.get("title_tracking") is not None else None,
        body_tracking=float(typo_raw["body_tracking"]) if typo_raw.get("body_tracking") is not None else None,
        title_font=str(typo_raw["title_font"]) if typo_raw.get("title_font") else None,
    )

    grid_raw = raw.get("grid") or {}
    return StyleSpec(
        id=str(raw["id"]),
        name=str(raw["name"]),
        palette=str(raw["palette"]),
        best_for=str(raw.get("best_for", "")),
        visual_direction=str(raw.get("visual_direction", "")),
        type_scale=type_scale,
        grid=dict(grid_raw),
        density=density,
        allowed_kinds=frozenset(str(k) for k in (raw.get("allowed_kinds") or [])),
        blueprints=tuple(blueprints),
        provenance=str(raw.get("provenance", "")),
        typography=typography,
    )


def load_style_file(path: str | Path) -> StyleSpec:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"Style file not found: '{p}'.")
    return style_from_dict(json.loads(p.read_text(encoding="utf-8")), source=p.name)


def _load_builtin_styles() -> dict[str, StyleSpec]:
    styles: dict[str, StyleSpec] = {}
    for p in sorted(_STYLES_DIR.glob("*.json")):
        spec = load_style_file(p)
        styles[spec.id] = spec
    return styles


STYLES: dict[str, StyleSpec] = _load_builtin_styles()


def get_style(name_or_path: str) -> StyleSpec:
    """Resolve a built-in style by id, or load an external style JSON file."""
    if name_or_path in STYLES:
        return STYLES[name_or_path]
    p = Path(name_or_path)
    if p.suffix.lower() == ".json" or p.exists():
        return load_style_file(p)
    available = ", ".join(sorted(STYLES))
    raise ValueError(f"Unknown style '{name_or_path}'. Available styles: {available} (or a .json path).")

"""Guard against fields that are declared, accepted and then quietly ignored.

A field nobody reads is worse than a missing feature: the schema accepts it, the
docs describe it, and the deck silently loses it. ``elevation_shadow`` lived in
that state -- parsed into the theme, never handed to the compiler -- so the same
class of bug is fenced off here.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import keyflow.schema.models as models
from keyflow.themes import ThemePreset

KEYFLOW_ROOT = Path(models.__file__).resolve().parent.parent
THEMES_ROOT = KEYFLOW_ROOT / "themes"

# Definition sites: they may mention a field without consuming it.
DEFINITION_FILES = {
    "schema/models.py",
    "schema/parsers.py",
    "themes/__init__.py",
}

# Fields the parser owns end-to-end (identity, echo) or that exist purely to make
# the .keyx payload round-trip. Each needs a reason here.
ALLOWED_UNUSED = frozenset(
    {
        "identifier",
        "type_identifier",
        "preset_identifier",
    }
)


def _consumer_sources() -> list[str]:
    out: list[str] = []
    for path in KEYFLOW_ROOT.rglob("*.py"):
        if path.relative_to(KEYFLOW_ROOT).as_posix() in DEFINITION_FILES:
            continue
        out.append(path.read_text(encoding="utf-8"))
    return out


def _spec_classes() -> list[type]:
    classes: list[type] = [
        obj
        for obj in vars(models).values()
        if isinstance(obj, type)
        and dataclasses.is_dataclass(obj)
        and getattr(obj, "__module__", "") == models.__name__
    ]
    classes.append(ThemePreset)
    return classes


def test_every_declared_field_has_a_consumer() -> None:
    sources = _consumer_sources()
    dead: list[str] = []
    for cls in _spec_classes():
        for field in dataclasses.fields(cls):
            name = field.name
            if len(name) < 4 or name in ALLOWED_UNUSED:
                continue
            pattern = re.compile(rf"\b{re.escape(name)}\b")
            if not any(pattern.search(src) for src in sources):
                dead.append(f"{cls.__name__}.{name}")
    assert not dead, "declared but never read anywhere: " + ", ".join(sorted(dead))


def test_theme_files_only_set_known_fields() -> None:
    known = {field.name for field in dataclasses.fields(ThemePreset)}
    for path in sorted(THEMES_ROOT.glob("*.json")):
        keys = set(json.loads(path.read_text(encoding="utf-8")))
        unknown = keys - known
        assert not unknown, f"{path.name} sets unknown theme keys: {sorted(unknown)}"

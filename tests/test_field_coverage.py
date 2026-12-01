"""Guard against fields that are declared, accepted and then quietly ignored.

A field nobody reads is worse than a missing feature: the schema accepts it, the
docs describe it, and the deck silently loses it. ``elevation_shadow`` lived in
that state -- parsed into the theme, never handed to the compiler -- and so did
``story_model.claims[].confidence``, which authors were told to fill in.

Occurrence is not enough: a field that is assigned in the parser and compared in
the validator has still produced nothing. These tests demand a *read* -- an
attribute access or a quoted-key lookup in a module outside the schema package.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import keyflow.schema.models as models
from keyflow.palettes import ThemePreset

KEYFLOW_ROOT = Path(models.__file__).resolve().parent.parent
PALETTES_ROOT = KEYFLOW_ROOT / "themes"

# Definition, parse and validation sites: they mention a field without producing
# anything from it.
SCHEMA_FILES = {
    "schema/models.py",
    "schema/parsers.py",
    "schema/validation.py",
    "schema/canvas.py",
    "schema/references.py",
}

# Fields the parser owns end-to-end (identity, echo) or that only exist to make
# the .keyx payload round-trip. Each needs a reason here.
ALLOWED_UNREAD = frozenset(
    {
        "identifier",
        "type_identifier",
        "preset_identifier",
    }
)


def _consumer_sources() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for path in KEYFLOW_ROOT.rglob("*.py"):
        rel = path.relative_to(KEYFLOW_ROOT).as_posix()
        if rel in SCHEMA_FILES:
            continue
        out.append((rel, path.read_text(encoding="utf-8")))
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


def _is_read(name: str, sources: list[tuple[str, str]]) -> bool:
    """True when some module reads the field, not merely mentions it.

    ``obj.field = x`` is a write and does not count; ``obj.field``, ``obj.field()``
    and ``d["field"]`` do.
    """
    attr_read = re.compile(rf"\.{re.escape(name)}\b(?!\s*=(?!=))")
    quoted = re.compile(rf"""["']{re.escape(name)}["']""")
    return any(attr_read.search(src) or quoted.search(src) for _, src in sources)


def test_is_read_ignores_plain_writes() -> None:
    corpus = [("x.py", "obj.claim = 'text'\n")]
    assert _is_read("claim", corpus) is False
    assert _is_read("claim", [("x.py", "print(obj.claim)\n")]) is True
    assert _is_read("step", [("x.py", 'int(o.get("step", 1))\n')]) is True


def test_every_declared_field_is_read_somewhere() -> None:
    sources = _consumer_sources()
    unread: list[str] = []
    for cls in _spec_classes():
        for field in dataclasses.fields(cls):
            name = field.name
            if len(name) < 3 or name in ALLOWED_UNREAD:
                continue
            if not _is_read(name, sources):
                unread.append(f"{cls.__name__}.{name}")
    assert not unread, "accepted by the schema but never read anywhere: " + ", ".join(sorted(unread))


def test_theme_files_only_set_known_fields() -> None:
    known = {field.name for field in dataclasses.fields(ThemePreset)}
    for path in sorted(PALETTES_ROOT.glob("*.json")):
        keys = set(json.loads(path.read_text(encoding="utf-8")))
        unknown = keys - known
        assert not unknown, f"{path.name} sets unknown theme keys: {sorted(unknown)}"

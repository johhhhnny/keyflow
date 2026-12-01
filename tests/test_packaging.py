"""Packaging: what a `pip install` actually gets, not just what the checkout has."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "keyflow"


def _package_data() -> list[str]:
    with open(ROOT / "pyproject.toml", "rb") as handle:
        config = tomllib.load(handle)
    return list(config["tool"]["setuptools"]["package-data"]["keyflow"])


def _covered(relative: str, patterns: list[str]) -> bool:
    """True when a package-relative path matches one of the declared globs."""
    return any(Path(relative).match(pattern) for pattern in patterns)


def test_every_data_file_ships_in_the_wheel() -> None:
    patterns = _package_data()
    missing = []
    for folder, suffix in (("styles", "*.json"), ("palettes", "*.json"), ("snippets", "*.json")):
        for path in sorted((PACKAGE / folder).glob(suffix)):
            relative = f"{folder}/{path.name}"
            if not _covered(relative, patterns):
                missing.append(relative)
    for path in sorted(PACKAGE.glob("*.schema.json")):
        if not _covered(path.name, patterns):
            missing.append(path.name)

    assert not missing, f"not listed in [tool.setuptools.package-data]: {missing}"


def test_builtin_styles_load_from_the_package_directory() -> None:
    from keyflow.styles import STYLES

    on_disk = {path.stem for path in (PACKAGE / "styles").glob("*.json")}
    assert set(STYLES) == on_disk, "a style JSON that the package data misses would vanish on install"


def test_shipped_schema_matches_the_root_copy() -> None:
    shipped = (PACKAGE / "deck.schema.json").read_bytes()
    root = (ROOT / "schemas" / "deck.schema.json").read_bytes()
    assert shipped == root, "the two schema copies drifted; regenerate one from the other"

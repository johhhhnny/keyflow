"""Backward-compatible facade re-exporting :mod:`keyflow.layouts`."""

from __future__ import annotations

from keyflow.layouts import *  # noqa: F401, F403
from keyflow.layouts import __all__ as _layout_exports
from keyflow.layouts.types import _text_units  # noqa: F401

# The facade intentionally mirrors the layouts package, plus the one helper that
# older call sites imported from here.
__all__ = [*_layout_exports, "_text_units"]  # pyright: ignore[reportUnsupportedDunderAll]

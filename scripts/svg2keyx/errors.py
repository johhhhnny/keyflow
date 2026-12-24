"""User-facing conversion errors.

``KeyflowError`` is for problems the user (or their agent) can fix:
a wrong input path, a malformed SVG, an unwritable output, and so on.
The message says what happened in one plain sentence; ``hint`` says how
to fix it. The CLI prints them as ``error:`` / ``hint:`` lines and exits
with code 2, instead of dumping a traceback.
"""

from __future__ import annotations


class KeyflowError(ValueError):
    """A fixable, user-facing error with an optional repair hint."""

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint

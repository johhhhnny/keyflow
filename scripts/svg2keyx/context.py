"""Conversion context isolating per-document resources and warnings."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field


@dataclass
class ConvertContext:
    """Holds mutable state scoped to a single .keyx export."""

    resources: dict[str, bytes] = field(default_factory=dict)
    warned_fonts: set[str] = field(default_factory=set)

    def warn_font_once(self, font: str, default_k: float) -> None:
        if font not in self.warned_fonts:
            self.warned_fonts.add(font)
            warnings.warn(
                f"字体 {font!r} 没有基线标定，按 {default_k} 处理，垂直位置可能偏移；"
                f"建议先把它加进 BASELINE_K / FONT_MAP",
                stacklevel=3,
            )

"""Conversion context isolating per-document resources, warnings and the conversion report."""

from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass, field


@dataclass
class Issue:
    """One dropped or degraded element, recorded for the conversion report."""

    slide: int
    kind: str
    detail: str


@dataclass
class ConvertContext:
    """Holds mutable state scoped to a single .keyx export."""

    resources: dict[str, bytes] = field(default_factory=dict)
    warned_fonts: set[str] = field(default_factory=set)
    issues: list[Issue] = field(default_factory=list)
    slide_index: int = 0
    # 图片路径安全边界：默认只允许嵌入 project_root 之内的本地图片。
    # project_root 为 None 时由 convert_deck / convert_page 按输入路径填充。
    project_root: str | None = None
    allow_external_images: bool = False
    # Magic Move 展开信息（模式/帧数/截断），进转换报告；未启用为 None。
    magic_move: dict | None = None
    _seen_issues: set[tuple[int, str, str]] = field(default_factory=set, repr=False)

    def report(self, kind: str, detail: str, slide: int | None = None) -> None:
        """Record a dropped/degraded element. Duplicates per slide are collapsed."""
        entry = Issue(slide=self.slide_index if slide is None else slide, kind=kind, detail=detail)
        key = (entry.slide, entry.kind, entry.detail)
        if key in self._seen_issues:
            return
        self._seen_issues.add(key)
        self.issues.append(entry)

    def report_dicts(self) -> list[dict]:
        return [asdict(i) for i in self.issues]

    def warn_font_once(self, font: str, default_k: float) -> None:
        if font not in self.warned_fonts:
            self.warned_fonts.add(font)
            warnings.warn(
                f"字体 {font!r} 没有基线标定，按 {default_k} 处理，垂直位置可能偏移；"
                f"建议先把它加进 BASELINE_K / FONT_MAP",
                stacklevel=3,
            )

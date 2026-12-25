"""Dynamic font discovery, semantic fallback, OpenType baseline & HarfBuzz width measurement."""

from __future__ import annotations

import glob
import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

logging.getLogger("fontTools").setLevel(logging.ERROR)

try:
    from fontTools.ttLib import TTCollection, TTFont
    _HAS_FONTTOOLS = True
except ImportError:  # pragma: no cover
    _HAS_FONTTOOLS = False

try:
    import uharfbuzz as hb
    _HAS_HARFBUZZ = True
except ImportError:  # pragma: no cover
    _HAS_HARFBUZZ = False


def has_metrics_libraries() -> bool:
    """第一层：fontTools / uharfbuzz 是否可导入。"""
    return _HAS_FONTTOOLS and _HAS_HARFBUZZ


def has_measurable_font(family: str | None = None) -> bool:
    """第二层：本机是否真有可测量的字体文件。

    库装了但字体目录里没有字体文件（典型：Linux 容器）时，
    measure_run_width 仍会静默退回启发式估宽——这层就是查这个。
    给了 family 时查该字体，否查任意字体文件是否存在。
    """
    if not has_metrics_libraries():
        return False
    if family:
        return find_font_face(family) is not None
    return bool(_list_font_files())


def has_real_metrics(family: str | None = None) -> bool:
    """是否能量到真实字宽（库可用 + 字体文件可找到，两层都过）。

    任一层不过都会退回按字符类别估宽的启发式，这不是「慢一点」
    而是「量不准」——CLI 会显式告警。
    """
    return has_measurable_font(family)

# Empirically calibrated Keynote 16.0 baseline ratios (box_top = svg_y - k * fs)
CALIBRATED_K: dict[str, float] = {
    "PingFang SC": 1.0561,
    "PingFang SC|bold": 1.0576,
    "Arial": 0.9147,
    "Arial|bold": 0.9162,
}
DEFAULT_K = 1.0561
CJK_K = 1.0561

# Cross-platform aliases -> macOS-available equivalents
FONT_ALIASES: dict[str, str] = {
    "simhei": "PingFang SC",
    "microsoft yahei": "PingFang SC",
    "微软雅黑": "PingFang SC",
    "黑体": "PingFang SC",
    "noto sans sc": "PingFang SC",
    "noto sans cjk sc": "PingFang SC",
    "source han sans cn": "PingFang SC",
    "pingfang sc": "PingFang SC",
    "simsun": "Songti SC",
    "宋体": "Songti SC",
    "stsong": "Songti SC",
    "noto serif sc": "Songti SC",
    "kaiti": "Kaiti SC",
    "楷体": "Kaiti SC",
    "helvetica": "Arial",
    "helvetica neue": "Arial",
    "segoe ui": "Arial",
    "inter": "Arial",
    "roboto": "Arial",
    "consolas": "Menlo",
    "monaco": "Menlo",
    "jetbrains mono": "Menlo",
    "fira code": "Menlo",
    "sf mono": "Menlo",
    "courier": "Courier New",
}

_GENERIC_FAMILIES = {"sans-serif", "serif", "monospace", "system-ui", "cursive", "fantasy"}

_FONT_DIRS = (
    # macOS
    "/System/Library/Fonts",
    "/Library/Fonts",
    os.path.expanduser("~/Library/Fonts"),
    # Linux
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.fonts"),
    os.path.expanduser("~/.local/share/fonts"),
    # Windows
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
    os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts"),
) + tuple(sorted(glob.glob("/System/Library/AssetsV2/com_apple_MobileAsset_Font*")))


@dataclass(frozen=True)
class FontFaceInfo:
    family: str
    path: str
    face_index: int
    is_bold: bool
    ascender_ratio: float


def _norm(name: str) -> str:
    return "".join(ch.lower() for ch in name if ch.isalnum())


def _read_face_metrics(tt: Any) -> float:
    upem = float(tt["head"].unitsPerEm or 1000)
    asc = 0.0
    if "hhea" in tt and getattr(tt["hhea"], "ascender", 0) > 0:
        asc = float(tt["hhea"].ascender)
    elif "OS/2" in tt:
        os2 = tt["OS/2"]
        asc = float(getattr(os2, "sTypoAscender", 0) or getattr(os2, "usWinAscent", 0) or 0)
    if asc <= 0:
        return DEFAULT_K
    return round(asc / upem, 4)


def _extract_names_and_bold(tt: Any) -> tuple[list[str], bool]:
    names: list[str] = []
    sub = ""
    if "name" in tt:
        for rec in tt["name"].names:
            if rec.nameID in (1, 4, 16):
                try:
                    val = rec.toUnicode().strip()
                    if val:
                        names.append(val)
                except Exception:
                    pass
            elif rec.nameID in (2, 17):
                try:
                    sub = rec.toUnicode().strip().lower()
                except Exception:
                    pass
    is_bold = "bold" in sub or "semibold" in sub or "heavy" in sub
    return names, is_bold


@lru_cache(maxsize=1)
def _list_font_files() -> list[str]:
    files: list[str] = []
    for d in _FONT_DIRS:
        if not os.path.isdir(d):
            continue
        for root, _, fns in os.walk(d):
            for fn in fns:
                if fn.lower().endswith((".ttf", ".otf", ".ttc")):
                    files.append(os.path.join(root, fn))
    return files


@lru_cache(maxsize=1)
def _build_full_index() -> dict[str, list[FontFaceInfo]]:
    """Scan local font files lazily when needed."""
    index: dict[str, list[FontFaceInfo]] = {}
    if not _HAS_FONTTOOLS:
        return index
    for path in _list_font_files():
        try:
            if path.lower().endswith(".ttc"):
                ttc = TTCollection(path, lazy=True)
                for idx, tt in enumerate(ttc.fonts):
                    names, is_bold = _extract_names_and_bold(tt)
                    ratio = _read_face_metrics(tt)
                    for nm in names:
                        info = FontFaceInfo(nm, path, idx, is_bold, ratio)
                        index.setdefault(_norm(nm), []).append(info)
                ttc.close()
            else:
                with TTFont(path, lazy=True) as tt:
                    names, is_bold = _extract_names_and_bold(tt)
                    ratio = _read_face_metrics(tt)
                    for nm in names:
                        info = FontFaceInfo(nm, path, 0, is_bold, ratio)
                        index.setdefault(_norm(nm), []).append(info)
        except Exception:
            continue
    return index


@lru_cache(maxsize=64)
def find_font_face(family: str, bold: bool = False) -> FontFaceInfo | None:
    """Find the best matching local FontFaceInfo for ``family`` and ``bold``."""
    if not _HAS_FONTTOOLS or not family:
        return None
    key = _norm(family)
    if not key:
        return None

    # Fast path: check files whose filename stem matches key before full scan
    candidates: list[FontFaceInfo] = []
    for path in _list_font_files():
        stem = _norm(os.path.splitext(os.path.basename(path))[0])
        if key in stem or stem in key:
            try:
                if path.lower().endswith(".ttc"):
                    ttc = TTCollection(path, lazy=True)
                    for idx, tt in enumerate(ttc.fonts):
                        names, is_b = _extract_names_and_bold(tt)
                        if any(_norm(n) == key for n in names):
                            candidates.append(FontFaceInfo(family, path, idx, is_b, _read_face_metrics(tt)))
                    ttc.close()
                else:
                    with TTFont(path, lazy=True) as tt:
                        names, is_b = _extract_names_and_bold(tt)
                        if any(_norm(n) == key for n in names):
                            candidates.append(FontFaceInfo(family, path, 0, is_b, _read_face_metrics(tt)))
            except Exception:
                continue

    if not candidates:
        candidates = _build_full_index().get(key, [])
    if not candidates:
        return None

    for c in candidates:
        if c.is_bold == bold:
            return c
    return candidates[0]


def has_cjk(s: str) -> bool:
    return any(ord(c) > 0x2E7F or 0x3000 <= ord(c) <= 0x303F or 0xFF00 <= ord(c) <= 0xFFEF for c in s)


def resolve_font(css_family: str | None, *, default: str = "PingFang SC", text: str = "") -> str:
    """Resolve a CSS font-family stack to an installed/calibrated font name."""
    if not css_family or not css_family.strip():
        return default
    parts = [p.strip().strip("'\"") for p in css_family.split(",") if p.strip()]
    is_cjk = has_cjk(text)

    for cand in parts:
        low = cand.lower()
        if low in _GENERIC_FAMILIES:
            if low == "monospace":
                return "Menlo" if find_font_face("Menlo") else "Courier New"
            if low == "serif":
                if is_cjk and find_font_face("Songti SC"):
                    return "Songti SC"
                return "Times New Roman" if find_font_face("Times New Roman") else default
            return "PingFang SC" if is_cjk else "Arial"

        # 先试原始字体名：本机装了 Inter/Roboto 就用原字体，
        # 找不到才走别名回退（此前直接映射 Arial，白装）。
        if find_font_face(cand) is not None:
            aliased = FONT_ALIASES.get(low, cand)
            # 别名只是大小写规范化（如 pingfang sc -> PingFang SC）时用规范名。
            return aliased if _norm(aliased) == _norm(cand) else cand
        aliased = FONT_ALIASES.get(low, cand)
        if aliased in ("PingFang SC", "Arial") or find_font_face(aliased) is not None:
            return aliased

    # Nothing matched on local system -> semantic fallback
    joined = " ".join(parts).lower()
    if any(k in joined for k in ("mono", "code", "consol", "courier")):
        return "Menlo" if find_font_face("Menlo") else "Courier New"
    if any(k in joined for k in ("serif", "song", "ming", "times", "georgia")):
        if is_cjk and find_font_face("Songti SC"):
            return "Songti SC"
        return "Times New Roman" if find_font_face("Times New Roman") else default
    return default


def baseline_k(font: str, bold: bool = False, text: str = "") -> float:
    """Return Keynote box-top baseline factor k for (font, bold, text)."""
    cal_key = f"{font}|bold" if bold else font
    if cal_key in CALIBRATED_K:
        k = CALIBRATED_K[cal_key]
    elif font in CALIBRATED_K:
        k = CALIBRATED_K[font]
    else:
        face = find_font_face(font, bold=bold)
        k = face.ascender_ratio if face is not None else DEFAULT_K

    if has_cjk(text):
        k = max(k, CJK_K)
    return k


@lru_cache(maxsize=64)
def _hb_font(path: str, face_index: int) -> tuple[Any, float] | None:
    if not _HAS_HARFBUZZ:
        return None
    try:
        blob = hb.Blob.from_file_path(path)
        face = hb.Face(blob, face_index)
        font = hb.Font(face)
        upem = float(face.upem or 1000)
        return font, upem
    except Exception:
        return None


def _char_em(c: str) -> float:
    """Approximate advance width of one character, in em.

    Used when no local font file can be measured (e.g. converting on
    Linux for a deck that will render in Keynote on macOS). A flat
    0.52em underestimates bold all-caps Latin badly — "KEYFLOW" at
    22px bold measures ~109px in Arial but estimated 80px, so the
    textbox wrapped the final W onto a second line in Keynote.
    Err wide: an over-wide box is invisible for start-anchored text
    and stays centred/right-aligned for middle/end anchors, while an
    under-wide box wraps.
    """
    o = ord(c)
    if o > 0x2E7F or 0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFFEF:
        return 1.0
    if c == " ":
        return 0.30
    if c in "WM":
        return 0.98
    if c in "mw":
        return 0.88
    if c.isupper():
        return 0.74 if c != "I" else 0.34
    if c.isdigit():
        return 0.58
    if c in "ilj.,:;'|!":
        return 0.30
    if c in "ftr()[]{}-":
        return 0.40
    return 0.56


def _heuristic_width(s: str, fs: float, tracking: float = 0.0, bold: bool = False) -> float:
    w = sum(fs * _char_em(c) + tracking * fs for c in s)
    return w * 1.06 if bold else w


def measure_run_width(text: str, font_name: str, bold: bool, fs: float, tracking: float = 0.0) -> float:
    """Measure exact horizontal advance of a text run via HarfBuzz (with heuristic fallback)."""
    if not text:
        return 0.0
    face = find_font_face(font_name, bold=bold)
    if face is not None:
        loaded = _hb_font(face.path, face.face_index)
        if loaded is not None:
            hb_f, upem = loaded
            buf = hb.Buffer()
            buf.add_str(text)
            buf.guess_segment_properties()
            hb.shape(hb_f, buf)
            adv_units = sum(pos.x_advance for pos in (buf.glyph_positions or []))
            w = (adv_units / upem) * fs + tracking * fs * len(text)
            if bold and not face.is_bold:
                w *= 1.08
            return w
    return _heuristic_width(text, fs, tracking, bold)


def measure_line_width(runs: list[tuple[str, str, Any, bool, float, float]]) -> float:
    """Measure total horizontal advance across all runs in a single line."""
    return sum(measure_run_width(r[0], r[1], r[3], r[5], r[4]) for r in runs)

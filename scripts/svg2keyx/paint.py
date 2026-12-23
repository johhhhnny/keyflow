"""Color, stroke, gradient, pattern, and image-resource helpers."""

from __future__ import annotations

import base64
import hashlib
import math
import os
import re
import urllib.parse
import urllib.request
import warnings
from typing import Any

from creator_studio_doc_format.core import (
    RGBA,
    Color,
    Fill,
    Flavor,
    Gradient,
    ImageFill,
    IndirectResource,
    Line,
    Linear,
    Pattern,
    Position,
    Radial,
    Resource,
    Size,
    Stop,
    Stroke,
    Technique,
)

from .context import ConvertContext

NS = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"
NUM_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")

NAMED_COLORS = {
    "black": "#000000",
    "white": "#FFFFFF",
    "red": "#FF0000",
    "green": "#008000",
    "blue": "#0000FF",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#C0C0C0",
    "navy": "#000080",
    "orange": "#FFA500",
    "yellow": "#FFFF00",
    "purple": "#800080",
}

MIME_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/gif": "gif",
    "image/webp": "webp",
    "image/svg+xml": "svg",
    "image/heic": "heic",
    "image/tiff": "tiff",
    "image/bmp": "bmp",
}


def parse_style(el: Any) -> dict[str, str]:
    """Extract inline CSS properties from an element's ``style`` attribute."""
    style_str = el.get("style")
    if not style_str:
        return {}
    out: dict[str, str] = {}
    for decl in style_str.split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def get_attr(el: Any, name: str, style_map: dict[str, str] | None = None, default: str | None = None) -> str | None:
    """Get presentation attribute from inline ``style`` first, then XML attribute."""
    if style_map and name in style_map:
        return style_map[name]
    v = el.get(name)
    return v if v is not None else default


def parse_color(text: str | None) -> tuple[float, float, float, float] | None:
    """Parse '#abc', '#aabbcc', 'rgb(...)', 'rgba(...)', 'none', or named color -> (r,g,b,a)."""
    if text is None:
        return None
    t = text.strip().lower()
    if t in ("none", "transparent", "") or t.startswith("url("):
        return None
    t = NAMED_COLORS.get(t, t)
    if t.startswith("#"):
        h = t[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h[:3]) + (h[3] * 2 if len(h) == 4 else "ff")
        if len(h) == 6:
            h += "ff"
        if len(h) != 8:
            return None
        return (
            int(h[0:2], 16) / 255,
            int(h[2:4], 16) / 255,
            int(h[4:6], 16) / 255,
            int(h[6:8], 16) / 255,
        )
    if t.startswith("rgb"):
        nums = [float(v) for v in re.findall(r"[\d.]+", t)[:4]]
        if len(nums) >= 3:
            a = nums[3] if len(nums) > 3 else 1.0
            return (nums[0] / 255, nums[1] / 255, nums[2] / 255, a)
    return None


def with_alpha(c: tuple[float, float, float, float] | None, mult: float) -> tuple[float, float, float, float] | None:
    if c is None:
        return None
    return (c[0], c[1], c[2], max(0.0, min(1.0, c[3] * mult)))


def color_obj(c: tuple[float, float, float, float]) -> Color:
    return Color(
        rgba=RGBA(
            red=round(c[0], 4),
            green=round(c[1], 4),
            blue=round(c[2], 4),
            alpha=round(c[3], 4),
        )
    )


def solid_fill(c: tuple[float, float, float, float] | None) -> Fill | None:
    return Fill(color=color_obj(c)) if c is not None else None


def dash_pattern(dasharray: str | None) -> Pattern | None:
    if not dasharray or dasharray.strip().lower() == "none":
        return None
    nums = [float(v) for v in NUM_RE.findall(str(dasharray)) if v]
    if not nums:
        return None
    if len(nums) % 2 == 1:
        nums = nums * 2
    on = sum(nums[0::2]) / max(1, len(nums[0::2]))
    if on <= 2.5:
        return Pattern.ROUND_DASH
    if on <= 5:
        return Pattern.SHORT_DASH
    if on <= 9:
        return Pattern.MEDIUM_DASH
    return Pattern.LONG_DASH


def stroke_obj(c: tuple[float, float, float, float] | None, width: float, dasharray: str | None = None) -> Stroke:
    if c is None or width <= 0:
        return Stroke(empty=True)
    return Stroke(
        line=Line(
            color=color_obj(c),
            width=round(min(100.0, max(0.25, width)), 2),
            pattern=dash_pattern(dasharray) or Pattern.SOLID,
        )
    )


def add_resource(ctx: ConvertContext, href: str | None, base_dir: str) -> str | None:
    """Resolve data: URI or relative/absolute file path and store deduplicated bytes in ctx."""
    if not href:
        return None
    href = href.strip()
    if href.startswith("data:"):
        head, _, payload = href.partition(",")
        mime = head[5:].split(";")[0].lower()
        ext = MIME_EXT.get(mime, "bin")
        try:
            data = base64.b64decode(payload) if ";base64" in head else urllib.parse.unquote_to_bytes(payload)
        except Exception:
            return None
    else:
        if href.startswith(("http://", "https://")):
            ctx.report("unsupported-image", f"外链图片暂不支持，已跳过：{href}")
            warnings.warn(f"外链图片暂不支持，已跳过：{href}")
            return None
        if href.startswith("file://"):
            path = urllib.request.url2pathname(urllib.parse.urlparse(href).path)
        else:
            path = href if os.path.isabs(href) else os.path.join(base_dir, href)
            path = urllib.parse.unquote(path)
        # 安全边界：默认只嵌入项目目录内的图片。realpath 先把 ../、绝对路径和
        # 符号链接全部展开再判断，避免恶意/误写的 SVG 把本机任意文件嵌进 .keyx。
        # 先判边界再判存在性，免得借报错探测项目外文件是否存在。
        path = os.path.realpath(path)
        if not ctx.allow_external_images and ctx.project_root:
            root = os.path.realpath(ctx.project_root)
            if os.path.commonpath([path, root]) != root:
                detail = (
                    f"图片位于项目目录之外，已跳过：{href}"
                    "（确需嵌入请加 --allow-external-images）"
                )
                ctx.report("image-outside-project", detail)
                warnings.warn(detail)
                return None
        if not os.path.isfile(path):
            ctx.report("missing-image", f"图片文件不存在，已跳过：{href}")
            warnings.warn(f"图片文件不存在，已跳过：{href}")
            return None
        with open(path, "rb") as fh:
            data = fh.read()
        ext = (os.path.splitext(path)[1] or ".bin").lstrip(".").lower()
    name = f"img_{hashlib.sha1(data).hexdigest()[:12]}.{ext}"
    ctx.resources[name] = data
    return name


def technique_from_el(el: Any, default: Technique = Technique.SCALE_TO_FILL) -> Technique:
    par = (el.get("preserveAspectRatio") or "xMidYMid meet").strip()
    if par.split()[-1] == "none":
        return Technique.STRETCH
    if "slice" in par:
        return Technique.SCALE_TO_FILL
    if "meet" in par:
        return Technique.SCALE_TO_FIT
    return default


def image_fill(
    ctx: ConvertContext,
    href: str | None,
    base_dir: str,
    technique: Technique = Technique.SCALE_TO_FILL,
) -> Fill | None:
    fn = add_resource(ctx, href, base_dir)
    if not fn:
        return None
    return Fill(image=ImageFill(resource=Resource(indirect=IndirectResource(filename=fn)), technique=technique))


def collect_patterns(root: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for el in root.iter():
        tag = el.tag[len(NS) :] if el.tag.startswith(NS) else el.tag
        if tag != "pattern":
            continue
        href = None
        for ch in el.iter():
            t = ch.tag[len(NS) :] if ch.tag.startswith(NS) else ch.tag
            if t == "image":
                href = ch.get("href") or ch.get(XLINK)
                break
        if href:
            out[el.get("id") or ""] = href
    return out


def _parse_pct_or_float(val: str | None, default: float) -> float:
    if val is None or val == "":
        return default
    s = val.strip()
    if s.endswith("%"):
        return float(s[:-1]) / 100.0
    return float(s)


def collect_gradients(root: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for g in root.iter():
        tag = g.tag[len(NS) :] if g.tag.startswith(NS) else g.tag
        if tag not in ("linearGradient", "radialGradient"):
            continue
        gid = g.get("id") or ""
        if not gid:
            continue
        stops: list[tuple[float, tuple[float, float, float, float]]] = []
        for st in g:
            st_tag = st.tag[len(NS) :] if st.tag.startswith(NS) else st.tag
            if st_tag != "stop":
                continue
            st_style = parse_style(st)
            off = _parse_pct_or_float(st.get("offset"), 0.0)
            col = parse_color(get_attr(st, "stop-color", st_style)) or (0.0, 0.0, 0.0, 1.0)
            op = float(get_attr(st, "stop-opacity", st_style, "1") or 1.0)
            stops.append((off, with_alpha(col, op) or (0.0, 0.0, 0.0, 1.0)))
        if not stops:
            continue
        if tag == "linearGradient":
            out[gid] = {
                "kind": "linear",
                "stops": stops,
                "x1": _parse_pct_or_float(g.get("x1"), 0.0),
                "y1": _parse_pct_or_float(g.get("y1"), 0.0),
                "x2": _parse_pct_or_float(g.get("x2"), 1.0),
                "y2": _parse_pct_or_float(g.get("y2"), 0.0),
            }
        else:
            out[gid] = {
                "kind": "radial",
                "stops": stops,
                "cx": _parse_pct_or_float(g.get("cx"), 0.5),
                "cy": _parse_pct_or_float(g.get("cy"), 0.5),
                "r": _parse_pct_or_float(g.get("r"), 0.5),
            }
    return out


def gradient_fill(gr: dict[str, Any]) -> Fill:
    stops = [Stop(color=color_obj(c), fraction=round(o, 4)) for o, c in gr["stops"]]
    if gr["kind"] == "linear":
        dx, dy = gr["x2"] - gr["x1"], gr["y2"] - gr["y1"]
        ang = math.degrees(math.atan2(-dy, dx)) % 360
        flavor = Flavor(linear=Linear(angle=round(ang, 2)))
    else:
        flavor = Flavor(
            radial=Radial(
                start_point=Position(x=gr["cx"], y=gr["cy"]),
                end_point=Position(x=min(1.0, gr["cx"] + gr["r"]), y=gr["cy"]),
                base_natural_size=Size(width=1, height=1),
            )
        )
    return Fill(gradient=Gradient(stops=stops, flavor=flavor))


def resolve_paint(
    text: str | None, grads: dict[str, dict[str, Any]], opacity: float
) -> tuple[tuple[float, float, float, float] | None, dict[str, Any] | None]:
    if text is None:
        return None, None
    t = text.strip()
    if t.startswith("url("):
        gid = t[t.find("#") + 1 : t.rfind(")")].strip()
        return None, grads.get(gid)
    return with_alpha(parse_color(t), opacity), None

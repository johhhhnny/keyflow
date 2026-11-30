"""Bitmap support: read image bytes, measure them, and emit native .keyx ``Image`` objects.

KeyFlow carries every bitmap inside the ``.keyx`` as Base64 data so the compiled
document is a single self-contained file that opens anywhere. Dimensions are read
straight from the file header (PNG / JPEG / GIF / WebP) so ``fit="fill"`` can crop
without pulling in an imaging dependency.
"""

from __future__ import annotations

import base64
import binascii
import re
from pathlib import Path
from typing import Any

from creator_studio_doc_format.core import (
    Base64EncodedResource,
    CanvasObject,
    Geometry,
    Image,
    Mask,
    Position,
    Resource,
    RGBA,
    Size,
    SlideObject,
    Stroke,
    Line,
    Color,
)

from keyflow.layouts.types import BoxRect, PlacedImage
from keyflow.objects.decoration import reflection_model, shadow_model
from keyflow.themes import ThemePreset

_DATA_URI = re.compile(r"^data:(image/[\w.+-]+);base64,(?P<payload>.+)$", re.DOTALL | re.IGNORECASE)
_SUFFIX_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


class ImageSourceError(ValueError):
    """Raised when an image cannot be read or decoded."""


def load_image_source(src: str, base_dir: str | Path | None = None) -> tuple[bytes, str]:
    """Return ``(bytes, filename)`` for a data URI or a path relative to ``base_dir``."""
    match = _DATA_URI.match(src.strip())
    if match:
        try:
            data = base64.b64decode(match.group("payload"), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ImageSourceError(f"image data URI is not valid base64: {exc}") from exc
        subtype = match.group(1).split("/", 1)[1].lower().replace("jpeg", "jpg")
        return data, f"image.{subtype}"

    path = Path(src).expanduser()
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    if not path.is_file():
        raise ImageSourceError(f"image file not found: {path}")
    return path.read_bytes(), path.name


def image_pixel_size(data: bytes) -> tuple[int, int] | None:
    """Read width/height from an image header without decoding pixels."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")

    if data[:6] in (b"GIF87a", b"GIF89a"):
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")

    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X":
            w = int.from_bytes(data[24:27], "little") + 1
            h = int.from_bytes(data[27:30], "little") + 1
            return w, h
        if chunk == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if chunk == b"VP8 ":
            w = int.from_bytes(data[26:28], "little") & 0x3FFF
            h = int.from_bytes(data[28:30], "little") & 0x3FFF
            return w, h

    if data[:2] == b"\xff\xd8":
        idx = 2
        length = len(data)
        while idx + 9 < length:
            if data[idx] != 0xFF:
                idx += 1
                continue
            marker = data[idx + 1]
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                idx += 2
                continue
            seg_len = int.from_bytes(data[idx + 2 : idx + 4], "big")
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h = int.from_bytes(data[idx + 5 : idx + 7], "big")
                w = int.from_bytes(data[idx + 7 : idx + 9], "big")
                return w, h
            idx += 2 + max(2, seg_len)
    return None


def _fit_rects(rect: BoxRect, fit: str, natural: tuple[int, int] | None) -> tuple[BoxRect, BoxRect | None]:
    """Return (image rect, mask rect) for a box and a fit mode."""
    if natural is None or fit == "stretch" or natural[0] <= 0 or natural[1] <= 0:
        return rect, None
    iw, ih = float(natural[0]), float(natural[1])
    box_ratio = rect.w / max(rect.h, 1.0)
    img_ratio = iw / ih

    if fit == "fill":
        if img_ratio > box_ratio:
            draw_h = rect.h
            draw_w = rect.h * img_ratio
        else:
            draw_w = rect.w
            draw_h = rect.w / img_ratio
        draw = BoxRect(rect.x - (draw_w - rect.w) / 2.0, rect.y - (draw_h - rect.h) / 2.0, draw_w, draw_h)
        return draw, rect

    # fit: contain inside the box
    if img_ratio > box_ratio:
        draw_w = rect.w
        draw_h = rect.w / img_ratio
    else:
        draw_h = rect.h
        draw_w = rect.h * img_ratio
    draw = BoxRect(rect.x + (rect.w - draw_w) / 2.0, rect.y + (rect.h - draw_h) / 2.0, draw_w, draw_h)
    return draw, None


def make_image_objects(
    slide_prefix: str,
    image: PlacedImage,
    theme: ThemePreset,
    *,
    base_dir: str | Path | None = None,
) -> list[SlideObject]:
    """Compile a ``PlacedImage`` into a native Keynote image with Base64 payload."""
    data, filename = load_image_source(image.src, base_dir)
    natural = image_pixel_size(data)
    draw, mask_rect = _fit_rects(image.rect, image.fit, natural)

    stroke = Stroke(empty=True)
    if image.border_hex:
        rgb = tuple(int(image.border_hex.lstrip("#")[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
        stroke = Stroke(line=Line(color=Color(rgba=RGBA(red=rgb[0], green=rgb[1], blue=rgb[2], alpha=1.0)), width=2.0))

    geo = Geometry(position=Position(x=draw.x, y=draw.y), size=Size(width=draw.w, height=draw.h))
    if image.rotation:
        geo.angle = float(image.rotation)

    mask = None
    if mask_rect is not None:
        mask = Mask(
            geometry=Geometry(
                position=Position(x=mask_rect.x, y=mask_rect.y),
                size=Size(width=mask_rect.w, height=mask_rect.h),
            )
        )

    payload: dict[str, Any] = dict(
        identifier=f"{slide_prefix}_{image.id}",
        geometry=geo,
        resource=Resource(
            base64_encoded=Base64EncodedResource(
                string=base64.b64encode(data).decode("ascii"),
                filename=filename,
            )
        ),
        mask=mask,
        stroke=stroke,
        opacity=image.opacity,
        description=image.alt or None,
        aspect_ratio_locked=False,
    )
    shadow = shadow_model(getattr(image, "shadow", None))
    if shadow is not None:
        payload["shadow"] = shadow
    reflection = reflection_model(getattr(image, "reflection", None))
    if reflection is not None:
        payload["reflection"] = reflection
    return [SlideObject(object=CanvasObject(image=Image(**payload)))]

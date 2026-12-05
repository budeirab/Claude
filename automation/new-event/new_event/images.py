"""Turn whatever flyer was uploaded into images each platform accepts."""
from __future__ import annotations

import io

from PIL import Image, ImageOps

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/heic", "image/heif"}
SUPPORTED = IMAGE_TYPES | {"application/pdf"}


def _open(data: bytes, mime: str) -> Image.Image:
    if mime == "application/pdf":
        import fitz  # pymupdf

        with fitz.open(stream=data, filetype="pdf") as doc:
            pix = doc[0].get_pixmap(dpi=200)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
    else:
        if mime in ("image/heic", "image/heif"):
            raise ValueError("HEIC photos aren't supported yet: export the flyer as JPEG or PNG.")
        img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB",):
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.convert("RGBA").split()[-1])
        img = bg
    return img


def _jpeg(img: Image.Image, quality: int = 90) -> bytes:
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()


def flyer_jpeg(data: bytes, mime: str, max_side: int = 2048) -> bytes:
    """Full-quality JPEG for the website, Facebook and WhatsApp."""
    img = _open(data, mime)
    img.thumbnail((max_side, max_side))
    return _jpeg(img)


def for_claude(data: bytes, mime: str) -> tuple[bytes, str]:
    """PDFs go to Claude as documents; images are shrunk to a size Claude reads well."""
    if mime == "application/pdf" and len(data) < 25 * 1024 * 1024:
        return data, mime
    img = _open(data, mime)
    img.thumbnail((1568, 1568))
    return _jpeg(img, 88), "image/jpeg"


def instagram_jpeg(data: bytes, mime: str) -> bytes:
    """Instagram feed posts must be between 4:5 (portrait) and 1.91:1 (landscape).

    Letter-size flyers are taller than 4:5, so pad them with a matching border
    instead of cropping off the details.
    """
    img = _open(data, mime)
    img.thumbnail((1440, 1800))
    w, h = img.size
    ratio = w / h
    if 0.8 <= ratio <= 1.91:
        return _jpeg(img)
    if ratio < 0.8:
        new_w, new_h = round(h * 0.8), h
    else:
        new_w, new_h = w, round(w / 1.91)
    # Border colour: the average colour of the flyer's left and right edges, so it blends in.
    strip = max(1, min(w, h) // 50)
    sides = Image.new("RGB", (strip * 2, h))
    sides.paste(img.crop((0, 0, strip, h)), (0, 0))
    sides.paste(img.crop((w - strip, 0, w, h)), (strip, 0))
    edge = sides.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    canvas = Image.new("RGB", (new_w, new_h), edge)
    canvas.paste(img, ((new_w - w) // 2, (new_h - h) // 2))
    return _jpeg(canvas)

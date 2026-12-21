"""Only encrypted WebP is persisted for new portraits. Telegram and Office receive PNG."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageOps

MAX_BYTES = 5_000_000
SIZE = 400


def portrait(raw: bytes) -> bytes:
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 12_000_000 or min(im.size) < 80 or getattr(im, "is_animated", False):
                raise ValueError
            crop = ImageOps.fit(
                ImageOps.exif_transpose(im).convert("RGB"), (SIZE, SIZE), method=Image.Resampling.LANCZOS
            )
            mask = Image.new("L", (SIZE * 3, SIZE * 3))
            ImageDraw.Draw(mask).ellipse((0, 0, mask.width - 1, mask.height - 1), fill=255)
            crop.putalpha(mask.resize(crop.size, Image.Resampling.LANCZOS))
            crop.info.clear()
            out = BytesIO()
            crop.save(out, "WEBP", quality=90, method=5)
            return out.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError):
        raise ValueError("Пришли обычное фото от 80 × 80 пикселей, до 5 МБ и 12 Мп.") from None


def for_storage(raw: bytes | None) -> bytes | None:
    # Convert a legacy portrait once, only when its draft or document is written again.
    if raw and raw.startswith(b"\x89PNG"):
        return portrait(raw)
    return raw


def as_png(raw: bytes, *, framed=False, frame_color=(255, 255, 255, 68)) -> bytes:
    # Old drafts and saved documents may still have PNG photos.
    with Image.open(BytesIO(raw), formats=("PNG", "WEBP")) as im:
        image = im.convert("RGBA")
    if framed:
        side = SIZE + 30
        frame = Image.new("RGBA", (side, side))
        ImageDraw.Draw(frame).ellipse((1, 1, side - 2, side - 2), outline=frame_color,
                                      width=16 if frame_color == "#FFFFFF" else 4)
        frame.alpha_composite(image, (15, 15))
        image = frame
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()

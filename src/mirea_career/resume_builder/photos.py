"""Only encrypted WebP is persisted for new portraits. Telegram and Office receive PNG."""

from io import BytesIO
from threading import Lock

from PIL import Image, ImageDraw, ImageOps

MAX_BYTES = 5_000_000
SIZE = 400
_decode_lock = Lock()


def portrait(raw: bytes) -> bytes:
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError
        # Also covers legacy conversions and survives cancellation of the
        # calling coroutine. Telegram downloads can still run concurrently.
        with _decode_lock, Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 12_000_000 or min(im.size) < 80 or getattr(im, "is_animated", False):
                raise ValueError
            # Validate original dimensions first. Let libjpeg scale on decode,
            # keeping at least 2x the output size for the final Lanczos pass.
            if im.format == "JPEG":
                im.draft("RGB", (SIZE * 2, SIZE * 2))
            # A centred square commutes with EXIF flips and right-angle rotations.
            # Rotate only the small crop, never a second full-resolution image.
            source = im if im.mode == "RGB" else im.convert("RGB")
            crop = ImageOps.fit(source, (SIZE, SIZE), method=Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(crop, in_place=True)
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

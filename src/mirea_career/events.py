"""Published career events and local, metadata-free covers."""
import base64
from datetime import datetime
from io import BytesIO
from uuid import UUID

from PIL import Image, ImageOps
from pydantic import Field, ValidationError, ValidationInfo, field_validator

from .consultations.errors import Problem
from .consultations.models import MOSCOW, Clock, Model
from .consultations.validation import OPTIONS
from .database import Database
from .urls import checked_https


class Event(Model):
    id: UUID
    version: int = Field(ge=0, strict=True)
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=3, max_length=2500)
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    time: Clock
    place: str = Field(min_length=2, max_length=200)
    placeDetail: str = Field(default="", max_length=OPTIONS["eventPlaceDetailLimit"])
    url: str = Field(default="", max_length=500)
    published: bool = Field(strict=True)
    photo: str | None = Field(default=None, max_length=1_400_000)

    @field_validator("placeDetail")
    @classmethod
    def venue_detail(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("place") == "Онлайн":
            return ""
        if any(not char.isprintable() and char not in "\u00a0\u202f" for char in value):
            raise ValueError("invalid venue detail")
        return " ".join(value.split())


def cover(data: str) -> bytes:
    try:
        raw = base64.b64decode(data, validate=True)
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 8_000_000 or getattr(image, "is_animated", False):
                raise ValueError
            image.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            clean = ImageOps.exif_transpose(image)
            clean = clean.convert("RGBA" if clean.has_transparency_data else "RGB")
            clean.info.clear()
            buffer = BytesIO()
            clean.save(buffer, format="WEBP", quality=84, method=5)
            return buffer.getvalue()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise Problem(422, "Не удалось прочитать обложку. Выберите другое фото.") from exc


class Events:
    def __init__(self, database: Database):
        self.database = database
        self.privacy = database.privacy

    def list(self, staff):
        with self.database.pool.connection() as db:
            sql = "SELECT id, payload FROM events"
            args = ()
            if not staff:
                sql += " WHERE published AND starts>=%s"
                args = (datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M"),)
            return [self.privacy.unpack(f"event:{key}", payload)
                    for key, payload in db.execute(sql + " ORDER BY starts, id", args)]

    def image(self, key, staff):
        with self.database.pool.connection() as db:
            row = db.execute("""SELECT cover, id FROM events WHERE id=%s AND
                              (%s OR (published AND starts>=%s))""",
                             (key, staff, datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M"))).fetchone()
            if not row or not row[0]:
                raise Problem(404, "Обложка недоступна.")
            return self.privacy.read(f"cover:{row[1]}", row[0])

    def save(self, data):
        try:
            event = Event.model_validate(data)
            starts = f"{event.date} {event.time}"
            datetime.fromisoformat(starts)
            if event.url:
                checked_https(event.url)
        except (ValidationError, ValueError) as exc:
            if isinstance(exc, ValidationError) and any(
                issue["loc"] == ("placeDetail",) for issue in exc.errors(include_input=False)
            ):
                raise Problem(422, f"Укажите точное место одной строкой до {OPTIONS['eventPlaceDetailLimit']} символов.") from exc
            raise Problem(422, "Проверьте поля мероприятия. Для регистрации нужна ссылка HTTPS.") from exc
        if event.published and starts <= datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M"):
            raise Problem(422, "Для публикации выберите будущее время по Москве.")
        photo = cover(event.photo) if event.photo else None
        item = event.model_dump(mode="json", exclude={"photo"})
        context = f"event:{item['id']}"
        if photo:
            photo = self.privacy.seal(f"cover:{item['id']}", photo)
        with self.database.edit_record("event", item["id"]) as db:
            previous = db.execute("SELECT version, cover, payload FROM events WHERE id=%s", (item["id"],)).fetchone()
            if event.version != (previous[0] if previous else 0):
                raise Problem(409, "Мероприятие изменилось. Откройте его заново.")
            # Older clients omit the detail entirely. Keep it only for the same venue.
            old = {}
            if previous and (event.place not in OPTIONS["eventPlaces"] or "placeDetail" not in event.model_fields_set):
                old = self.privacy.unpack(context, previous[2])
            if event.place not in OPTIONS["eventPlaces"] and old.get("place") != event.place:
                raise Problem(422, "Выберите место проведения из списка.")
            if old.get("place") == event.place and "placeDetail" not in event.model_fields_set:
                item["placeDetail"] = old.get("placeDetail", "")
            if previous and event.photo is None:
                photo = previous[1]
            item.update(hasPhoto=bool(photo), version=event.version + 1)
            db.execute("""INSERT INTO events(id, starts, published, version, payload, cover)
                          VALUES (%s, %s, %s, %s, %s, %s)
                          ON CONFLICT (id) DO UPDATE SET starts=EXCLUDED.starts, published=EXCLUDED.published,
                              version=EXCLUDED.version, payload=EXCLUDED.payload, cover=EXCLUDED.cover""",
                       (item["id"], starts, event.published, item["version"], self.privacy.pack(context, item), photo))
        return item

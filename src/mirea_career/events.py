"""Published career events and local, metadata-free covers."""
import base64
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from io import BytesIO
from uuid import UUID

from PIL import Image, ImageOps
from pydantic import Field, ValidationError

from .consultations.errors import Problem
from .consultations.models import MOSCOW, Clock, Model
from .consultations.validation import OPTIONS
from .urls import checked_https


class Event(Model):
    id: UUID
    version: int = Field(ge=0, strict=True)
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=3, max_length=2500)
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    time: Clock
    place: str = Field(min_length=2, max_length=200)
    url: str = Field(default="", max_length=500)
    published: bool = Field(strict=True)
    photo: str | None = Field(default=None, max_length=1_400_000)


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
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, starts TEXT NOT NULL, published INTEGER NOT NULL,
                version INTEGER NOT NULL, payload TEXT NOT NULL, cover BLOB
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS event_calendar ON events(starts)")

    def list(self, staff):
        with closing(sqlite3.connect(self.path)) as db:
            sql = "SELECT payload FROM events"
            args = ()
            if not staff:
                sql += " WHERE published=1 AND starts>=?"
                args = (datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M"),)
            return [json.loads(row[0]) for row in db.execute(sql + " ORDER BY starts, id", args)]

    def image(self, key, staff):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("""SELECT cover FROM events WHERE id=? AND
                              (? OR (published=1 AND starts>=?))""",
                             (key, staff, datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M"))).fetchone()
            if not row or not row[0]:
                raise Problem(404, "Обложка недоступна.")
            return row[0]

    def save(self, data):
        try:
            event = Event.model_validate(data)
            starts = f"{event.date} {event.time}"
            datetime.fromisoformat(starts)
            if event.url:
                checked_https(event.url)
        except (ValidationError, ValueError) as exc:
            raise Problem(422, "Проверьте поля мероприятия. Для регистрации нужна ссылка HTTPS.") from exc
        if event.published and starts <= datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M"):
            raise Problem(422, "Для публикации выберите будущее время по Москве.")
        photo = cover(event.photo) if event.photo else None
        item = event.model_dump(mode="json", exclude={"photo"})
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT version, cover, payload FROM events WHERE id=?", (item["id"],)).fetchone()
            if event.version != (previous[0] if previous else 0):
                raise Problem(409, "Мероприятие изменилось. Откройте его заново.")
            # Previously saved free-text venues may be kept unchanged on that event only.
            if event.place not in OPTIONS["eventPlaces"] and (
                not previous or json.loads(previous[2])["place"] != event.place
            ):
                raise Problem(422, "Выберите место проведения из списка.")
            if previous and event.photo is None:
                photo = previous[1]
            item.update(hasPhoto=bool(photo), version=event.version + 1)
            db.execute("""INSERT OR REPLACE INTO events(id, starts, published, version, payload, cover)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (item["id"], starts, event.published, item["version"], json.dumps(item), photo))
        return item

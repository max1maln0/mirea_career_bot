"""One staff-only selection for the archive, statistics and both export channels."""
import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from .errors import Problem
from .models import MOSCOW, Model
from .validation import OPTIONS
from .workflow import current_item

FORMATS = {"online": "Онлайн", "in_person": "Очно", "any": "Любой"}
STATES = {
    "in_review": "На рассмотрении", "needs_reply": "Ожидается ответ студента",
    "move": "Запрошен перенос", "scheduled": "Назначена", "pending": "Итог не указан",
    "conducted": "Проведена", "no_show": "Неявка", "cancelled": "Отменена",
}
WAITING = ("in_review", "needs_reply", "move")
CHOICES = {"institute": "Институт", "course": "Курс", "status": "Статус", "format": "Формат", "topic": "Тема"}
Values = Annotated[list[Annotated[str, Field(min_length=1, max_length=160)]], Field(max_length=40)]
Day = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]


class Filters(Model):
    basis: Literal["submitted", "meeting"] = "submitted"
    start: Day | None = None
    end: Day | None = None
    undated: bool = False
    institute: Values = Field(default_factory=list)
    course: Values = Field(default_factory=list)
    status: Values = Field(default_factory=list)
    format: Values = Field(default_factory=list)
    topic: Values = Field(default_factory=list)
    search: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def validate_filters(self) -> Self:
        if self.start or self.end:
            if (not self.start or not self.end or self.undated or
                    date.fromisoformat(self.start) > date.fromisoformat(self.end)):
                raise ValueError("invalid range")
        if self.start and self.start < "1900-01-01":
            raise ValueError("invalid year")
        if set(self.status) - STATES.keys() or set(self.format) - FORMATS.keys():
            raise ValueError("unknown selection")
        if any(not v.isprintable() for v in [self.search, *self.institute, *self.course, *self.topic] if v):
            raise ValueError("invalid search")
        return self

    def matches(self, row):
        if self.basis == "meeting" and not row.day and not self.undated:
            return False
        if self.undated and row.day:
            return False
        if self.start and (not row.day or not self.start <= row.day <= self.end):
            return False
        for key in CHOICES:
            accepted = getattr(self, key)
            if accepted and row.field(key) not in accepted:
                return False
        text = " ".join(row.item[key] for key in ("fullName", "group", "topic"))
        return self.search.casefold() in text.casefold()

    @property
    def period(self):
        label = "Дата подачи" if self.basis == "submitted" else "Дата встречи"
        if self.start:
            dates = [date.fromisoformat(day).strftime("%d.%m.%Y") for day in (self.start, self.end)]
            return label + " · " + " — ".join(dates)
        return label + (" · Без даты" if self.undated else " · За всё время")


class Export(Model):
    mode: Literal["preview", "download", "telegram"]
    filters: Filters
    offset: int | None = Field(default=None, ge=0, strict=True)
    # Keep older clients' full exports. The Mini App explicitly selects the scope.
    includeRegistry: StrictBool = True
    revision: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def check_page(self) -> Self:
        if self.offset is not None and (self.mode != "preview" or (self.offset and not self.revision)):
            raise ValueError("Only a versioned preview can be continued")
        return self


def submitted(item):
    timestamp = item.get("_submittedAt") or item.get("_consent", {}).get("acceptedAt")
    return datetime.fromtimestamp(timestamp, MOSCOW).replace(tzinfo=None) if timestamp else None


@dataclass
class Row:
    item: dict
    created: datetime | None
    meeting: dict
    day: str | None
    status: str

    def field(self, key):
        if key == "status":
            return self.status
        if key == "format":
            return self.meeting.get("format", self.item["format"])
        return self.item[key]


def make_row(item, basis, now):
    item = current_item(item, now)
    created = submitted(item)
    meeting = item.get("meeting") or item.get("_cancelledMeeting") or {}
    day = meeting.get("date") if basis == "meeting" else (created.date().isoformat() if created else None)
    status = item["status"]
    if item.get("outcome"):
        status = item["outcome"]
    elif item.get("rescheduleOptions") and not item.get("proposal"):
        status = "move"
    elif status == "scheduled" and meeting["date"] + meeting["to"] <= now:
        status = "pending"
    return Row(item, created, meeting, day, status)


def counts(rows):
    values = Counter(row.status for row in rows)
    return {"total": len(rows), "waiting": sum(values[s] for s in WAITING),
            **{key: values[key] for key in STATES}}


class Report:
    PAGE_SIZE = 30

    def __init__(self, database, filters, revision=None):
        self.filters = filters
        self.now = datetime.now(MOSCOW)
        now = self.now.strftime("%Y-%m-%d%H:%M")
        self.rows = []
        years = {self.now.year}
        options = {key: dict.fromkeys(OPTIONS[key + "s"]) for key in ("institute", "course", "topic")}
        digest = hashlib.sha256()
        with database.pool.connection() as db, db.cursor("report", binary=True) as records:
            records.itersize = 256
            records.execute("SELECT id, owner, payload FROM consultations ORDER BY seq DESC")
            for record in records:
                item = database.privacy.item(*record)
                row = make_row(item, filters.basis, now)
                if row.created:
                    years.add(row.created.year)
                if row.meeting:
                    years.add(int(row.meeting["date"][:4]))
                for key, values in options.items():
                    values[row.field(key)] = None
                if not filters.matches(row):
                    continue
                self.rows.append(row)
                digest.update(f"{row.item['id']}:{row.item['version']}:{row.status};".encode())
        self.rows.sort(key=lambda row: row.day or "", reverse=True)
        self.revision = digest.hexdigest()
        if revision and revision != self.revision:
            raise Problem(409, "Заявки изменились. Обновите список перед выгрузкой.")
        self.years = sorted(years, reverse=True)
        self.options = {key: {v: v for v in values} for key, values in options.items()}
        self.options.update(status=STATES, format=FORMATS)

    def preview(self, offset=None):
        # Older clients omit offset. Totals and export always use the full selection.
        page = self.rows if offset is None else self.rows[offset:offset + self.PAGE_SIZE]
        return {"revision": self.revision, "years": self.years, "options": self.options,
                "counts": counts(self.rows), "items": [
                    {"id": row.item["id"], "day": row.day, "status": STATES[row.status],
                     **{key: row.item[key] for key in ("fullName", "group", "topic")}}
                    for row in page
                ]}

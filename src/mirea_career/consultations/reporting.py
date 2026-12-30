"""One staff-only selection for the archive, statistics and both export channels."""
import hashlib
from array import array
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from itertools import chain, islice
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from .errors import Problem
from .models import MOSCOW, Model
from .validation import OPTIONS
from .workflow import current_item

FORMATS = {"online": "Онлайн", "in_person": "Очно", "any": "Любой"}
STATES = {
    "in_review": "На рассмотрении", "needs_reply": "Ожидается ответ студента",
    "move": "Запрошен перенос", "needs_dates": "Ожидаются новые даты",
    "scheduled": "Назначена", "pending": "Итог не указан",
    "conducted": "Проведена", "no_show": "Неявка", "declined": "Отказ", "cancelled": "Отменена",
}
WAITING = ("in_review", "needs_reply", "move")
CHOICES = {"institute": "Институт", "course": "Курс или статус", "status": "Статус", "format": "Формат", "topic": "Тема"}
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
        if (self.start or self.end) and (
            not self.start or not self.end or self.undated
            or date.fromisoformat(self.start) > date.fromisoformat(self.end)
        ):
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
        field = "подачи" if self.basis == "submitted" else "встречи"
        if self.undated:
            return f"Заявки без даты {field}"
        if self.start:
            start, end = (date.fromisoformat(day) for day in (self.start, self.end))
            return f"По дате {field} с {start:%d.%m.%Y} по {end:%d.%m.%Y}"
        return f"За весь период по дате {field}"


class Export(Model):
    mode: Literal["preview", "download", "telegram"]
    filters: Filters
    offset: int | None = Field(default=None, ge=0, le=2_147_483_647, strict=True)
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
    elif status == "cancelled" and not meeting and item.get("cancellationReason"):
        # A staff refusal before a meeting was booked. Student withdrawals remain cancellations.
        status = "declined"
    elif item.get("needsNewDates") and status in ("in_review", "scheduled"):
        # Waiting for the student's dates takes precedence over a pending move.
        status = "needs_dates"
    elif item.get("rescheduleOptions") and not item.get("proposal"):
        status = "move"
    elif status == "scheduled" and meeting["date"] + meeting["to"] <= now:
        status = "pending"
    return Row(item, created, meeting, day, status)


PAGE_SIZE = 30
BATCH_SIZE = 256
MAX_REGISTRY = 20_000
LIMIT_MESSAGE = "В реестре больше 20 000 заявок. Сократите период или выгрузите только статистику."


def counts(values):
    return {"total": values.total(), "waiting": sum(values[s] for s in WAITING),
            **{key: values[key] for key in STATES}}


class Report:
    """Scan once, retaining counts and ordered numeric references, never the decrypted archive."""

    def __init__(self, database, db, export: Export):
        self.filters = filters = export.filters
        self.db = db
        self.privacy = database.privacy
        self.now = datetime.now(MOSCOW)
        self.clock = self.now.strftime("%Y-%m-%d%H:%M")
        self.days = defaultdict(lambda: array("q"))
        self.groups = {key: defaultdict(Counter) for key in ("institute", "topic", "month")}
        totals = Counter()
        years = {self.now.year}
        options = {key: dict.fromkeys(OPTIONS[key + "s"]) for key in ("institute", "course", "topic")}
        digest = hashlib.sha256()
        preview = export.mode == "preview"
        with db.cursor("report", binary=True) as records:
            records.itersize = BATCH_SIZE
            records.execute("SELECT seq, id, owner, payload FROM consultations ORDER BY seq DESC")
            for seq, *record in records:
                item = self.privacy.item(*record)
                row = make_row(item, filters.basis, self.clock)
                if preview:
                    if row.created:
                        years.add(row.created.year)
                    if row.meeting:
                        years.add(int(row.meeting["date"][:4]))
                    for key, values in options.items():
                        values[row.field(key)] = None
                if not filters.matches(row):
                    continue
                totals[row.status] += 1
                if preview or export.includeRegistry:
                    if not preview and totals.total() > MAX_REGISTRY:
                        raise Problem(413, LIMIT_MESSAGE)
                    self.days[row.day or ""].append(seq)
                if not preview:
                    for key, group in self.groups.items():
                        label = (row.day[:7] if row.day else "Без даты") if key == "month" else row.field(key)
                        group[label][row.status] += 1
                digest.update(f"{item['id']}:{item['version']}:{row.status};".encode())
        self.totals = counts(totals)
        self.revision = digest.hexdigest()
        if export.revision and export.revision != self.revision:
            raise Problem(409, "Заявки изменились. Обновите список перед выгрузкой.")
        self.years = sorted(years, reverse=True)
        self.options = {key: {v: v for v in values} for key, values in options.items()}
        self.options.update(status=STATES, format=FORMATS)

    def rows(self, offset=0, limit=None):
        # Both reads run in one repeatable-read snapshot. Keep the original day/seq ordering.
        ordered = chain.from_iterable(self.days[day] for day in sorted(self.days, reverse=True))
        selected = islice(ordered, offset, None if limit is None else offset + limit)
        while batch := list(islice(selected, BATCH_SIZE)):
            records = self.db.execute(
                "SELECT seq, id, owner, payload FROM consultations WHERE seq = ANY(%s::bigint[])",
                (batch,), binary=True,
            )
            indexed = {seq: record for seq, *record in records}
            for seq in batch:
                yield make_row(self.privacy.item(*indexed[seq]), self.filters.basis, self.clock)


def preview(database, export):
    with database.snapshot() as db:
        report = Report(database, db, export)
        return {"revision": report.revision, "years": report.years, "options": report.options,
                "counts": report.totals, "registryLimit": MAX_REGISTRY, "items": [
                    {"id": row.item["id"], "day": row.day, "status": STATES[row.status],
                     **{key: row.item[key] for key in ("fullName", "group", "topic")}}
                    for row in report.rows(export.offset or 0, PAGE_SIZE)
                ]}

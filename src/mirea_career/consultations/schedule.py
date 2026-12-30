"""Exceptions to the consultant's calendar, in Moscow local time."""
import hashlib
import json
from copy import copy
from datetime import date as calendar_date
from datetime import datetime
from uuid import uuid4

from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from .errors import Problem
from .models import MOSCOW, Clock, Model
from .reminders import mark_dates, pending_calendar, preferences
from .review import choices, on_days, watch_dates
from .validation import bookable
from .workflow import current_item


class Hours(Model):
    start: Clock = Field(alias="from")
    to: Clock


class ScheduleEdit(Model):
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    version: str | None = Field(pattern=r"^[a-f0-9]{32}$")
    confirmation: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    # null closes the day, an empty list reopens it.
    periods: list[Hours] | None

    @model_validator(mode="after")
    def validate_hours(self):
        day = calendar_date.fromisoformat(self.date)
        if not bookable(day) or day < datetime.now(MOSCOW).date():
            raise ValueError("not a working day")
        previous = ""
        if self.periods:
            self.periods.sort(key=lambda slot: slot.start)
            for slot in self.periods:
                if slot.start >= slot.to or slot.start < previous:
                    raise ValueError("invalid or overlapping hours")
                previous = slot.to
        return self


def overlaps(periods, slot):
    return periods is None or any(
        p["from"] < slot["to"] and slot["from"] < p["to"] for p in periods
    )


def check_open(db, slots):
    """Run inside the same write transaction as request creation or scheduling."""
    for slot in slots:
        row = db.execute("SELECT periods FROM closures WHERE day=%s", (slot["date"],)).fetchone()
        if row and overlaps(row[0], slot):
            date = calendar_date.fromisoformat(slot["date"]).strftime("%d.%m.%Y")
            raise Problem(409, f"На выбранное время {date} приём закрыт. Выберите другой интервал.")


def upcoming(db):
    today = datetime.now(MOSCOW).date().isoformat()
    return {day: {"version": version, "periods": raw}
            for day, version, raw in db.execute(
                "SELECT day::text, version, periods FROM closures WHERE day >= %s ORDER BY day", (today,))}


def review_requests(db, privacy, edit, periods, moment, telegram, records):
    """Recalculate under the write lock, even on confirmation. Return counts only."""
    day = edit.date
    pending, calendar = pending_calendar(db, privacy, {day}, records, moment)
    previous = copy(calendar)
    calendar.closures = {**calendar.closures, day: periods}
    affected = []
    lost = []
    restored = []
    for item in pending:
        slots = choices(item)
        changed = any(overlaps(periods, s) for s in previous.windows(item["id"], slots, future=True)
                      if s["date"] == day)
        if not changed and not item.get("needsNewDates"):
            continue
        remains = any(calendar.windows(item["id"], slots, future=True))
        if item.get("needsNewDates"):
            if remains:
                restored.append(item)
            continue
        notify = not remains and telegram and item["_owner"] > 0 and preferences(db, privacy, item["_owner"])["updates"]
        affected.append((item["id"], item["version"], remains, notify))
        if not remains:
            lost.append((item, notify))

    if affected:
        snapshot = json.dumps([day, edit.version, periods, affected]).encode()
        confirmation = hashlib.sha256(snapshot).hexdigest()
        if edit.confirmation != confirmation:
            return {"affected": len(affected), "lost": len(lost),
                    "notifications": sum(send for _, send in lost), "confirmation": confirmation}
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id = ANY(%s::uuid[]) AND kind='options'",
                   ([row[0] for row in affected],))
    for item in restored:
        mark_dates(db, privacy, item, False)
    for item, send in lost:
        mark_dates(db, privacy, item, True, send=send)
    for item in pending:
        if telegram and item["_owner"] > 0:
            watch_dates(db, item, calendar)


def update_schedule(database, edit: ScheduleEdit, telegram=False):
    day = edit.date
    periods = edit.model_dump(by_alias=True)["periods"]
    with database.calendar_write() as db:
        row = db.execute("SELECT version FROM closures WHERE day=%s", (day,)).fetchone()
        if (row[0] if row else None) != edit.version:
            raise Problem(409, "Расписание изменилось. Закройте окно и выберите дату заново.")
        moment = datetime.now(MOSCOW)
        now = moment.strftime("%Y-%m-%d%H:%M")
        if day < now[:10]:
            raise Problem(409, "Эта дата уже прошла.")
        records = list(on_days(db, database.privacy, {day}))
        if periods != []:
            for raw in records:
                item = current_item(raw, now)
                for key in ("meeting", "proposal"):
                    slot = item.get(key)
                    if not slot or slot["date"] != day or day + slot["to"] <= now:
                        continue
                    if overlaps(periods, slot):
                        reason = "назначена встреча" if key == "meeting" else "ожидается ответ студента"
                        raise Problem(409, f"С {slot['from']} до {slot['to']} {reason}. Выберите другое время.")
        impact = review_requests(db, database.privacy, edit, periods, moment, telegram, records)
        if impact:
            return {"impact": impact, "error": "Проверьте, как изменятся заявки, и подтвердите закрытие приёма."}
        if periods == []:
            db.execute("DELETE FROM closures WHERE day=%s", (day,))
        else:
            db.execute("INSERT INTO closures(day, version, periods) VALUES (%s, %s, %s)"
                       " ON CONFLICT (day) DO UPDATE SET version=EXCLUDED.version, periods=EXCLUDED.periods",
                       (day, uuid4().hex, Jsonb(periods)))
        return upcoming(db)

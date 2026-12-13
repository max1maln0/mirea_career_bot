"""Exceptions to the consultant's calendar, in Moscow local time."""
import json
import sqlite3
from contextlib import closing
from datetime import date as calendar_date, datetime
from uuid import uuid4

from pydantic import Field, model_validator

from .errors import Problem
from .models import Clock, Model, MOSCOW
from .validation import bookable
from .workflow import current_item


class Hours(Model):
    start: Clock = Field(alias="from")
    to: Clock


class ScheduleEdit(Model):
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    version: str | None = Field(pattern=r"^[a-f0-9]{32}$")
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
        row = db.execute("SELECT periods FROM closures WHERE day=?", (slot["date"],)).fetchone()
        if row and overlaps(json.loads(row[0]), slot):
            date = calendar_date.fromisoformat(slot["date"]).strftime("%d.%m.%Y")
            raise Problem(409, f"На выбранное время {date} приём закрыт. Выберите другой интервал.")


def upcoming(db):
    today = datetime.now(MOSCOW).date().isoformat()
    return {day: {"version": version, "periods": json.loads(raw)}
            for day, version, raw in db.execute(
                "SELECT day, version, periods FROM closures WHERE day >= ? ORDER BY day", (today,))}


def update_schedule(path, edit: ScheduleEdit):
    day = edit.date
    periods = edit.model_dump(by_alias=True)["periods"]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT version FROM closures WHERE day=?", (day,)).fetchone()
        if (row[0] if row else None) != edit.version:
            raise Problem(409, "Расписание изменилось. Закройте окно и выберите дату заново.")
        now = datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")
        if day < now[:10]:
            raise Problem(409, "Эта дата уже прошла.")
        if periods == []:
            db.execute("DELETE FROM closures WHERE day=?", (day,))
        else:
            rows = db.execute("""SELECT payload FROM consultations WHERE
                json_extract(payload,'$.meeting.date')=? OR json_extract(payload,'$.proposal.date')=?""", (day, day))
            for (raw,) in rows:
                item = current_item(json.loads(raw), now)
                for key in ("meeting", "proposal"):
                    slot = item.get(key)
                    if not slot or slot["date"] != day or day + slot["to"] <= now:
                        continue
                    if overlaps(periods, slot):
                        reason = "назначена встреча" if key == "meeting" else "ожидается ответ студента"
                        raise Problem(409, f"С {slot['from']} до {slot['to']} {reason}. Выберите другое время.")
            db.execute("INSERT OR REPLACE INTO closures(day, version, periods) VALUES (?,?,?)",
                       (day, uuid4().hex, json.dumps(periods)))
        db.execute("UPDATE inbox_state SET revision=lower(hex(randomblob(16))) WHERE id=1")
        return upcoming(db)

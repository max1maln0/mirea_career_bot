"""Exceptions to the consultant's calendar, in Moscow local time."""
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import date as calendar_date, datetime, timedelta
from uuid import uuid4

from pydantic import Field, model_validator

from .errors import Problem
from .models import Clock, Model, MOSCOW
from .reminders import clear_updates, enqueue, preferences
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
        row = db.execute("SELECT periods FROM closures WHERE day=?", (slot["date"],)).fetchone()
        if row and overlaps(json.loads(row[0]), slot):
            date = calendar_date.fromisoformat(slot["date"]).strftime("%d.%m.%Y")
            raise Problem(409, f"На выбранное время {date} приём закрыт. Выберите другой интервал.")


def upcoming(db):
    today = datetime.now(MOSCOW).date().isoformat()
    return {day: {"version": version, "periods": json.loads(raw)}
            for day, version, raw in db.execute(
                "SELECT day, version, periods FROM closures WHERE day >= ? ORDER BY day", (today,))}


def free_parts(slot, periods):
    """A consultant can confirm a shorter meeting within a student's window."""
    if periods is None:
        return []
    start, end = slot["from"], slot["to"]
    parts = []
    for pause in periods:
        if pause["from"] >= end:
            break
        if pause["from"] > start:
            parts.append((start, pause["from"]))
        start = max(start, pause["to"])
        if start >= end:
            return parts
    parts.append((start, end))
    return parts


def review_requests(db, edit, periods, moment, telegram):
    """Recalculate under the write lock, even on confirmation. Return counts only."""
    day = edit.date
    now = moment.strftime("%Y-%m-%d%H:%M")
    earliest = (moment + timedelta(minutes=1)).strftime("%Y-%m-%d%H:%M")
    calendar = {day_key: entry["periods"] for day_key, entry in upcoming(db).items()}
    previous = calendar.get(day, [])
    calendar[day] = periods
    affected = []
    lost = []
    restored = []
    rows = db.execute("""
        SELECT payload FROM consultations
        WHERE json_extract(payload, '$.outcome') IS NULL
          AND (json_extract(payload, '$.status') IN ('in_review', 'needs_reply')
               OR json_extract(payload, '$.rescheduleOptions') IS NOT NULL)
          AND EXISTS (SELECT 1 FROM json_each(COALESCE(json_extract(payload, '$.rescheduleOptions'),
                                                       json_extract(payload, '$.intervals')))
                      WHERE json_extract(value, '$.date') = ?)
        ORDER BY id
    """, (day,))
    for (raw,) in rows:
        item = current_item(json.loads(raw), now)
        if item.get("proposal") or (item["status"] != "in_review" and not item.get("rescheduleOptions")):
            continue
        choices = item.get("rescheduleOptions") or item["intervals"]
        # A window that has already started can still fit a shorter meeting today.
        future = [{**s, "from": max(earliest, s["date"] + s["from"])[10:]}
                  for s in choices if s["date"] + s["to"] > earliest]
        # Only count newly closed time, including extensions of a previous break.
        changed = any(overlaps(periods, {"from": start, "to": end})
                      for s in future if s["date"] == day
                      for start, end in free_parts(s, previous))
        if not changed and not item.get("needsNewDates"):
            continue
        remains = any(free_parts(s, calendar.get(s["date"], [])) for s in future)
        if item.get("needsNewDates") and remains:
            restored.append(item)
        if changed:
            notify = not remains and telegram and item["_owner"] > 0 and preferences(db, item["_owner"])["updates"]
            affected.append((item["id"], item["version"], remains, notify))
            if not remains:
                lost.append((item, notify))

    if affected:
        snapshot = json.dumps([day, edit.version, periods, affected]).encode()
        confirmation = hashlib.sha256(snapshot).hexdigest()
        if edit.confirmation != confirmation:
            return {"affected": len(affected), "lost": len(lost),
                    "notifications": sum(send for _, send in lost), "confirmation": confirmation}
    for item in restored:
        item.pop("needsNewDates")
        db.execute("DELETE FROM link_outbox WHERE request_id=? AND channel='update:closed'", (item["id"],))
    for item, send in lost:
        item["needsNewDates"] = True
        clear_updates(db, item["id"])
        if send:
            enqueue(db, item, "update:closed")
    for item in restored + [record for record, _ in lost]:
        item["version"] += 1
        db.execute("UPDATE consultations SET payload=? WHERE id=?", (json.dumps(item), item["id"]))


def update_schedule(path, edit: ScheduleEdit, telegram=False):
    day = edit.date
    periods = edit.model_dump(by_alias=True)["periods"]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT version FROM closures WHERE day=?", (day,)).fetchone()
        if (row[0] if row else None) != edit.version:
            raise Problem(409, "Расписание изменилось. Закройте окно и выберите дату заново.")
        moment = datetime.now(MOSCOW)
        now = moment.strftime("%Y-%m-%d%H:%M")
        if day < now[:10]:
            raise Problem(409, "Эта дата уже прошла.")
        if periods != []:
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
        impact = review_requests(db, edit, periods, moment, telegram)
        if impact:
            return {"impact": impact, "error": "Проверьте, как изменятся заявки, и подтвердите закрытие приёма."}
        if periods == []:
            db.execute("DELETE FROM closures WHERE day=?", (day,))
        else:
            db.execute("INSERT OR REPLACE INTO closures(day, version, periods) VALUES (?,?,?)",
                       (day, uuid4().hex, json.dumps(periods)))
        db.execute("UPDATE inbox_state SET revision=lower(hex(randomblob(16))) WHERE id=1")
        return upcoming(db)

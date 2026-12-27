"""Pending student time windows and a single working-day inbox summary."""
from datetime import datetime, timedelta

from .models import MOSCOW
from .notices import day_label
from .validation import bookable
from .workflow import current_item


def timestamp(slot, field):
    return int(datetime.fromisoformat(slot["date"] + "T" + slot[field]).replace(tzinfo=MOSCOW).timestamp())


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


def free_windows(db, slots, calendar=None):
    """Split student windows at closures, for both the calendar timer and delayed notices."""
    if calendar is None:
        calendar = dict(db.execute(
            "SELECT day::text, periods FROM closures WHERE day = ANY(%s::date[])",
            ([s["date"] for s in slots],),
        ).fetchall())
    return [{**s, "from": start, "to": end}
            for s in slots for start, end in free_parts(s, calendar.get(s["date"], []))]


def deadline(db, item, calendar=None):
    if (item["_owner"] <= 0 or item.get("outcome") or item.get("needsNewDates")
            or item["status"] == "cancelled" or (item.get("meeting") and not item.get("rescheduleOptions"))):
        return None
    slots = item.get("rescheduleOptions") or item["intervals"]
    # Do not request new dates while the student can still accept an offer.
    last = max((timestamp(s, "to") for s in free_windows(db, slots, calendar)), default=0)
    if item.get("proposal"):
        last = max(last, timestamp(item["proposal"], "from"))
    return last


def watch_dates(db, item, calendar=None):
    db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel IN ('watch','watch:init')", (item["id"],))
    due = deadline(db, item, calendar)
    if due is not None:
        db.execute("INSERT INTO link_outbox(request_id, channel, due) VALUES (%s, 'watch', %s)", (item["id"], due))


def digest(database, now):
    """Lease today's single summary. A restart during the workday can catch up."""
    if not bookable(now.date()) or not 10 <= now.hour < 18:
        return
    morning = now.replace(hour=10, minute=0, second=0, microsecond=0)
    cutoff = morning - timedelta(days=1)
    while not bookable(cutoff.date()):
        cutoff -= timedelta(days=1)
    with database.pool.connection() as db:
        claimed = db.execute(
            """UPDATE notice_digest SET due=%s
               WHERE id=1 AND completed IS DISTINCT FROM %s AND due<=%s
               AND NOT EXISTS (SELECT 1 FROM link_outbox WHERE channel='watch:init') RETURNING id""",
            (int(now.timestamp()) + 120, now.date(), int(now.timestamp())),
        ).fetchone()
        if not claimed:
            return
        total = overdue = 0
        moment = now.strftime("%Y-%m-%d%H:%M")
        calendar = dict(db.execute("SELECT day::text, periods FROM closures WHERE day>=%s", (now.date(),)))
        earliest = None
        with db.cursor(name="pending_reviews") as cursor:
            cursor.execute("""
                SELECT c.id, c.owner, c.payload FROM link_outbox q
                JOIN consultations c ON c.id=q.request_id
                WHERE q.channel='watch' AND q.due>%s
            """, (int(now.timestamp()),))
            for row in cursor:
                item = current_item(database.privacy.item(*row), moment)
                if item.get("proposal") or item.get("needsNewDates"):
                    continue
                total += 1
                since = item.get("_waitingSince") or item.get("_submittedAt")
                if since and since <= cutoff.timestamp():
                    overdue += 1
                for slot in item.get("rescheduleOptions") or item["intervals"]:
                    if (earliest is None or slot["date"] < earliest["date"]) and any(
                        slot["date"] + end > moment for _, end in free_parts(slot, calendar.get(slot["date"], []))
                    ):
                        earliest = slot
        if not overdue:
            db.execute("UPDATE notice_digest SET completed=%s WHERE id=1", (now.date(),))
            return
        text = (f"📋 Заявки ждут рассмотрения\nВсего в работе — {total}\n"
                f"Без ответа рабочий день и дольше — {overdue}")
        if earliest:
            text += "\n\n📅 Ближайшая предложенная дата\n" + day_label(earliest)
        return text


def finish_digest(database, now, delay=0):
    with database.pool.connection() as db:
        db.execute("UPDATE notice_digest SET completed=%s, due=%s WHERE id=1",
                   (None if delay else now.date(), int(now.timestamp()) + delay))

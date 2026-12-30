"""Pending student time windows and a single working-day inbox summary."""
from datetime import datetime, timedelta
from itertools import chain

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


def choices(item):
    return item.get("rescheduleOptions") or item["intervals"]


def on_days(db, privacy, days, covered=()):
    """Consultations with indexed days overlapping this batch, excluding rows already read."""
    if not days:
        return
    tokens = [privacy.token("day", day) for day in days]
    skip = [privacy.token("day", day) for day in covered]
    rows = db.execute("""
        SELECT id, owner, payload FROM consultations
        WHERE active AND days && %s::bytea[] AND NOT (days && %s::bytea[])
        ORDER BY id
    """, (tokens, skip))
    for row in rows:
        yield privacy.item(*row)


class Calendar:
    """One transaction-local snapshot. Never expose the source of a busy interval to students."""

    def __init__(self, db, privacy, slots, *, records=(), covered=(), moment=None):
        moment = moment or datetime.now(MOSCOW)
        now = moment.strftime("%Y-%m-%d%H:%M")
        self.earliest = (moment + timedelta(minutes=1)).strftime("%Y-%m-%d%H:%M")
        # Most expiry jobs run together at the end of the last window.
        # Avoid decrypting all requests on that day again for each expired row.
        days = {s["date"] for s in slots if s["date"] + s["to"] > now}
        self.closures = dict(db.execute(
            "SELECT day::text, periods FROM closures WHERE day = ANY(%s::date[])",
            (list(days),),
        ).fetchall()) if days else {}
        self.busy = {}
        self.pending_releases = set()
        # A pending request can have options on several days. Fold all related
        # days into one more lookup rather than decrypting the same rows per student.
        for raw in chain(records, on_days(db, privacy, days.difference(covered), covered)):
            item = current_item(raw, now)
            if item.get("outcome") or item["status"] == "cancelled":
                continue
            for key in ("meeting", "proposal"):
                slot = item.get(key)
                if slot and slot["date"] in days and slot["date"] + slot["to"] > now:
                    self.busy.setdefault(slot["date"], []).append((item["id"], slot))

    def windows(self, key, slots, *, future=False):
        for slot in slots:
            day = slot["date"]
            pauses = self.closures.get(day, [])
            if pauses is None:
                continue
            # A student requesting a move can keep the original appointment.
            blocked = pauses + [s for owner, s in self.busy.get(day, ()) if owner != key]
            for start, end in free_parts(slot, sorted(blocked, key=lambda s: s["from"])):
                if future:
                    if day + end <= self.earliest:
                        continue
                    start = max(day + start, self.earliest)[10:]
                yield {**slot, "from": start, "to": end}


def deadline(item, calendar):
    if (item["_owner"] <= 0 or item.get("outcome") or item.get("needsNewDates")
            or item["status"] == "cancelled"):
        return None
    # Wake at expiry even for an offer to move a confirmed meeting. This releases
    # the provisional reservation for other students, then re-arms our own watch.
    if item.get("proposal"):
        return timestamp(item["proposal"], "from")
    if item.get("meeting") and not item.get("rescheduleOptions"):
        return None
    return max((timestamp(s, "to") for s in calendar.windows(item["id"], choices(item))), default=0)


def watch_dates(db, item, calendar):
    if calendar is not None and item["id"] in calendar.pending_releases:
        # Keep the due release job even if a schedule change just removed the last window.
        return
    db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel IN ('watch','watch:init')", (item["id"],))
    due = deadline(item, calendar)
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
        pending = []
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
                since = item.get("_waitingSince") or item.get("_submittedAt")
                pending.append((item["id"], choices(item), since))
        calendar = Calendar(db, database.privacy, (s for _, slots, _ in pending for s in slots), moment=now)
        for key, slots, since in pending:
            first = next(calendar.windows(key, slots, future=True), None)
            if not first:
                continue
            total += 1
            if since and since <= cutoff.timestamp():
                overdue += 1
            if earliest is None or first["date"] < earliest["date"]:
                earliest = first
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

"""Schedule notices in the same transaction as the consultation change."""
import time
from datetime import datetime

from .models import MOSCOW
from .review import Calendar, choices, deadline, on_days, timestamp, watch_dates
from .workflow import current_item, same_slot


def preferences(db, privacy, user):
    owner = privacy.owner(user)
    row = db.execute("SELECT payload FROM student_profiles WHERE owner=%s", (owner,)).fetchone()
    if not row:
        return {"version": 0, "data": None, "updates": True, "reminders": True}
    return privacy.unpack(f"profile:{owner.hex()}", row[0])


def enqueue(db, item, channel, due=0):
    db.execute("INSERT INTO link_outbox(request_id, channel, due) VALUES (%s, %s, %s) ON CONFLICT (request_id, channel) DO NOTHING",
               (item["id"], channel, due))


def schedule_offer(db, item, profile):
    if not item.get("proposal") or not profile["updates"]:
        return
    expires = timestamp(item["proposal"], "from")
    now = time.time()
    if expires > now:
        enqueue(db, item, "update:expired", expires)
    if profile["reminders"] and expires - now > 24 * 3600:
        enqueue(db, item, "update:respond", expires - 24 * 3600)


def schedule(db, item, profile):
    db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel='reminder'", (item["id"],))
    if not profile["reminders"]:
        db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel='update:respond'", (item["id"],))
    if item["_owner"] > 0:
        schedule_offer(db, item, profile)
    slot = item.get("meeting")
    if item["_owner"] <= 0 or not profile["reminders"] or not slot or item.get("outcome"):
        return
    due = timestamp(slot, "from") - 3600
    if due > time.time():
        enqueue(db, item, "reminder", due)


def clear_updates(db, key):
    db.execute("DELETE FROM link_outbox WHERE request_id=%s AND (channel='update' OR channel LIKE 'update:%%')", (key,))


def pending_calendar(db, privacy, days, records, moment):
    """Cover all dates of affected requests, not just the day being changed."""
    now = moment.strftime("%Y-%m-%d%H:%M")
    pending = []
    expired = [r["id"] for r in records if r.get("proposal") and current_item(r, now) is not r]
    releases = {row[0] for row in db.execute(
        "SELECT request_id::text FROM link_outbox WHERE request_id = ANY(%s::uuid[]) AND channel='watch' AND due<=%s",
        (expired, int(moment.timestamp())),
    )} if expired else set()
    for raw in records:
        item = current_item(raw, now)
        if item.get("proposal") or item.get("outcome") or item["status"] == "cancelled":
            continue
        if item.get("meeting") and not item.get("rescheduleOptions"):
            continue
        if any(s["date"] in days for s in choices(item)):
            # A concurrent closure must not erase the old proposal until its
            # watch has released the reservation on every other affected date.
            pending.append(raw if item["id"] in releases else item)
    slots = (s for item in pending for s in choices(item))
    calendar = Calendar(db, privacy, slots, records=records, covered=days, moment=moment)
    calendar.pending_releases = releases
    return pending, calendar


def mark_dates(db, privacy, item, needed, *, send=False, elapsed=False, consultant=None):
    """Only notify on a transition. A recovered date invalidates queued requests for new dates."""
    if bool(item.get("needsNewDates")) == needed:
        return
    key = item["id"]
    if needed:
        item["needsNewDates"] = True
        clear_updates(db, key)
        db.execute("DELETE FROM link_outbox WHERE request_id=%s AND starts_with(channel,'staff:')", (key,))
        if send:
            enqueue(db, item, "update:elapsed" if elapsed else "update:closed")
        if elapsed and consultant:
            enqueue(db, item, "staff:elapsed")
    else:
        item.pop("needsNewDates")
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id=%s AND kind='dates'", (key,))
        db.execute("""DELETE FROM link_outbox WHERE request_id=%s
                      AND channel IN ('update:closed','update:elapsed','staff:elapsed')""", (key,))
    item["version"] += 1
    privacy.update(db, item)


def refresh_bookings(db, privacy, before, after, *, telegram, moment=None):
    """An appointment or an unconfirmed proposal can take or release a student's last window."""
    def reserved(item):
        return {(s["date"], s["from"], s["to"]) for key in ("meeting", "proposal") if (s := item.get(key))}

    moment = moment or datetime.now(MOSCOW)
    now = moment.strftime("%Y-%m-%d%H:%M")
    changed = {s for s in reserved(before) ^ reserved(after) if s[0] + s[2] > now}
    if not changed:
        return
    days = {day for day, _, _ in changed}
    records = list(on_days(db, privacy, days))
    pending, calendar = pending_calendar(db, privacy, days, records, moment)
    for item in pending:
        if item["id"] == after["id"]:
            continue
        slots = choices(item)
        if not any(s["date"] == day and s["from"] < end and start < s["to"]
                   for s in slots for day, start, end in changed):
            continue
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id=%s AND kind='options'", (item["id"],))
        needed = not any(calendar.windows(item["id"], slots, future=True))
        send = (needed and not item.get("needsNewDates") and telegram and item["_owner"] > 0
                and preferences(db, privacy, item["_owner"])["updates"])
        mark_dates(db, privacy, item, needed, send=send)
        if telegram and item["_owner"] > 0:
            watch_dates(db, item, calendar)


def check_dates(database, job, *, consultant):
    """Recheck under the same lock as bookings and schedule edits before expiring any options."""
    with database.calendar_write() as db:
        row = db.execute("""
            SELECT c.id, c.owner, c.payload FROM consultations c
            JOIN link_outbox q ON c.id=q.request_id
            WHERE q.id=%s AND q.leased_until=%s AND q.leased_until>%s
            FOR UPDATE OF q
        """, (job.id, job.lease, int(time.time()))).fetchone()
        if not row:
            return
        raw = database.privacy.item(*row)
        initialise = job.channel == "watch:init"
        db.execute("DELETE FROM link_outbox WHERE id=%s", (job.id,))
        moment = datetime.now(MOSCOW)
        item = current_item(raw, moment.strftime("%Y-%m-%d%H:%M"))
        if raw.get("proposal") and not item.get("proposal"):
            refresh_bookings(db, database.privacy, raw, item, telegram=True, moment=moment)
        slots = choices(item) if not item.get("proposal") else []
        calendar = Calendar(db, database.privacy, slots, moment=moment)
        due = deadline(item, calendar)
        if due is None:
            return
        if due > moment.timestamp():
            enqueue(db, item, "watch", due)
            if initialise:
                schedule_offer(db, item, preferences(db, database.privacy, item["_owner"]))
            return
        if initialise:
            return
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id=%s AND kind='options'", (item["id"],))
        send = preferences(db, database.privacy, item["_owner"])["updates"]
        mark_dates(db, database.privacy, item, True, send=send, elapsed=True, consultant=consultant)


def notify_change(db, privacy, before, item, action, by_staff, channels, consultant, *, calendar=None):
    if item["_owner"] <= 0 or "telegram" not in channels:
        return
    if action == "result" and before.get("outcome"):
        # A note or outcome correction must not drop or duplicate a queued closure.
        return
    if action in ("offer", "times") and all(
        item.get(field) == before.get(field) for field in ("status", "proposal", "intervals", "rescheduleOptions")
    ):
        return
    key = item["id"]
    profile = preferences(db, privacy, item["_owner"])
    if action != "link":
        if action == "times":
            item["_waitingSince"] = int(time.time())
        elif action == "offer":
            item["_waitingSince"] = timestamp(item["proposal"], "from")
        if action not in ("cancel", "result"):
            if calendar is None and action in ("create", "times"):
                calendar = Calendar(db, privacy, choices(item))
            watch_dates(db, item, calendar)
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id=%s AND kind IN ('proposal','dates','options')", (key,))
    if before.get("meeting") != item.get("meeting") or action == "result":
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id=%s AND kind='meeting'", (key,))
    if action in ("cancel", "result"):
        db.execute("DELETE FROM link_outbox WHERE request_id=%s", (key,))
        if action == "result":
            if profile["updates"] and (before.get("rescheduleOptions") or current_item(before).get("proposal")):
                enqueue(db, item, "update:move_closed")
            return
    if action != "link":
        clear_updates(db, key)
        db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel LIKE 'staff:%%'", (key,))

    slot = item.get("meeting")
    previous = before.get("meeting")
    kept = same_slot(previous, slot)
    if slot != previous:
        db.execute("""
            DELETE FROM link_outbox WHERE request_id=%s AND (
                channel IN ('telegram','email','missing_link','link_pending')
                OR starts_with(channel, 'telegram:') OR starts_with(channel, 'email:')
                OR starts_with(channel, 'delivery:')
            )
        """, (key,))
        if slot and slot["format"] == "online":
            if slot.get("location"):
                for channel in channels:
                    if action == "link" or kept:
                        channel += ":replace" if previous.get("location") else ":link"
                    elif previous:
                        channel += ":move"
                    enqueue(db, item, channel)
                db.execute("""DELETE FROM link_outbox WHERE request_id=%s AND channel IN
                              ('update:confirm','update:accept','update:move','update:kept','update')""", (key,))
            elif consultant:
                enqueue(db, item, "missing_link", timestamp(slot, "from") - 900)

    if action == "link":
        return
    if consultant and slot and action in ("offer", "times") and timestamp(slot, "to") > time.time():
        # A pending move keeps the original result reminder, even after earlier offers.
        enqueue(db, item, "outcome", timestamp(slot, "to"))
    if action == "offer":
        # A newer offer, reply, cancellation or change of dates clears both timers above.
        expires = timestamp(item["proposal"], "from")
        if consultant:
            enqueue(db, item, "staff:expired", expires)
        schedule_offer(db, item, profile)
    if action in ("accept", "confirm"):
        schedule(db, item, profile)
        if consultant:
            db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel IN ('staff_reminder','outcome')", (key,))
            due = timestamp(slot, "from") - 3600
            if due > time.time():
                enqueue(db, item, "staff_reminder", due)
            enqueue(db, item, "outcome", timestamp(slot, "to"))

    event = action
    if action == "times" and previous:
        event = "reschedule"
    elif action == "cancel" and not by_staff:
        event = "withdraw"
    elif action in ("accept", "confirm") and previous:
        event = "kept" if kept else "move"
    if consultant and not by_staff:
        enqueue(db, item, "staff:" + event)
    # A confirmed link already contains the appointment and serves as confirmation.
    linked = action in ("accept", "confirm") and slot != previous and slot["format"] == "online" and slot.get("location")
    if profile["updates"] and not linked:
        enqueue(db, item, "update:" + event)

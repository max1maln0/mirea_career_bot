"""Schedule notices in the same transaction as the consultation change."""
import time

from .review import deadline, timestamp, watch_dates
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
    if profile["reminders"] and expires - now >= 30 * 3600:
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
        item = database.privacy.item(*row)
        key = job.request_id
        initialise = job.channel == "watch:init"
        db.execute("DELETE FROM link_outbox WHERE id=%s", (job.id,))
        due = deadline(db, item)
        if due is None:
            return
        if due > time.time():
            enqueue(db, item, "watch", due)
            if initialise:
                schedule_offer(db, item, preferences(db, database.privacy, item["_owner"]))
            return
        if initialise:
            return
        item = current_item(item)
        item["version"] += 1
        item["needsNewDates"] = True
        database.privacy.update(db, item)
        db.execute("UPDATE notice_cards SET due=0 WHERE request_id=%s AND kind='options'", (key,))
        clear_updates(db, key)
        db.execute("DELETE FROM link_outbox WHERE request_id=%s AND starts_with(channel,'staff:')", (key,))
        if preferences(db, database.privacy, item["_owner"])["updates"]:
            enqueue(db, item, "update:elapsed")
        if consultant:
            enqueue(db, item, "staff:elapsed")


def notify_change(db, privacy, before, item, action, by_staff, channels, consultant):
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
            watch_dates(db, item)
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

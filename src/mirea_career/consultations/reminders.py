"""Schedule notices in the same transaction as the consultation change."""
import time
from datetime import datetime

from .models import MOSCOW


def preferences(db, privacy, user):
    owner = privacy.owner(user)
    row = db.execute("SELECT payload FROM student_profiles WHERE owner=%s", (owner,)).fetchone()
    if not row:
        return {"version": 0, "data": None, "updates": True, "reminders": True}
    return privacy.unpack(f"profile:{owner.hex()}", row[0])


def enqueue(db, item, channel, due=0):
    db.execute("INSERT INTO link_outbox(request_id, channel, due) VALUES (%s, %s, %s) ON CONFLICT (request_id, channel) DO NOTHING",
               (item["id"], channel, due))


def timestamp(slot, field):
    return int(datetime.fromisoformat(slot["date"] + "T" + slot[field]).replace(tzinfo=MOSCOW).timestamp())


def schedule(db, item, profile):
    db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel='reminder'", (item["id"],))
    if item["_owner"] > 0 and profile["updates"] and item.get("proposal"):
        expires = timestamp(item["proposal"], "from")
        if expires > time.time():
            enqueue(db, item, "update:expired", expires)
    slot = item.get("meeting")
    if item["_owner"] <= 0 or not profile["reminders"] or not slot or item.get("outcome"):
        return
    due = timestamp(slot, "from") - 3600
    if due > time.time():
        enqueue(db, item, "reminder", due)


def clear_updates(db, key):
    db.execute("DELETE FROM link_outbox WHERE request_id=%s AND (channel='update' OR channel LIKE 'update:%%')", (key,))


def notify_change(db, privacy, before, item, action, by_staff, channels, consultant):
    if item["_owner"] <= 0 or "telegram" not in channels:
        return
    if action in ("offer", "times") and all(
        item.get(field) == before.get(field) for field in ("status", "proposal", "intervals", "rescheduleOptions")
    ):
        return
    key = item["id"]
    profile = preferences(db, privacy, item["_owner"])
    if action in ("cancel", "result"):
        db.execute("DELETE FROM link_outbox WHERE request_id=%s", (key,))
        if action == "result":
            return
    if action != "link":
        clear_updates(db, key)
        db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel LIKE 'staff:%%'", (key,))

    slot = item.get("meeting")
    previous = before.get("meeting")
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
                    if previous:
                        channel += ":link" if action == "link" else ":move"
                    enqueue(db, item, channel)
                db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel IN ('update:confirm','update:accept','update:move','update')", (key,))
            elif consultant:
                enqueue(db, item, "missing_link", timestamp(slot, "from") - 900)

    if action == "link":
        return
    if action == "offer":
        # A newer offer, reply, cancellation or change of dates clears both timers above.
        expires = timestamp(item["proposal"], "from")
        if consultant:
            enqueue(db, item, "staff:expired", expires)
            if slot:
                # If the offer outlives the original meeting, the expiry notice
                # prompts for the result instead, even after an offline restart.
                db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel='outcome'", (key,))
                if expires < timestamp(slot, "to") and not item.get("rescheduleOptions"):
                    enqueue(db, item, "outcome", timestamp(slot, "to"))
        if profile["updates"]:
            enqueue(db, item, "update:expired", expires)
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
        event = "move"
    if consultant and not by_staff:
        enqueue(db, item, "staff:" + event)
    # A confirmed link already contains the appointment and serves as confirmation.
    linked = action in ("accept", "confirm") and slot != previous and slot["format"] == "online" and slot.get("location")
    if profile["updates"] and not linked:
        enqueue(db, item, "update:" + event)

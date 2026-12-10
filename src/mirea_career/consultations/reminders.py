import json
import time
from datetime import datetime

from .models import MOSCOW


def preferences(db, owner):
    row = db.execute("SELECT payload FROM student_profiles WHERE owner=?", (owner,)).fetchone()
    return json.loads(row[0]) if row else {"version": 0, "data": None, "updates": False, "reminders": False}


def schedule(db, item, profile):
    db.execute("DELETE FROM link_outbox WHERE request_id=? AND channel='reminder'", (item["id"],))
    slot = item.get("meeting")
    if not profile["reminders"] or not slot or item.get("outcome") or item["status"] == "cancelled":
        return
    start = datetime.fromisoformat(slot["date"] + "T" + slot["from"]).replace(tzinfo=MOSCOW)
    due = int(start.timestamp()) - 3600
    if due > time.time():
        db.execute("INSERT INTO link_outbox(request_id, channel, due) VALUES (?, 'reminder', ?)", (item["id"], due))

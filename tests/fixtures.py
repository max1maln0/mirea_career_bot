"""Synthetic client credentials and records. Never reads .env."""
import hashlib
import hmac
import json
import time
from datetime import date
from mirea_career.consultations.validation import next_bookable
from urllib.parse import urlencode
from uuid import uuid4

TOKEN = uuid4().hex
SLOT = {"date": str(next_bookable(date.today())), "from": "10:00", "to": "11:00"}
SECOND = {**SLOT, "date": str(next_bookable(date.fromisoformat(SLOT["date"])))}
MEETING = {**SLOT, "format": "online", "location": "https://example.org/meet"}


def signed(user, age=0):
    fields = {
        "auth_date": str(int(time.time()) - age),
        "user": json.dumps({"id": user, "first_name": "Test"}),
    }
    key = hmac.digest(b"WebAppData", TOKEN.encode(), hashlib.sha256)
    raw = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    fields["hash"] = hmac.digest(key, raw.encode(), hashlib.sha256).hex()
    return urlencode(fields)


def sample_request():
    return {
        "id": str(uuid4()), "consent": True,
        "fullName": "Test Student",
        "email": "student@example.org",
        "phone": "+79991234567",
        "institute": "ИИТ",
        "group": "ИКБО-12-23",
        "course": "1 курс",
        "direction": "09.03.03 Прикладная информатика",
        "topic": "Профориентация",
        "format": "online",
        "intervals": [SLOT, SECOND],
    }

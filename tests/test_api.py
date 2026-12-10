import hashlib
import hmac
import json
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.api.store import Store

TOKEN = uuid4().hex
SLOT = {"date": str(date.today() + timedelta(days=3)), "from": "10:00", "to": "11:00"}
MEETING = {**SLOT, "format": "online", "location": "https://example.org/meet"}


def signed(user, age=0):
    fields = {"auth_date": str(int(time.time()) - age),
              "user": json.dumps({"id": user, "first_name": "Test"})}
    key = hmac.digest(b"WebAppData", TOKEN.encode(), hashlib.sha256)
    raw = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    fields["hash"] = hmac.digest(key, raw.encode(), hashlib.sha256).hex()
    return urlencode(fields)


class ApiTests(AioHTTPTestCase):
    async def get_application(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.sqlite3"
        self.body = dict(id=str(uuid4()), fullName="Test Student", email="student@example.org",
                         phone="+70000000000", institute="Test", group="Test", course="1",
                         direction="Test", topic="Test", format="online", intervals=[SLOT])
        return app_for(Store(self.path), TOKEN, {9})

    async def call(self, body=None, *, user=1, staff=False, status=200, auth=None):
        params = {"staff": int(staff)}
        if body and "action" in body:
            params["id"] = self.body["id"]
        headers = {"X-Telegram-Init-Data": signed(user) if auth is None else auth, "X-Mini-App": "1"}
        response = await self.client.request("GET" if body is None else "POST", "/consultations",
                                             headers=headers, params=params, json=body)
        data = await response.json()
        self.assertEqual(response.status, status, data)
        return data

    async def test_permissions(self):
        for raw in ("", signed(1) + "x", signed(1, 4000), signed(1, -600)):
            await self.call(auth=raw, status=401)
        await self.call(self.body)
        await self.call(self.body)
        self.assertEqual(len(Store(self.path).list(1, False)), 1)
        self.assertEqual((await self.call(user=2))["items"], [])
        await self.call(staff=True, status=403)
        await self.call(dict(action="cancel", version=1), user=2, status=404)
        await self.call(dict(action="confirm", appointment=MEETING, version=1), status=403)
        self.assertEqual(len((await self.call(user=9, staff=True))["items"]), 1)

    async def test_reschedule(self):
        await self.call(self.body)
        await self.call(dict(action="confirm", version=1, appointment=MEETING), user=9, staff=True)
        later = {**SLOT, "from": "12:00", "to": "13:00"}
        await self.call(dict(action="times", version=2, intervals=[later]))
        other = {**MEETING, "from": "15:00", "to": "16:00"}
        await self.call(dict(action="confirm", version=3, appointment=other), user=9, staff=True, status=409)
        item = await self.call(dict(action="offer", version=3, appointment=other), user=9, staff=True)
        self.assertEqual(item["meeting"], MEETING)
        await self.call(dict(action="accept", version=3), status=409)
        item = await self.call(dict(action="accept", version=4))
        self.assertEqual(item["meeting"], other)
        self.assertNotIn("rescheduleOptions", item)
        await self.call(dict(action="cancel", version=5))
        await self.call(dict(action="times", version=6, intervals=[SLOT]), status=409)

    async def test_conflict(self):
        confirm = dict(action="confirm", version=1, appointment=MEETING)
        await self.call(self.body)
        await self.call(confirm, user=9, staff=True)
        self.body["id"] = str(uuid4())
        await self.call(self.body, user=2)
        await self.call(confirm, user=9, staff=True, status=409)

    async def test_validation(self):
        for slots in ([], [SLOT, SLOT], [{**SLOT, "date": "2020-01-01"}],
                      [{**SLOT, "from": "11:00"}], [{**SLOT, "date": "2030-02-31"}]):
            await self.call({**self.body, "intervals": slots}, status=422)
        await self.call({**self.body, "phone": "123"}, status=422)
        await self.call({**self.body, "status": "scheduled"}, status=422)
        await self.call(self.body)
        await self.call(dict(action="offer", version=1, appointment={**MEETING, "location": "javascript:x"}),
                        user=9, staff=True, status=422)

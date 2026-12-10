import base64
import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

from aiohttp.test_utils import AioHTTPTestCase
from PIL import Image

from mirea_career.api.server import app_for
from mirea_career.consultations.archive import MIME
from mirea_career.consultations.models import MOSCOW
from mirea_career.consultations.repository import ConsultationRepository
from tests.fixtures import MEETING, TOKEN, sample_request, signed


class DashboardTests(AioHTTPTestCase):
    async def get_application(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(tmp) / "test.sqlite3"
        return app_for(ConsultationRepository(self.path), TOKEN, {9})

    async def call(self, path, user, body=None, status=200):
        response = await self.client.request("POST" if body else "GET", path, json=body, headers={
            "X-Mini-App": "1", "X-Telegram-Init-Data": signed(user) if user else "",
        })
        self.assertEqual(response.status, status)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response

    async def test_publication(self):
        buf = BytesIO()
        Image.new("RGB", (400, 200)).save(buf, "PNG")
        event = dict(id=str(uuid4()), version=0, title="День карьеры", place="А-322", time="12:00",
                     date=str(datetime.now(MOSCOW).date() + timedelta(days=2)), description="Встреча с работодателями",
                     published=False, photo=base64.b64encode(buf.getvalue()).decode())
        path = "/events?id=" + event["id"]
        await self.call("/events", None, status=401)
        await self.call("/events", 1, event, 403)
        await self.call("/events", 9, {**event, "photo": "PHN2Zz4="}, 422)
        await self.call("/events", 9, {**event, "url": "javascript:x"}, 422)
        await self.call("/events", 9, {**event, "published": True, "date": "2001-01-01"}, 422)
        await self.call("/events", 9, event)
        self.assertEqual(await (await self.call("/events", 1)).json(), [])
        await self.call(path, 1, status=404)
        await self.call("/events", 9, event, 409)
        event.update(version=1, photo=None, published=True)
        await self.call("/events", 9, event)
        items = await (await self.call("/events", 1)).json()
        self.assertEqual(len(items), 1)
        self.assertNotIn("photo", items[0])
        self.assertTrue(items[0]["hasPhoto"])
        image = await self.call(path, 1)
        self.assertEqual(image.content_type, "image/webp")
        self.assertEqual(Image.open(BytesIO(await image.read())).size, (400, 200))
        await self.call("/events", 9, {**event, "version": 2, "published": False})
        await self.call(path, 1, status=404)
        self.assertEqual(await (await self.call("/events", 1)).json(), [])

    async def test_bot_delivery_uses_authenticated_staff_only(self):
        from aiohttp.test_utils import TestClient, TestServer

        with patch("mirea_career.api.server.enable_notifications"), patch("mirea_career.api.server.Bot") as bot:
            private = AsyncMock()
            bot.return_value.__aenter__.return_value = private
            app = app_for(ConsultationRepository(self.path), TOKEN, {9}, notify=True)
            async with TestClient(TestServer(app)) as client:
                response = await client.post("/archive?period=all", json={"chat_id": 1},
                    headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(9)})
                self.assertEqual(response.status, 200)
                private.send_document.assert_awaited_once()
                self.assertEqual(private.send_document.await_args.args[0], 9)
                self.assertTrue(private.send_document.await_args.kwargs["protect_content"])

    async def test_result_access_time_and_privacy(self):
        request = sample_request()
        await self.call("/consultations", 1, request)
        path = "/consultations?id=" + request["id"]
        await self.call(path, 9, {"action": "confirm", "appointment": MEETING, "version": 1})
        result = dict(action="result", version=2, outcome="conducted", note="private staff note")
        await self.call(path, 1, result, 403)
        await self.call(path, 9, result, 409)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE consultations SET payload=json_set(payload,'$.meeting.date','2024-01-15')""")
        await self.call(path, 1, dict(action="cancel", version=2), 409)
        summary = await (await self.call(path, 9, result)).json()
        self.assertEqual(summary["outcome"], "conducted")
        self.assertNotIn("private staff note", str(summary))
        self.assertNotIn("private staff note", await (await self.call("/consultations", 1)).text())
        self.assertEqual((await (await self.call(path, 9)).json())["staffNote"], result["note"])
        await self.call(path, 9, result, 409)
        await self.call(path, 9, dict(action="cancel", version=3, reason="Отмена"), 409)
        await self.call(path, 9, {**result, "version": 3, "outcome": "no_show"})

    async def test_archive(self):
        request = {**sample_request(), "comment": '=HYPERLINK("https://example.org")'}
        await self.call("/consultations", 1, request)
        await self.call("/consultations?id=" + request["id"], 9, {
            "action": "cancel", "version": 1, "reason": "Перенос",
        })
        legacy = {**sample_request(), "fullName": "Legacy Student", "status": "in_review", "version": 1}
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO consultations VALUES (?,?,?)", (legacy["id"], 3, json.dumps(legacy)))
        await self.call("/archive", None, status=401)
        await self.call("/archive", 1, status=403)
        await self.call("/archive", 1, {"chat_id": 9}, status=403)
        await self.call("/archive", 9, {"chat_id": 1}, status=403)
        await self.call("/archive?period=other", 9, status=400)
        year = str(datetime.now(MOSCOW).year)
        for period in ("all", "unknown", year):
            response = await self.call("/archive?period=" + period, 9)
            self.assertEqual(response.content_type, MIME)
            with ZipFile(BytesIO(await response.read())) as book:
                sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
                self.assertFalse(sheet.findall(".//{*}f"))
                values = book.read("xl/sharedStrings.xml").decode()
                self.assertEqual("Legacy Student" in values, period != year)
                self.assertEqual("Перенос" in values, period != "unknown")
                self.assertEqual("HYPERLINK" in values, period != "unknown")
                self.assertNotIn("_owner", values)

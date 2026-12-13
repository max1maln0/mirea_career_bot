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
from mirea_career.events import cover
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

    async def test_event_venues_and_legacy_edit(self):
        event = dict(id=str(uuid4()), version=0, title="Лекция", time="12:00",
                     date=str(datetime.now(MOSCOW).date() + timedelta(days=3)), description="О карьере",
                     published=True)
        for place in ("", "Случайный адрес", "А-322"):
            await self.call("/events", 9, dict(event, place=place), 422)
        for place in ("Проспект Вернадского, 78", "Проспект Вернадского, 86",
                      "Улица Малая Пироговская, 1", "Улица Стромынка, 20", "Онлайн"):
            await self.call("/events", 9, dict(event, place=place))
            event["version"] += 1
            items = await (await self.call("/events", 1)).json()
            self.assertEqual(items[0]["place"], place)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE events SET payload=json_set(payload,'$.place','Старый адрес')""")
        await self.call("/events", 9, dict(event, place="Другой адрес"), 422)
        await self.call("/events", 9, dict(event, place="Старый адрес", title="Обновлённая лекция"))
        event["version"] += 1
        await self.call("/events", 9, dict(event, place="Онлайн"))
        event["version"] += 1
        await self.call("/events", 9, dict(event, place="Старый адрес"), 422)

    def test_cover_size_orientation_and_metadata(self):
        for size, expected in [((2400, 1200), (1200, 600)), ((800, 1600), (600, 1200)), ((400, 300), (400, 300))]:
            buf = BytesIO()
            img = Image.new("RGBA", size, (30, 80, 170, 120))
            exif = Image.Exif()
            exif[270] = "private metadata"
            img.save(buf, format="PNG", exif=exif)
            with Image.open(BytesIO(cover(base64.b64encode(buf.getvalue()).decode()))) as result:
                self.assertEqual(result.format, "WEBP")
                self.assertEqual(result.size, expected)
                self.assertEqual(result.getpixel((0, 0))[3], 120)
                self.assertFalse(result.getexif())

    async def test_publication(self):
        buf = BytesIO()
        Image.new("RGB", (400, 200)).save(buf, "PNG")
        event = dict(id=str(uuid4()), version=0, title="День карьеры", place="Проспект Вернадского, 78", time="12:00",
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
        self.assertEqual((await (await self.call("/consultations", 9)).json())["items"], [])
        await self.call(path, 9, result, 409)
        await self.call(path, 9, dict(action="cancel", version=3, reason="Отмена"), 409)
        await self.call(path, 9, {**result, "version": 3, "outcome": "no_show"})

    async def test_paged_archive_keeps_totals_export_and_snapshot_consistent(self):
        requests = [dict(sample_request(), status="scheduled", version=3, _owner=i, _meeting=9,
                         meeting={**MEETING, "date": "2025-01-13"}, outcome="conducted")
                    for i in range(65)]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("INSERT INTO consultations VALUES (?,?,?)",
                           [(r["id"], r["_owner"], json.dumps(r)) for r in requests])
        body = dict(mode="preview", filters={}, offset=0)
        first = await (await self.call("/archive", 9, body)).json()
        self.assertEqual(len(first["items"]), 30)
        self.assertEqual(first["counts"]["conducted"], 65)
        await self.call("/archive", 9, dict(body, offset=30), 422)
        body["revision"] = first["revision"]
        keys = [r["id"] for r in first["items"]]
        for offset in (30, 60):
            page = await (await self.call("/archive", 9, dict(body, offset=offset))).json()
            keys.extend(r["id"] for r in page["items"])
            self.assertEqual(page["counts"], first["counts"])
        self.assertEqual(keys, [r["id"] for r in reversed(requests)])
        export = dict(mode="download", filters={}, revision=body["revision"], includeRegistry=True)
        with ZipFile(BytesIO(await (await self.call("/archive", 9, export)).read())) as book:
            text = book.read("xl/sharedStrings.xml").decode()
            for key in keys:
                self.assertIn(key, text)
        await self.call("/archive", 9, dict(export, offset=30), 422)
        await self.call("/consultations", 1, sample_request())
        await self.call("/archive", 9, dict(body, offset=30), 409)

    async def test_expired_proposal_restores_staff_action_without_erasing_booking(self):
        for booked in (False, True):
            request = sample_request()
            key = request["id"]
            path = "/consultations?id=" + key
            await self.call("/consultations", 1, request)
            version = 1
            if booked:
                await self.call(path, 9, dict(action="confirm", version=version, appointment=MEETING))
                version += 1
                await self.call(path, 9, dict(action="offer", version=version, appointment=MEETING), 409)
            alternative = {**MEETING, "from": "13:00", "to": "14:00"}
            await self.call(path, 9, dict(action="offer", version=version, appointment=alternative))
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("UPDATE consultations SET payload=json_set(payload,'$.proposal.date','2020-01-13') WHERE id=?", (key,))
            expected = "scheduled" if booked else "in_review"
            for user in (1, 9):
                inbox = await (await self.call("/consultations", user)).json()
                item = next(row for row in inbox["items"] if row["id"] == key)
                self.assertEqual(item["status"], expected)
                self.assertNotIn("proposal", item)
                self.assertEqual("meeting" in item, booked)
            await self.call(path, 1, dict(action="accept", version=version + 1), 409)
            report = await (await self.call("/archive", 9, dict(mode="preview", filters=dict(status=[expected])))).json()
            self.assertIn(key, [row["id"] for row in report["items"]])

    async def test_filtered_preview_and_workbook_share_one_selection(self):
        created = datetime(2025, 12, 31, 23, 59, tzinfo=MOSCOW)
        record = dict(sample_request(), status="scheduled", version=2, _submittedAt=created.timestamp(),
                      _note="private note", meeting={**MEETING, "date": "2026-01-12"}, outcome="conducted")
        with closing(sqlite3.connect(self.path)) as db, db:
            for state, institute in [("conducted", "ИИТ"), ("no_show", "ИИТ"), (None, "ИРИП")]:
                item = {**record, "id": str(uuid4()), "institute": institute, "outcome": state}
                db.execute("INSERT INTO consultations VALUES (?,?,?)", (item["id"], 1, json.dumps(item)))
        dates = dict(start="2026-01-01", end="2026-12-31")
        body = dict(mode="preview", filters=dates)
        await self.call("/archive", 1, body, 403)
        self.assertEqual((await (await self.call("/archive", 9, body)).json())["counts"]["total"], 0)
        dates.update(basis="meeting")
        preview = await (await self.call("/archive", 9, body)).json()
        self.assertEqual([preview["counts"][k] for k in ("total", "conducted", "no_show", "pending")], [3, 1, 1, 1])
        self.assertNotIn("private note", str(preview))
        self.assertNotIn(record["email"], str(preview))
        dates.update(start="2026-01-12", end="2026-01-12", search="икбо", course=["1 курс"],
                     status=["conducted", "scheduled"], institute=["ИИТ", "ИПТИП"],
                     topic=[record["topic"]], format=["online"])
        selected = await (await self.call("/archive", 9, body)).json()
        self.assertEqual(selected["counts"]["total"], 1)
        download = dict(body, mode="download", revision=selected["revision"])
        response = await self.call("/archive", 9, download)
        with ZipFile(BytesIO(await response.read())) as book:
            xml = ElementTree.fromstring(book.read("xl/workbook.xml"))
            self.assertEqual([node.get("name") for node in xml.findall(".//{*}sheet")],
                             ["Сводка", "Заявки", "По институтам", "По темам", "По месяцам"])
            strings = book.read("xl/sharedStrings.xml").decode()
            for sensitive in ("private note", MEETING["location"], "ИРИП"):
                self.assertNotIn(sensitive, strings)
            for i in range(1, 6):
                sheet = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{i}.xml"))
                self.assertFalse(sheet.findall(".//{*}f"))
                if i == 2:
                    self.assertEqual(len(sheet.findall(".//{*}row")), 5)
                if i > 2:
                    for col in ("B", "F"):
                        self.assertEqual(sheet.find(f".//{{*}}c[@r='{col}6']/{{*}}v").text, "1")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE consultations SET payload=json_set(payload,'$.version',3)""")
        await self.call("/archive", 9, download, 409)

    async def test_annual_report_includes_quiet_months(self):
        body = dict(mode="download", filters=dict(start="2024-01-01", end="2024-12-31"))
        response = await self.call("/archive", 9, body)
        with ZipFile(BytesIO(await response.read())) as book:
            sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet5.xml"))
            self.assertEqual(len(sheet.findall(".//{*}row")), 17)
            self.assertEqual(sheet.find(".//{*}c[@r='B17']/{*}v").text, "0")

    async def test_month_labels_are_plain_text_across_years(self):
        for basis, header, full in [("submitted", "Месяц подачи", True), ("meeting", "Месяц встречи", False)]:
            body = dict(mode="download", includeRegistry=full,
                        filters=dict(basis=basis, start="2025-12-01", end="2026-02-28"))
            response = await self.call("/archive", 9, body)
            with ZipFile(BytesIO(await response.read())) as book:
                strings = [s.findtext("{*}t") for s in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))]
                sheet = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{5 if full else 4}.xml"))
                for row, expected in enumerate([header, "Декабрь 2025", "Январь 2026", "Февраль 2026"], 4):
                    cell = sheet.find(f".//{{*}}c[@r='A{row}']")
                    self.assertEqual(cell.get("t"), "s")
                    self.assertEqual(strings[int(cell.findtext("{*}v"))], expected)

    async def test_statistics_omit_registry_and_personal_search(self):
        record = dict(sample_request(), fullName="Романова Мария Петровна", comment="Личный вопрос")
        await self.call("/consultations", 1, record)
        body = dict(mode="download", includeRegistry=False, filters={"search": "Романова"})
        response = await self.call("/archive", 9, body)
        self.assertIn("statistics", response.headers["Content-Disposition"])
        with ZipFile(BytesIO(await response.read())) as book:
            xml = ElementTree.fromstring(book.read("xl/workbook.xml"))
            self.assertEqual([node.get("name") for node in xml.findall(".//{*}sheet")],
                             ["Сводка", "По институтам", "По темам", "По месяцам"])
            strings = book.read("xl/sharedStrings.xml").decode()
            for value in ("Романова", record["phone"], record["email"], record["comment"], record["group"], record["id"]):
                self.assertNotIn(value, strings)
            sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            self.assertEqual(sheet.find(".//{*}c[@r='E13']/{*}v").text, "1")
        await self.call("/archive", 9, dict(body, includeRegistry="false"), 422)

    async def test_registry_layout(self):
        record = dict(sample_request(), fullName="Романова Мария Петровна")
        await self.call("/consultations", 1, record)
        response = await self.call("/archive", 9, dict(mode="download", includeRegistry=True, filters={}))
        self.assertIn("registry", response.headers["Content-Disposition"])
        with ZipFile(BytesIO(await response.read())) as book:
            styles = ElementTree.fromstring(book.read("xl/styles.xml"))
            self.assertFalse(styles.findall(".//{*}fgColor"))
            self.assertIn(record["fullName"], book.read("xl/sharedStrings.xml").decode())
            for i in range(1, 6):
                sheet = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{i}.xml"))
                self.assertIsNone(sheet.find(".//{*}tabColor"))
                self.assertEqual(sheet.find(".//{*}pageSetup").get("blackAndWhite"), "1")
                if i > 1:
                    self.assertIsNotNone(sheet.find(".//{*}autoFilter"))
                if i == 2:
                    self.assertEqual(sheet.find(".//{*}pane").get("topLeftCell"), "C5")
                    self.assertEqual([br.get("id") for br in sheet.findall(".//{*}colBreaks/{*}brk")], ["8", "13"])

    async def test_invalid_report_requests(self):
        for filters in [dict(start="2025-02-29", end="2025-03-15"),
                        dict(start="2026-01-02", end="2026-01-01"), dict(status=["bad"]),
                        dict(basis="other"), dict(search="x"*101), dict(chat_id=1)]:
            await self.call("/archive", 9, dict(mode="preview", filters=filters), 422)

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

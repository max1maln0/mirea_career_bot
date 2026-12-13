import asyncio
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.config import parse_staff_ids
from mirea_career.consultations.repository import ConsultationRepository
from tests.fixtures import MEETING, SECOND, SLOT, TOKEN, sample_request, signed


class LimitTests(TestCase):
    def test_bursts_are_isolated_and_expire(self):
        from mirea_career.api.limits import RequestLimit
        from mirea_career.consultations.errors import Problem

        limit = RequestLimit(2)
        with patch("mirea_career.api.limits.monotonic", side_effect=[0, 1, 2, 3, 60]):
            limit.check(1)
            limit.check(1)
            with self.assertRaises(Problem) as error:
                limit.check(1)
            self.assertEqual(error.exception.status, 429)
            limit.check(2)
            limit.check(1)


class ApiTests(AioHTTPTestCase):
    async def get_application(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.sqlite3"
        self.body = sample_request()
        return app_for(ConsultationRepository(self.path), TOKEN, {9})

    async def call(self, body=None, *, user=1, staff=False, status=200, auth=None):
        params = {"staff": int(staff)}
        if body and "action" in body:
            params["id"] = self.body["id"]
        headers = {"X-Telegram-Init-Data": signed(user) if auth is None else auth, "X-Mini-App": "1"}
        response = await self.client.request(
            "GET" if body is None else "POST",
            "/consultations",
            headers=headers,
            params=params,
            json=body,
        )
        data = await response.json()
        self.assertEqual(response.status, status, data)
        return data

    async def test_booking_rules(self):
        for consent in (False, 1, "true", None):
            await self.call({**self.body, "consent": consent}, status=422)
        await self.call({k: v for k, v in self.body.items() if k != "consent"}, status=422)
        for day in ("2030-01-01", "2030-01-12", "2030-01-13"):
            await self.call({**self.body, "intervals": [{**SLOT, "date": day}]}, status=422)
        item = await self.call({**self.body, "phone": "+7 (999) 123‑45‑67", "institute": "ИРИП", "direction": "11.03.01"})
        self.assertEqual(item["phone"], "+79991234567")
        self.assertNotIn("_consent", item)
        await self.call({"action": "offer", "version": 1, "appointment": {**MEETING, "date": "2030-05-09"}},
                        user=9, staff=True, status=422)
        await self.call({"action": "times", "version": 1, "intervals": [{**SLOT, "date": "2030-05-09"}]}, status=422)

    async def test_permissions(self):
        for raw in ("", signed(1) + "x", signed(1, 4000), signed(1, -600)):
            await self.call(auth=raw, status=401)
        await self.call(self.body)
        await self.call(self.body)
        self.assertEqual(len(ConsultationRepository(self.path).list(1, False)), 1)
        self.assertEqual((await self.call(user=2))["items"], [])
        await self.call(staff=True, status=403)
        await self.call({"action": "cancel", "version": 1}, user=2, status=404)
        await self.call({"action": "confirm", "appointment": MEETING, "version": 1}, status=403)
        self.assertEqual(len((await self.call(user=9, staff=True))["items"]), 1)

    async def test_staff_cancellation_and_late_link(self):
        await self.call(self.body)
        for reason in (None, "   ", "..."):
            await self.call({"action": "cancel", "version": 1, "reason": reason}, user=9, staff=True, status=422)
        await self.call({"action": "cancel", "version": 1, "reason": "Отмена"}, status=403)
        await self.call({"action": "times", "version": 1, "intervals": [SLOT]}, status=422)
        update = {"action": "link", "version": 2, "link": MEETING["location"]}
        await self.call({**update, "version": 1}, user=9, staff=True, status=409)
        await self.call({"action": "confirm", "version": 1, "appointment": {**SLOT, "format": "online"}},
                        user=9, staff=True)
        self.assertEqual((await self.call())["items"][0]["meeting"]["location"], "")
        await self.call(update, status=403)
        await self.call({**update, "link": "javascript:alert(1)"}, user=9, staff=True, status=422)
        result = await self.call(update, user=9, staff=True)
        self.assertNotIn("location", result["meeting"])
        self.assertEqual((await self.call())["items"][0]["meeting"], MEETING)
        reason = "Пожалуйста, выберите другую дату."
        await self.call({"action": "cancel", "version": 3, "reason": reason}, user=9, staff=True)
        cancelled = (await self.call())["items"][0]
        self.assertEqual(cancelled["cancellationReason"], reason)
        self.assertNotIn("meeting", cancelled)
        summary = (await self.call(user=9, staff=True))["items"][0]
        self.assertEqual(summary["cancelledMeeting"], {**SLOT, "format": "online"})
        self.assertNotIn("cancelledMeeting", cancelled)
        await self.call({**update, "version": 4}, user=9, staff=True, status=409)

    async def test_reschedule(self):
        await self.call(self.body)
        await self.call({"action": "confirm", "version": 1, "appointment": MEETING}, user=9, staff=True)
        later = {**SLOT, "from": "12:00", "to": "13:00"}
        await self.call({"action": "times", "version": 2, "intervals": [later, SECOND]})
        other = {**MEETING, "from": "15:00", "to": "16:00"}
        await self.call(
            {"action": "confirm", "version": 3, "appointment": other}, user=9, staff=True, status=409
        )
        item = await self.call(
            {"action": "offer", "version": 3, "appointment": other}, user=9, staff=True
        )
        self.assertNotIn("location", item["meeting"])
        self.assertEqual((await self.call())["items"][0]["meeting"], MEETING)
        await self.call({"action": "accept", "version": 3}, status=409)
        item = await self.call({"action": "accept", "version": 4})
        self.assertEqual(item["meeting"], other)
        self.assertNotIn("rescheduleOptions", item)
        await self.call({"action": "cancel", "version": 5})
        await self.call({"action": "times", "version": 6, "intervals": [SLOT, SECOND]}, status=409)

    async def test_conflict(self):
        confirm = {"action": "confirm", "version": 1, "appointment": MEETING}
        await self.call(self.body)
        await self.call(confirm, user=9, staff=True)
        self.body["id"] = str(uuid4())
        await self.call(self.body, user=2)
        await self.call(confirm, user=9, staff=True, status=409)

    async def test_validation(self):
        for slots in (
            [],
            [SLOT],
            [SLOT, {**SLOT, "from": "14:00", "to": "15:00"}],
            [SLOT, SLOT, SECOND],
            [{**SLOT, "date": "2020-01-01"}],
            [{**SLOT, "from": "11:00"}],
            [{**SLOT, "date": "2030-02-31"}],
        ):
            await self.call({**self.body, "intervals": slots}, status=422)
        await self.call({**self.body, "phone": "123"}, status=422)
        await self.call({**self.body, "status": "scheduled"}, status=422)
        await self.call(self.body)
        await self.call(
            {"action": "offer", "version": 1, "appointment": {**MEETING, "location": "javascript:x"}},
            user=9,
            staff=True,
            status=422,
        )

    async def test_invalid_student_fields(self):
        bad = {
            "fullName": [" ", "12345", "Иван", "Алексей 123", "Иванов -"],
            "phone": ["+70000000000", "123", "abcdef", "+8 999 111 22 33", "((9991234567"],
            "email": ["a@b", "..@example.org", "a@domain..ru", "a@-test.ru", "a@b@c.ru"],
            "institute": ["", "левый институт", "ИПТИП", "ИРИ"],
            "course": ["0 курс", "42"],
            "direction": ["*", "12.23", "123456", "09.03.03 <script>"],
            "group": ["42", "группа", "ИКБО-12", "XX--00"],
            "topic": ["", "фальшивый пункт"],
            "format": ["", "hybrid"],
            "comment": ["a" * 1001],
        }
        for key, values in bad.items():
            for value in values:
                with self.subTest(field=key, value=value):
                    result = await self.call({**self.body, key: value}, status=422)
                    self.assertIn(key, result["fields"])
        result = await self.call({**self.body, "topic": "Другое"}, status=422)
        self.assertIn("comment", result["fields"])
        self.assertEqual((await self.call())["items"], [])

    async def test_direction_matches_institute_and_course(self):
        for fields in ({"institute": "ИРИП"}, {"course": "Магистратура, 1 курс"},
                       {"direction": "09.03.03 Радиотехника"}, {"direction": "Радиотехника"}):
            error = await self.call({**self.body, **fields}, status=422)
            self.assertIn("direction", error["fields"])
        for i, (course, code) in enumerate([("Магистратура, 1 курс", "09.04.03"),
                                            ("Аспирантура", "1.2.1"), ("4 курс", "Старая программа")]):
            item = await self.call({**self.body, "id": str(uuid4()), "course": course, "direction": code}, user=i+1)
            self.assertTrue(item["direction"].startswith(code))

    async def test_valid_student_data(self):
        for index, direction in enumerate(("09.03.03", "Прикладная информатика")):
            result = await self.call({
                **self.body, "id": str(uuid4()), "topic": "Другое", "comment": "Смена профессии",
                "fullName": "  Иванова-Петрова   Анна  ", "phone": "8 (999) 123-45-67",
                "email": "student+test@edu.mirea.ru", "group": "икбо-12-23", "direction": direction,
            }, user=index + 1)
            self.assertEqual(result["phone"], "+79991234567")
            self.assertEqual(result["group"], "ИКБО-12-23")
            self.assertEqual(result["fullName"], "Иванова-Петрова Анна")
            self.assertEqual(result["direction"], "09.03.03 Прикладная информатика")

    async def test_malformed_http(self):
        headers = {"X-Mini-App": "1", "X-Telegram-Init-Data": signed(1)}
        for content_type, body, status in [
            ("text/plain", b"{}", 415),
            ("application/json; charset=bogus", b"{}", 415),
            ("application/json", b"\xff", 400),
            ("application/json", b"{" * 4000, 400),
            ("application/json", b"x" * 40000, 413),
        ]:
            response = await self.client.post(
                "/consultations", data=body, headers={**headers, "Content-Type": content_type}
            )
            self.assertEqual(response.status, status)
            self.assertIn("error", await response.json())
        for bad in [{"Host": "example.org"}, {"Origin": "https://example.org"}, {"X-Mini-App": ""}]:
            response = await self.client.get("/consultations", headers={**headers, **bad})
            self.assertEqual(response.status, 403)
        await self.call(auth=signed(1) + "&user=abc", status=401)

    async def test_meeting_links(self):
        await self.call(self.body)
        for link in (
            "https://a:bad/x",
            "https://:pwd@example.org",
            "https://examp\nle.org",
            "https://example.org\\meet",
            "http://example.org",
            "javascript:alert(1)",
            "https://127.0.0.1:8010/",
            "https://[::1]/",
            "https://2130706433/",
            "https://example.localhost/",
            "https://169.254.169.254/",
        ):
            await self.call(
                {"action": "confirm", "version": 1, "appointment": {**MEETING, "location": link}},
                user=9,
                staff=True,
                status=422,
            )

    async def test_ambiguous_requests_and_controls(self):
        headers = {"X-Mini-App": "1", "X-Telegram-Init-Data": signed(1), "Content-Type": "application/json"}
        valid = json.dumps(self.body)
        for data in ('{"consent":false,' + valid[1:], valid.replace('"10:00"', '"10:00","from":"11:00"'),
                     '{"invalid":NaN}'):
            resp = await self.client.post("/consultations", headers=headers, data=data)
            self.assertEqual(resp.status, 400)
            self.assertEqual(resp.headers["Cache-Control"], "no-store")
        for value in ("abc\u202etxt", "text\u0000hidden"):
            await self.call({**self.body, "comment": value}, status=422)
        for query in ("id=", "id=' OR 1=1 --", "id={0}&id={0}".format(self.body["id"])):
            resp = await self.client.post("/consultations?" + query, headers=headers, data=valid)
            self.assertEqual(resp.status, 400)
        resp = await self.client.post("/consultations", headers={**headers, "Content-Encoding": "gzip"}, data=valid)
        self.assertEqual(resp.status, 415)
        self.assertEqual((await self.call())["items"], [])

    async def test_injection_strings_remain_data(self):
        text = """'); DROP TABLE consultations; -- <img src=x onerror=alert(1)>"""
        await self.call({**self.body, "comment": text})
        self.assertEqual((await self.call())["items"][0]["comment"], text)
        self.assertEqual((await self.call(user=2))["items"], [])
        self.assertNotIn("comment", (await self.call(user=9, staff=True))["items"][0])

    async def test_concurrent_booking(self):
        ids = [str(uuid4()), str(uuid4())]
        for user, key in enumerate(ids, start=1):
            await self.call({**self.body, "id": key}, user=user)

        async def book(key):
            response = await self.client.post(
                "/consultations",
                params={"staff": 1, "id": key},
                headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(9)},
                json={"action": "confirm", "version": 1, "appointment": MEETING},
            )
            await response.read()
            return response.status

        self.assertEqual(sorted(await asyncio.gather(*(book(key) for key in ids))), [200, 409])

    async def test_limit_and_retry(self):
        await self.call(self.body)
        for _ in range(9):
            await self.call({**self.body, "id": str(uuid4())})
        await self.call(self.body)
        await self.call({**self.body, "id": str(uuid4())}, status=429)
        await self.call({**self.body, "id": str(uuid4())}, user=2)
        self.assertEqual(len((await self.call())["items"]), 10)

    async def test_roles_and_private_fields(self):
        item = await self.call(self.body)
        self.assertFalse(any(key.startswith("_") for key in item))
        await self.call({"action": "accept", "version": 1}, user=9, staff=True, status=403)
        await self.call({"action": "accept", "version": 1}, status=409)
        await self.call({"action": "cancel", "version": 1, "appointment": MEETING}, status=422)
        await self.call({"action": "times", "version": 1, "intervals": [SLOT] * 4}, status=422)
        await self.call({"action": "offer", "version": 1, "appointment": MEETING}, user=9, staff=True)
        await self.call({"action": "accept", "version": 2}, user=2, status=404)
        self.assertEqual((await self.call(user=2))["items"], [])
        self.assertNotIn("_proposal", (await self.call())["items"][0])

    async def test_staff_refresh_is_private_and_invalidated(self):
        async def refresh(revision, user=9):
            response = await self.client.get("/consultations", params={"revision": revision},
                headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(user)})
            self.assertEqual(response.status, 200)
            return await response.json()

        initial = await self.call(user=9, staff=True)
        rev = initial["revision"]
        self.assertTrue((await refresh(rev))["unchanged"])
        await self.call(self.body)
        created = await refresh(rev)
        self.assertEqual(len(created["items"]), 1)
        self.assertNotEqual(created["revision"], rev)
        private = await refresh(created["revision"], 2)
        self.assertEqual(private["items"], [])
        self.assertNotIn("revision", private)
        await self.call({"action": "confirm", "version": 1, "appointment": MEETING}, user=9, staff=True)
        changed = await refresh(created["revision"])
        self.assertEqual(changed["items"][0]["status"], "scheduled")
        self.assertNotIn("items", await refresh(changed["revision"]))

    async def test_minimal_staff_inbox(self):
        await self.call({**self.body, "comment": "private notes"})
        summary = (await self.call(user=9, staff=True))["items"][0]
        for key in ("email", "phone", "comment", "course", "institute", "direction"):
            self.assertNotIn(key, summary)
        for user, staff, status in [(1, 1, 403), (2, 0, 403), (9, 1, 200)]:
            response = await self.client.get(
                "/consultations", params={"staff": staff, "id": self.body["id"]},
                headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(user)},
            )
            self.assertEqual(response.status, status)
            if status == 200:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual((await response.json())["comment"], "private notes")

    async def test_exclusive_signed_roles(self):
        for user, role in [(1, "student"), (9, "staff")]:
            response = await self.client.get(
                "/consultations", headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(user)}
            )
            self.assertEqual((await response.json())["role"], role)
        await self.call(user=9, staff=False, status=403)
        await self.call(self.body, user=9, staff=True, status=403)
        await self.call(self.body, user=9, staff=False, status=403)
        await self.call({**self.body, "role": "staff"}, status=422)
        await self.call(auth=signed(1).replace("%3A+1", "%3A+9"), staff=True, status=401)
        await self.call(auth=signed(0), status=401)
        response = await self.client.get(
            "/consultations?staff=0&staff=1",
            headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(1)},
        )
        self.assertEqual(response.status, 403)

    def test_staff_settings(self):
        self.assertEqual(parse_staff_ids(""), set())
        self.assertEqual(parse_staff_ids("9, 12,9"), {9, 12})
        for bad in ["@name", "-1", "0", "2e4", "1.5"]:
            with self.assertRaises(ValueError):
                parse_staff_ids(bad)
        with self.assertRaises(ValueError):
            app_for(ConsultationRepository(self.path), TOKEN, {9}, demo_staff=True)
        with self.assertRaises(ValueError):
            app_for(ConsultationRepository(self.path), TOKEN, {9}, demo=True)


class DemoTests(AioHTTPTestCase):
    staff = False

    async def get_application(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return app_for(ConsultationRepository(Path(directory.name) / "demo.sqlite3"), "", set(), demo=True, demo_staff=self.staff)

    async def test_cannot_switch_by_url(self):
        headers = {"X-Mini-App": "1", "X-Telegram-Init-Data": signed(9)}
        response = await self.client.get("/consultations", headers=headers)
        self.assertEqual((await response.json())["role"], "staff" if self.staff else "student")
        response = await self.client.get("/consultations?staff=" + str(int(not self.staff)), headers=headers)
        self.assertEqual(response.status, 403)


class StaffDemoTests(DemoTests):
    staff = True

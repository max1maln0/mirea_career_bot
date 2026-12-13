import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.notifications import deliver_one
from tests.fixtures import MEETING, TOKEN, sample_request, signed


class CabinetTests(AioHTTPTestCase):
    async def get_application(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.db"
        self.store = ConsultationRepository(self.path)
        self.store.channels = ("telegram",)
        return app_for(self.store, TOKEN, {9})

    async def call(self, path, user, body=None, status=200):
        response = await self.client.request("POST" if body is not None else "GET", path, json=body,
            headers={"X-Mini-App": "1", "X-Telegram-Init-Data": signed(user) if user else ""})
        payload = await response.json()
        self.assertEqual(response.status, status, payload)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return payload

    async def test_profile_is_private_and_does_not_rewrite_requests(self):
        request = sample_request()
        await self.call("/consultations", 1, request)
        data = {key: request[key] for key in ("fullName", "phone", "email", "course", "direction", "institute", "group")}
        data.update(email="changed@example.org", phone="+7 (999) 555-22-11")
        edit = dict(data=data, version=0, consent=True)
        await self.call("/profile", 9, edit, 403)
        await self.call("/profile", 1, {**edit, "owner": 2}, 422)
        await self.call("/profile", 1, {**edit, "consent": False}, 422)
        invalid = await self.call("/profile", 1, {**edit, "data": {**data, "phone": "123", "email": "abc"}}, 422)
        self.assertEqual(set(invalid["fields"]), {"phone", "email"})
        mismatch = await self.call("/profile", 1, {**edit, "data": {**data, "institute": "ИКБ"}}, 422)
        self.assertIn("direction", mismatch["fields"])
        data["group"] = "икбо ‑ 12–23"
        saved = await self.call("/profile", 1, edit)
        await self.call("/profile", 1, edit, 409)
        self.assertEqual(saved["data"]["phone"], "+79995552211")
        self.assertEqual(saved["data"]["group"], "ИКБО-12-23")
        inbox = await self.call("/consultations", 1)
        self.assertNotIn("firstName", inbox)
        self.assertEqual(inbox["profile"], saved)
        self.assertEqual(inbox["items"][0]["email"], request["email"])
        new_student = await self.call("/consultations", 2)
        self.assertNotIn("firstName", new_student)
        self.assertIsNone(new_student["profile"]["data"])
        self.assertNotIn("profile", await self.call("/consultations", 9))

    async def test_vacancies_are_private_and_versioned(self):
        draft = dict(id=str(uuid4()), version=0, title="Разработчик", company="Компания",
                     description="Условия работы", kind="job", mode="remote")
        await self.call("/vacancies", None, status=401)
        await self.call("/vacancies", 1, draft, 403)
        for fields in ({"published": True}, {"url": "javascript:alert(1)"}, {"title": "   "}):
            await self.call("/vacancies", 9, {**draft, **fields}, 422)
        saved = await self.call("/vacancies", 9, draft)
        await self.call("/vacancies", 1, status=403)
        await self.call("/vacancies", 9, draft, 409)
        saved = await self.call("/vacancies", 9, {**saved, "title": "Стажёр", "archived": True})
        self.assertEqual(await self.call("/vacancies", 9), [saved])
        restored = await self.call("/vacancies", 9, {**saved, "archived": False})
        self.assertFalse(restored["archived"])

    async def test_opt_in_reminders_and_status_delivery(self):
        request = sample_request()
        await self.call("/consultations", 1, request)
        path = "/consultations?id=" + request["id"]
        await self.call("/profile", 1, dict(version=0, updates=True, reminders=True))
        await self.call(path, 9, dict(version=1, action="confirm", appointment={**MEETING, "location": ""}))
        bot = AsyncMock()
        self.assertTrue(await deliver_one(self.path, bot, None))
        self.assertEqual(bot.send_message.await_args.args[0], 1)
        self.assertIn("назначена", bot.send_message.await_args.args[1])
        self.assertFalse(await deliver_one(self.path, bot, None))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE link_outbox SET due=0 WHERE channel='reminder'")
        self.assertTrue(await deliver_one(self.path, bot, None))
        self.assertIn(MEETING["from"], bot.send_message.await_args.args[1])
        await self.call(path, 9, dict(version=2, action="cancel", reason="Перенос"))
        await self.call("/profile", 1, dict(version=1, updates=False, reminders=False))
        self.assertFalse(await deliver_one(self.path, bot, None))

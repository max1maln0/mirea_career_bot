import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from mirea_career.consultations.models import Change, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.notifications import deliver_one
from tests.fixtures import MEETING, SECOND, SLOT, sample_request


class NoticeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.store = ConsultationRepository(Path(tmp) / "notices.db")
        self.store.channels = ("telegram",)
        self.store.consultant = 9
        self.request = Request.model_validate(sample_request())
        self.item = self.store.create(5, self.request)
        self.bot = AsyncMock()

    def change(self, action, **data):
        staff = action not in ("accept", "times", "withdraw")
        payload = Change(version=self.item["version"], action="cancel" if action == "withdraw" else action, **data)
        self.item = self.store.change(9 if staff else 5, staff, self.item["id"], payload)

    async def drain(self):
        self.bot.send_message.reset_mock()
        while await deliver_one(self.store.path, self.bot, None, self.store.consultant, "https://example.org"):
            self.assertLess(self.bot.send_message.await_count, 15)
        result = []
        for call in self.bot.send_message.await_args_list:
            recipient, text = call.args
            route = "/staff/requests/" if recipient == 9 else "/consultations/"
            button = call.kwargs["reply_markup"].inline_keyboard[0][0]
            self.assertEqual(button.web_app.url, "https://example.org" + route + self.item["id"])
            self.assertNotIn(self.request.email, text)
            result.append((recipient, text))
        return result

    def due(self, channel):
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute("UPDATE link_outbox SET due=0 WHERE channel=?", (channel,))

    async def test_roles_and_current_status(self):
        self.store.create(5, self.request)
        messages = dict(await self.drain())
        self.assertIn("принята", messages[5])
        self.assertIn("Новая заявка", messages[9])
        self.change("offer", appointment=MEETING)
        [(who, text)] = await self.drain()
        self.assertEqual(who, 5)
        self.assertNotIn(MEETING["location"], text)
        self.change("offer", appointment=MEETING)
        self.assertFalse(await self.drain())
        self.change("accept")
        messages = await self.drain()
        self.assertEqual(len(messages), 2)
        self.assertIn("подтвердил", dict(messages)[9])
        self.assertIn(MEETING["location"], dict(messages)[5])
        self.change("times", intervals=[SECOND, SLOT])
        self.assertIn("запросил перенос", dict(await self.drain())[9])
        self.change("confirm", appointment={**SECOND, "format": "online"})
        self.assertIn("перенесена", dict(await self.drain())[5])
        for channel in ("reminder", "staff_reminder", "missing_link"):
            self.due(channel)
        messages = await self.drain()
        self.assertCountEqual([who for who, _ in messages], [5, 9, 9])
        self.assertTrue(all(datetime.fromisoformat(SECOND["date"]).strftime("%d.%m.%Y") in t for _, t in messages))
        self.change("withdraw")
        self.assertIn("Студент отменил", dict(await self.drain())[9])
        self.due("outcome")
        self.assertFalse(await self.drain())

    async def test_superseded_jobs_and_reason(self):
        self.change("confirm", appointment=MEETING)
        self.change("cancel", reason="Занятие перенесено")
        [(who, text)] = await self.drain()
        self.assertEqual(who, 5)
        self.assertIn("Занятие перенесено", text)
        self.assertNotIn(MEETING["location"], text)

    async def test_late_link_and_outcome(self):
        self.change("confirm", appointment={**SLOT, "format": "online"})
        self.change("link", link=MEETING["location"])
        self.due("missing_link")
        [(who, text)] = await self.drain()
        self.assertEqual(who, 5)
        self.assertIn(MEETING["location"], text)
        self.due("outcome")
        with patch("mirea_career.consultations.notices.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(SLOT["date"] + "T11:01")
            self.assertIn("Укажите итог", dict(await self.drain())[9])

    async def test_reschedule_replaces_pending_link_and_timers(self):
        self.change("confirm", appointment=MEETING)
        self.change("times", intervals=[SECOND, SLOT])
        self.change("confirm", appointment={**MEETING, **SECOND, "location": "https://example.org/new"})
        [(who, text)] = await self.drain()
        self.assertEqual(who, 5)
        self.assertIn("перенесена", text)
        self.assertIn("https://example.org/new", text)
        self.assertNotIn(MEETING["location"], text)
        self.change("cancel", reason="Отмена")
        self.assertIn("Отмена", dict(await self.drain())[5])

    async def test_malformed_record_does_not_stop_delivery(self):
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute("UPDATE consultations SET payload='{}' WHERE id=?", (self.item["id"],))
        self.item = self.store.create(5, Request.model_validate(sample_request()))
        with self.assertLogs("mirea_career.notifications"):
            messages = await self.drain()
        self.assertCountEqual([who for who, _ in messages], [5, 9])

    async def test_blocked_chat_is_not_retried(self):
        self.bot.send_message.side_effect = TelegramForbiddenError(method=SendMessage(chat_id=9, text="x"), message="blocked")
        with self.assertLogs("mirea_career.notifications"):
            await self.drain()
        self.due("staff:create")
        self.due("update:create")
        self.assertFalse(await self.drain())

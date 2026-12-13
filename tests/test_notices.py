import asyncio
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage
from aiohttp import web

from mirea_career.cabinet import Cabinet, ProfileEdit
from mirea_career.consultations.models import MOSCOW, Change, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.notifications import deliver_one, enable_notifications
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

    def timers(self):
        with closing(sqlite3.connect(self.store.path)) as db:
            return dict(db.execute("SELECT channel, due FROM link_outbox WHERE request_id=?", (self.item["id"],)))

    async def at_start(self, slot):
        moment = datetime.fromisoformat(slot["date"] + "T" + slot["from"]).replace(tzinfo=MOSCOW)
        with patch("mirea_career.consultations.notices.datetime", wraps=datetime) as clock, \
                patch("mirea_career.notifications.time.time", return_value=moment.timestamp()):
            clock.now.return_value = moment
            return await self.drain()

    async def test_offer_expires_for_both_roles_even_after_restart(self):
        self.change("offer", appointment=MEETING)
        [(who, body)] = await self.drain()
        self.assertIn("до её начала", body)
        self.assertEqual(who, 5)
        self.store = ConsultationRepository(self.store.path)
        self.store.consultant = 9
        messages = dict(await self.at_start(SLOT))
        self.assertIn("рассмотрении", messages[5])
        self.assertIn("Предложите другое время", messages[9])
        self.assertNotIn(MEETING["location"], str(messages))
        self.assertFalse(await self.at_start(SLOT))

    async def test_expired_move_keeps_booking_and_original_reminders(self):
        self.change("confirm", appointment={**MEETING, **SECOND})
        await self.drain()
        timers = self.timers()
        self.change("offer", appointment={**MEETING, "location": "https://example.org/unconfirmed"})
        [(who, body)] = await self.drain()
        self.assertIn("прежняя запись", body)
        messages = await self.at_start(SLOT)
        self.assertCountEqual([who for who, _ in messages], [5, 9])
        for _, body in messages:
            self.assertIn("Прежняя запись", body)
            self.assertIn(datetime.fromisoformat(SECOND["date"]).strftime("%d.%m.%Y"), body)
            self.assertNotIn("unconfirmed", body)
        self.assertEqual(self.timers(), timers)

    async def test_offer_replacement_opt_out_and_accept_clear_expiration(self):
        self.change("offer", appointment=MEETING)
        self.change("offer", appointment={**MEETING, **SECOND})
        Cabinet(self.store.path).update(5, ProfileEdit(version=0, updates=False, reminders=True))
        self.assertEqual(set(self.timers()), {"staff:expired"})
        self.assertFalse(await self.at_start(SLOT))
        Cabinet(self.store.path).update(5, ProfileEdit(version=1, updates=True, reminders=True))
        self.assertEqual(set(self.timers()), {"staff:expired", "update:expired"})
        self.change("accept")
        self.assertNotIn("staff:expired", self.timers())
        self.assertNotIn("update:expired", self.timers())
        self.assertIn(MEETING["location"], dict(await self.drain())[5])

    async def test_expired_later_offer_prompts_for_result_once_after_downtime(self):
        self.change("confirm", appointment=MEETING)
        self.change("offer", appointment={**MEETING, **SECOND})
        await self.drain()
        messages = await self.at_start(SECOND)
        staff = [text for who, text in messages if who == 9]
        self.assertEqual(len(staff), 1)
        self.assertIn("Укажите итог", staff[0])

    async def test_worker_sends_confirmed_link_while_tunnel_reconnects(self):
        self.change("confirm", appointment=MEETING)
        app = web.Application()
        idle = asyncio.Event()

        async def deliver(*args):
            sent = await deliver_one(*args)
            if not sent:
                idle.set()
            return sent

        with (patch("mirea_career.notifications.Bot") as bot,
              patch("mirea_career.notifications.Mail.load", return_value=None),
              patch("mirea_career.notifications.deliver_one", deliver)):
            bot.return_value.__aenter__.return_value = self.bot
            enable_notifications(app, self.store, "test", app_url=lambda: None)
            runner = web.AppRunner(app)
            await runner.setup()
            try:
                await asyncio.wait_for(idle.wait(), timeout=3)
                self.bot.send_message.assert_awaited_once()
                call = self.bot.send_message.await_args
                self.assertIn(MEETING["location"], call.args[1])
                self.assertIsNone(call.kwargs["reply_markup"])
            finally:
                await runner.cleanup()

    async def test_reminder_uses_latest_confirmed_link(self):
        self.change("confirm", appointment=MEETING)
        self.change("link", link="https://example.org/latest")
        await self.drain()
        self.due("reminder")
        self.due("staff_reminder")
        messages = dict(await self.drain())
        self.assertIn("https://example.org/latest", messages[5])
        self.assertNotIn("https://", messages[9])
        self.assertNotIn(MEETING["location"], messages[5])

    async def test_student_only_worker_preserves_staff_jobs(self):
        self.assertTrue(await deliver_one(self.store.path, self.bot, None))
        self.assertEqual(self.bot.send_message.await_args.args[0], 5)
        self.assertFalse(await deliver_one(self.store.path, self.bot, None))
        [(who, body)] = await self.drain()
        self.assertEqual(who, 9)
        self.assertIn(self.request.topic, body)
        self.assertEqual(body.count("(МСК)"), 2)
        self.assertNotIn(self.request.fullName, body)
        self.assertNotIn(self.request.phone, body)

    async def test_retry_after_extended_outage_superseded_by_cancellation(self):
        self.change("offer", appointment=MEETING)
        self.bot.send_message.side_effect = TimeoutError()
        with self.assertLogs("mirea_career.notifications"):
            for _ in range(6):
                self.due("update:offer")
                self.assertTrue(await deliver_one(self.store.path, self.bot, None, 9))
        self.assertIn("update:offer", self.timers())
        self.change("cancel", reason="Встреча отменена")
        self.assertEqual(set(self.timers()), {"update:cancel"})
        self.bot.send_message.side_effect = None
        [(who, body)] = await self.drain()
        self.assertEqual(who, 5)
        self.assertIn("Встреча отменена", body)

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

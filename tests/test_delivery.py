import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.notifications import Mail, deliver_one
from tests.fixtures import MEETING, SLOT, sample_request


class DeliveryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.store = ConsultationRepository(Path(tmp) / "test.db")
        self.store.channels = ("telegram", "email")
        self.data = sample_request()
        self.key = self.data["id"]
        # These tests isolate mandatory links with optional student notices disabled.
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute("""INSERT INTO student_profiles VALUES (5, '{"updates":false,"reminders":false}')""")
        self.store.create(5, Request.model_validate(self.data))
        self.bot = AsyncMock()
        self.mail = Mock()

    def change(self, action, version, **values):
        staff = action != "accept"
        return self.store.change(9 if staff else 5, staff, self.key, Change(action=action, version=version, **values))

    async def deliver(self):
        return await deliver_one(self.store.path, self.bot, self.mail)

    async def test_only_confirmed_and_current_link_is_sent(self):
        self.change("offer", 1, appointment=MEETING)
        self.assertFalse(await self.deliver())
        self.change("accept", 2)
        link = "https://example.org/new"
        self.change("link", 3, link=link)
        await self.deliver()
        await self.deliver()
        self.assertFalse(await self.deliver())
        self.bot.send_message.assert_awaited_once()
        recipient, body = self.bot.send_message.await_args.args
        self.assertEqual(recipient, 5)
        self.assertIn(link, body)
        self.assertNotIn(MEETING["location"], body)
        self.mail.send.assert_called_once_with(self.data["email"], body)
        self.change("link", 4, link=link)
        self.assertFalse(await self.deliver())

    async def test_cancel_discards_queue(self):
        self.change("confirm", 1, appointment=MEETING)
        self.change("cancel", 2, reason="Консультант заболел")
        self.assertFalse(await self.deliver())

    async def test_link_during_meeting_until_end(self):
        self.change("confirm", 1, appointment={**SLOT, "format": "online"})
        self.assertFalse(await self.deliver())
        with patch("mirea_career.consultations.workflow.datetime") as clock:
            clock.now.return_value = datetime.fromisoformat(SLOT["date"] + "T10:59")
            self.change("link", 2, link=MEETING["location"])
            clock.now.return_value = datetime.fromisoformat(SLOT["date"] + "T11:00")
            with self.assertRaises(Problem):
                self.change("link", 3, link="https://example.org/late")
        self.assertTrue(await self.deliver())

    async def test_failed_channel_does_not_block_other(self):
        self.change("confirm", 1, appointment=MEETING)
        self.bot.send_message.side_effect = TimeoutError()
        with self.assertLogs("mirea_career.notifications"):
            await self.deliver()
        self.assertTrue(await self.deliver())
        self.mail.send.assert_called_once()
        self.assertFalse(await self.deliver())
        with patch("mirea_career.notifications.time.time", return_value=9999999999):
            self.bot.send_message.side_effect = None
            self.assertTrue(await self.deliver())
        self.assertEqual(self.bot.send_message.await_count, 2)
        self.mail.send.assert_called_once()

    def test_mail_envelope(self):
        with patch("mirea_career.notifications.smtplib.SMTP_SSL") as smtp:
            mail = Mail("smtp.example.org", 465, "career@example.org", "test", "dummy")
            mail.send(self.data["email"], MEETING["location"])
            message = smtp.return_value.send_message.call_args.args[0]
            self.assertEqual(message["To"], self.data["email"])
            self.assertIn(MEETING["location"], message.get_content())

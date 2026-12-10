import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiogram.types import CallbackQuery, Message, User

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.bot.keyboards import SHOW_ABOUT
from mirea_career.config import Settings
from pilot import PilotLink, add_example, child_environment
from tests.fixtures import TOKEN, signed


class PilotTests(AioHTTPTestCase):
    async def get_application(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        repo = ConsultationRepository(Path(folder) / "pilot.sqlite3")
        add_example(repo)
        add_example(repo)
        return app_for(repo, TOKEN, {9}, pilot=True)

    async def test_pilot_keeps_telegram_permissions(self):
        headers = {"X-Mini-App": "1"}
        response = await self.client.get("/consultations", headers=headers)
        self.assertEqual(response.status, 401)
        for user, expected in [(1, 0), (9, 1)]:
            headers["X-Telegram-Init-Data"] = signed(user)
            response = await self.client.get("/consultations", headers=headers)
            data = await response.json()
            self.assertTrue(data["pilot"])
            self.assertFalse(data["demo"])
            self.assertEqual(len(data["items"]), expected)

    async def test_rotation_updates_latest_private_menu_without_sending_messages(self):
        link = PilotLink(Settings(TOKEN, None, frozenset({9})))
        link.url = "https://old.example.org"
        bot = AsyncMock()
        data = {"bot": bot}
        for chat, key in [(1, 10), (1, 11), (9, 12), (2, 13)]:
            message = Message(message_id=key, date=1, chat={"id": chat, "type": "private"})
            await link(AsyncMock(return_value=message), message, data)
        about = CallbackQuery(id="test", chat_instance="test", message=message, data=SHOW_ABOUT,
                              from_user=User(id=2, is_bot=False, first_name="Test"))
        await link(AsyncMock(), about, data)
        link.url = "https://new.example.org"
        link.changed.set()
        worker = asyncio.create_task(link.refresh_menus())
        try:
            async with asyncio.timeout(2):
                while bot.edit_message_reply_markup.await_count < 2:
                    await asyncio.sleep(0.01)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        edits = [call.kwargs for call in bot.edit_message_reply_markup.await_args_list]
        self.assertEqual([(e["chat_id"], e["message_id"]) for e in edits], [(1, 11), (9, 12)])
        buttons = [e["reply_markup"].inline_keyboard[0][0] for e in edits]
        self.assertEqual([b.web_app.url for b in buttons], [link.url, link.url])
        self.assertIn("Записаться", buttons[0].text)
        self.assertIn("Кабинет сотрудника", buttons[1].text)
        bot.send_message.assert_not_awaited()

    def test_secret_stays_in_python(self):
        with patch.dict("os.environ", {"BOT_TOKEN": TOKEN, "STAFF_TELEGRAM_IDS": "9"}):
            self.assertNotIn("BOT_TOKEN", child_environment())
            self.assertNotIn("STAFF_TELEGRAM_IDS", child_environment())

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from aiogram.types import CallbackQuery, Message, User

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.bot.keyboards import SHOW_ABOUT
from mirea_career.config import Settings
from pilot import PilotLink, add_example, check_tunnel, child_environment, wait_ready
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
        self.assertIn("Открыть кабинет", buttons[0].text)
        self.assertIn("Кабинет сотрудника", buttons[1].text)
        bot.send_message.assert_not_awaited()

    async def test_pilot_startup_retries_slow_page_and_requires_app_and_api(self):
        page = AsyncMock()
        page.__aenter__.return_value = Mock(status=200, text=AsyncMock(return_value="telegram-web-app.js"))
        wrong = AsyncMock()
        wrong.__aenter__.return_value = Mock(status=401, content_type="text/html")
        ready = AsyncMock()
        ready.__aenter__.return_value = Mock(status=401, content_type="application/json")
        with patch("pilot.ClientSession") as session, patch("pilot.asyncio.sleep", new_callable=AsyncMock):
            get = session.return_value.__aenter__.return_value.get = Mock()
            get.side_effect = [TimeoutError(), page, wrong, page, ready]
            await wait_ready("https://test.example.org", Mock(returncode=None), 3)
            self.assertEqual(get.call_count, 5)
            self.assertEqual(session.call_args.kwargs["timeout"].total, 15)

    async def test_slow_tunnel_survives_transient_timeouts(self):
        process = Mock(returncode=None)
        changes = asyncio.Queue()
        success = AsyncMock()
        success.__aenter__.return_value = Mock(status=401, content_type="application/json")
        with patch("pilot.ClientSession") as session, patch("pilot.asyncio.sleep", new_callable=AsyncMock):
            get = session.return_value.__aenter__.return_value.get = Mock()
            get.side_effect = [TimeoutError(), TimeoutError(), success]
            await check_tunnel("https://test.example.org", process, changes)
            self.assertEqual(get.call_count, 3)
            get.side_effect = TimeoutError()
            with self.assertRaises(RuntimeError):
                await check_tunnel("https://test.example.org", process, changes)
            changes.put_nowait(None)
            await check_tunnel("https://test.example.org", process, changes)
            self.assertEqual(get.call_count, 6)

    def test_secret_stays_in_python(self):
        with patch.dict("os.environ", {"BOT_TOKEN": TOKEN, "STAFF_TELEGRAM_IDS": "9"}):
            self.assertNotIn("BOT_TOKEN", child_environment())
            self.assertNotIn("STAFF_TELEGRAM_IDS", child_environment())

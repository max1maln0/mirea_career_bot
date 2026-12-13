import unittest
from unittest.mock import AsyncMock, Mock, patch

from aiogram.types import Message

from mirea_career.bot.handlers.start import router, show_about, show_main, start
from mirea_career.bot.keyboards import SHOW_ABOUT, SHOW_MAIN
from mirea_career.bot.texts import ABOUT, GREETING, STAFF_GREETING, STUDENT_GREETING
from mirea_career.config import Settings


class BotTests(unittest.IsolatedAsyncioTestCase):
    def config(self, url):
        with (
            patch("mirea_career.config.load_dotenv"),
            patch("mirea_career.config.validate_token"),
            patch("mirea_career.config.getenv", side_effect=["dummy-token", url, "9"]),
        ):
            settings = Settings.load()
        self.assertNotIn("dummy-token", repr(settings))
        return settings

    def test_invalid_addresses(self):
        for url in ("http://example.org", "https://user@example.org", "https://host:bad", "https:///"):
            with self.assertRaises(ValueError):
                self.config(url)

    async def test_start_without_app(self):
        message = AsyncMock()
        await start(message, self.config(""))
        message.answer.assert_awaited_once()
        call = message.answer.await_args
        self.assertEqual(call.args[0], GREETING)
        rows = call.kwargs["reply_markup"].inline_keyboard
        self.assertEqual(rows[0][0].callback_data, SHOW_ABOUT)
        self.assertTrue(all(not button.web_app for row in rows for button in row))

    async def test_button_by_role(self):
        settings = self.config("https://example.org/app")
        for user, expected in [(9, "Кабинет сотрудника"), (1, "Открыть кабинет")]:
            message = AsyncMock()
            message.chat.id = user
            await start(message, settings)
            self.assertEqual(message.answer.await_args.args[0], STAFF_GREETING if user == 9 else STUDENT_GREETING)
            rows = message.answer.await_args.kwargs["reply_markup"].inline_keyboard
            self.assertIn(expected, rows[0][0].text)

    async def test_commands_open_private_menu(self):
        settings = self.config("https://example.org/app")
        for command in ("/start", "/menu", "/help"):
            for kind in ("private", "group"):
                message = Message(message_id=12, date=1, text=command, chat={"id": 9, "type": kind})
                with patch.object(Message, "answer", new_callable=AsyncMock) as answer:
                    await router.propagate_event("message", message, bot=Mock(), settings=settings)
                    if kind == "private":
                        answer.assert_awaited_once()
                        self.assertEqual(answer.await_args.args[0], STAFF_GREETING)
                    else:
                        answer.assert_not_awaited()

    async def test_navigation_with_app(self):
        settings = self.config("https://example.org/app")
        message = Mock(spec=Message)
        message.edit_text = AsyncMock()
        callback = Mock(message=message, answer=AsyncMock())
        await show_about(callback)
        call = message.edit_text.await_args
        self.assertEqual(call.args[0], ABOUT)
        self.assertEqual(call.kwargs["reply_markup"].inline_keyboard[-1][0].callback_data, SHOW_MAIN)
        callback.from_user.id = 1
        await show_main(callback, settings)
        call = message.edit_text.await_args
        self.assertEqual(call.args[0], STUDENT_GREETING)
        self.assertEqual(call.kwargs["reply_markup"].inline_keyboard[0][0].web_app.url, settings.mini_app_url)
        self.assertEqual(callback.answer.await_count, 2)

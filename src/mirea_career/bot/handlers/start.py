from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandStart
from aiogram.types import Message

from mirea_career.bot.keyboards import mini_app_keyboard
from mirea_career.config import Settings

router = Router(name="start")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start(message: Message, settings: Settings) -> None:
    await message.answer(
        "Привет! Это Центр карьеры РТУ МИРЭА.\n\n"
        "Открой приложение, чтобы перейти к карьерным консультациям.",
        reply_markup=mini_app_keyboard(settings.mini_app_url),
    )

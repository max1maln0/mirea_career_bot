"""Shared guards for the bot's personal menus and résumé builder."""
import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message


async def own_chat(message: Message) -> bool:
    return bool(message.chat.type == "private" and message.from_user
                and not message.from_user.is_bot and message.chat.id == message.from_user.id)


async def own_button(callback: CallbackQuery) -> bool:
    message = callback.message
    return bool(isinstance(message, Message) and message.chat.type == "private"
                and message.chat.id == callback.from_user.id and not callback.from_user.is_bot
                and message.from_user and message.from_user.id == callback.bot.id)


async def acknowledge(callback: CallbackQuery):
    try:
        await callback.answer()
    except TelegramAPIError:
        # Telegram may expire a callback while the user is offline.
        logging.getLogger(__name__).debug("Callback could not be acknowledged")

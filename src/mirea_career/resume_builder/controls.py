"""Best-effort removal of superseded keyboards. The database token remains authoritative."""

import asyncio
import logging
from collections import OrderedDict
from typing import NamedTuple

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message


class _Card(NamedTuple):
    keyboard: int
    preview: int | None
    temporary: bool = False


# Only bot-sent message IDs, never images, file IDs or résumé data.
_latest: OrderedDict[tuple[int, int], _Card] = OrderedDict()


async def handle_with_controls(message, builder, event, *args, on_generate=None):
    # Recover the bot's own message IDs on the existing session read. A cold
    # /start must not fetch a second session or lock an empty account.
    key = message.bot.id, message.chat.id
    recovered = []
    result = await asyncio.to_thread(
        builder.handle, key[1], event, *args, recover=recovered.append, on_generate=on_generate,
    )
    if recovered and key not in _latest:
        bot_id, keyboard, preview = recovered[0]
        if bot_id == key[0]:
            _track(key, _Card(keyboard, preview))
    return result


def _track(key, card):
    _latest[key] = card
    if len(_latest) > 4096:
        _latest.popitem(last=False)


async def remember_preview(message, sent, builder, token, portrait_id):
    if not isinstance(sent, Message) or not token:
        return
    preview = sent.message_id if sent.photo else portrait_id
    key = message.bot.id, message.chat.id
    if not preview or _latest.get(key) == _Card(sent.message_id, preview):
        return
    try:
        await asyncio.to_thread(builder.remember_preview, key[1], token, key[0], sent.message_id, preview)
    except Exception as exc:  # noqa: BLE001 - delivery succeeded, keep the in-memory fallback
        logging.getLogger(__name__).warning("Could not persist preview IDs (%s)", type(exc).__name__)


def is_latest(message: Message) -> bool:
    card = _latest.get((message.bot.id, message.chat.id))
    return card is not None and card.keyboard == message.message_id


async def delete_bot_message(message: Message, message_id: int) -> bool:
    try:
        await message.bot.delete_message(chat_id=message.chat.id, message_id=message_id)
        return True
    except TelegramAPIError:
        # Telegram may have expired or already removed the message.
        return False


async def replace_controls(
    message, sent=None, *, callback=False, stale=False, gallery=False, replace_menu=False, portrait_id=None,
    temporary=False,
):
    chat_id = message.chat.id
    bot = message.bot
    key = bot.id, chat_id
    card = _latest.get(key)
    previous = message.message_id if callback else (card.keyboard if card else None)
    retired_preview = None
    if stale:
        # A late tap may refer to a previous revision of the very same message.
        if not card or previous == card.keyboard:
            return
    else:
        _latest.pop(key, None)
        current = None
        if isinstance(sent, Message):
            # Gallery cards carry their own buttons. Review portraits precede a text card.
            current = _Card(sent.message_id, sent.message_id if sent.photo else portrait_id, temporary)
            _track(key, current)
        if card and card.preview and (not current or card.preview != current.preview):
            retired_preview = card.preview
            if retired_preview != previous:
                await delete_bot_message(message, retired_preview)
        if current and previous == current.keyboard:
            return
    if not previous:
        return
    # Older greetings were shareable. Only retire our own menu after a successful replacement.
    old_menu = replace_menu and isinstance(sent, Message) and message.from_user and message.from_user.id == bot.id
    if old_menu and not message.has_protected_content:
        old_menu = message.reply_markup and any(
            button.callback_data == "cv:open" for row in message.reply_markup.inline_keyboard for button in row
        )
    old_prompt = not stale and card and card.temporary and previous == card.keyboard and (
        isinstance(sent, Message) or not callback
    )
    retire_message = old_prompt or previous == retired_preview or (callback and ((gallery and message.photo) or old_menu))
    if retire_message and await delete_bot_message(message, previous):
        return
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=previous, reply_markup=None)
    except TelegramAPIError:
        # Deleted/expired messages are harmless. Never retry a successful transition.
        pass

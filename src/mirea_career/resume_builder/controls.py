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
    parts: tuple[int, ...] = ()
    menu: bool = False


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
        bot_id, keyboard, preview, *parts = recovered[0]
        if bot_id == key[0]:
            _track(key, _Card(keyboard, preview, True, tuple(parts)))
    return result


def _track(key, card):
    _latest[key] = card
    if len(_latest) > 4096:
        _latest.popitem(last=False)


async def remember_preview(message, sent, builder, token, portrait_id, parts=()):
    if not isinstance(sent, Message) or not token:
        return
    preview = sent.message_id if sent.photo else portrait_id
    key = message.bot.id, message.chat.id
    if sent.photo and _latest.get(key) == _Card(sent.message_id, preview, True, tuple(parts)):
        return
    try:
        await asyncio.to_thread(builder.remember_preview, key[1], token, key[0], sent.message_id, preview, *parts)
    except Exception as exc:  # noqa: BLE001 - delivery succeeded, keep the in-memory fallback
        logging.getLogger(__name__).warning("Could not persist preview IDs (%s)", type(exc).__name__)


def is_latest(message: Message) -> bool:
    card = _latest.get((message.bot.id, message.chat.id))
    return card is not None and card.keyboard == message.message_id


def can_edit(message: Message) -> bool:
    """A tap on an older menu should open the new screen at the end of the chat."""
    card = _latest.get((message.bot.id, message.chat.id))
    return not card or card.keyboard == message.message_id


def current_menu(message: Message) -> bool:
    card = _latest.get((message.bot.id, message.chat.id))
    return bool(card and card.menu and card.keyboard == message.message_id)


def remember_notice(message: Message, sent: Message) -> None:
    """Keep the original inline keyboard active while showing a reply keyboard."""
    key = message.bot.id, message.chat.id
    if not isinstance(sent, Message) or not sent.from_user or sent.from_user.id != key[0] or sent.chat.id != key[1]:
        return
    card = _latest.get(key)
    if not card:
        # A keyboard can outlive a worker restart. Never adopt an incoming user message.
        original = message.message_id if message.from_user and message.from_user.id == key[0] else sent.message_id
        card = _Card(original, None, True)
    _track(key, card._replace(parts=(*card.parts, sent.message_id)))


def has_phone_prompt(message: Message) -> bool:
    card = _latest.get((message.bot.id, message.chat.id))
    return bool(card and card.keyboard == message.message_id and card.parts)


async def delete_bot_message(message: Message, message_id: int) -> bool:
    try:
        await message.bot.delete_message(chat_id=message.chat.id, message_id=message_id)
        return True
    except TelegramAPIError:
        # Telegram may have expired or already removed the message.
        return False


async def delete_bot_messages(message: Message, ids: set[int]) -> bool:
    if not ids:
        return True
    if len(ids) == 1:
        return await delete_bot_message(message, next(iter(ids)))
    try:
        # One Telegram call for a portrait, a long questionnaire and its keyboard.
        await message.bot.delete_messages(chat_id=message.chat.id, message_ids=sorted(ids))
        return True
    except TelegramAPIError:
        return False


async def replace_controls(
    message, sent=None, *, callback=False, stale=False, gallery=False, replace_menu=False, portrait_id=None,
    temporary=False, parts=(), menu=False,
):
    chat_id = message.chat.id
    bot = message.bot
    key = bot.id, chat_id
    card = _latest.get(key)
    previous = message.message_id if callback and message.from_user and message.from_user.id == bot.id else None
    remove = set()
    unmark = set()
    if stale:
        # A late tap may refer to a previous revision of the very same message.
        if not card or not previous or previous == card.keyboard:
            return
        unmark.add(previous)
    else:
        _latest.pop(key, None)
        if card:
            unmark.add(card.keyboard)
            remove.update(card.parts)
            if card.preview:
                remove.add(card.preview)
            if card.temporary:
                remove.add(card.keyboard)
        if previous:
            unmark.add(previous)
            # Only the bot's own menu or preview is disposable. Letter text and
            # delivered PDF/Word files are independent of these service messages.
            keep_text = card and previous == card.keyboard and not card.temporary
            if isinstance(sent, Message) and not keep_text and (replace_menu or (gallery and message.photo)):
                remove.add(previous)
        if isinstance(sent, Message) and sent.from_user and sent.from_user.id == bot.id and sent.chat.id == chat_id:
            current = _Card(sent.message_id, sent.message_id if sent.photo else portrait_id, temporary, tuple(parts), menu)
            _track(key, current)
            remove.difference_update((current.keyboard, current.preview, *current.parts))
            unmark.discard(current.keyboard)
    if await delete_bot_messages(message, remove):
        unmark.difference_update(remove)
    for previous_id in unmark:
        try:
            await bot.edit_message_reply_markup(chat_id=chat_id, message_id=previous_id, reply_markup=None)
        except TelegramAPIError:
            # Deleted/expired messages are harmless. Never retry a successful transition.
            pass

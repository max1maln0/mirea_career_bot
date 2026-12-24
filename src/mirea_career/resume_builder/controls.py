"""Best-effort removal of superseded keyboards. The database token remains authoritative."""

from collections import OrderedDict
from typing import NamedTuple

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message


class _Card(NamedTuple):
    keyboard: int
    preview: int | None


# Only bot-sent message IDs, never images, file IDs or résumé data.
_latest: OrderedDict[tuple[int, int], _Card] = OrderedDict()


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
            current = _Card(sent.message_id, sent.message_id if sent.photo else portrait_id)
            _latest[key] = current
            if len(_latest) > 4096:
                _latest.popitem(last=False)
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
    retire_message = previous == retired_preview or (callback and ((gallery and message.photo) or old_menu))
    if retire_message and await delete_bot_message(message, previous):
        return
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=previous, reply_markup=None)
    except TelegramAPIError:
        # Deleted/expired messages are harmless. Never retry a successful transition.
        pass

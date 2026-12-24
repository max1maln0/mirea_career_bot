"""Best-effort removal of superseded keyboards. The database token remains authoritative."""

from collections import OrderedDict

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

# Remember only IDs, never messages, text, file IDs or callback payloads.
_latest: OrderedDict[tuple[int, int], int] = OrderedDict()


def is_latest(message: Message) -> bool:
    return _latest.get((message.bot.id, message.chat.id)) == message.message_id


async def replace_controls(message, sent=None, *, callback=False, stale=False, gallery=False, replace_menu=False):
    chat_id = message.chat.id
    bot = message.bot
    key = bot.id, chat_id
    previous = message.message_id if callback else _latest.get(key)
    if stale:
        # A late tap may refer to a previous revision of the very same message.
        if key not in _latest or previous == _latest[key]:
            return
    else:
        _latest.pop(key, None)
        if isinstance(sent, Message):
            _latest[key] = sent.message_id
            if len(_latest) > 4096:
                _latest.popitem(last=False)
    if not previous or previous == _latest.get(key):
        return
    # Older greetings were shareable. Only retire our own menu after a successful replacement.
    old_menu = replace_menu and isinstance(sent, Message) and message.from_user and message.from_user.id == bot.id
    if old_menu and not message.has_protected_content:
        old_menu = message.reply_markup and any(
            button.callback_data == "cv:open" for row in message.reply_markup.inline_keyboard for button in row
        )
    if callback and ((gallery and message.photo) or old_menu):
        try:
            await message.delete()
            return
        except TelegramAPIError:
            pass
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=previous, reply_markup=None)
    except TelegramAPIError:
        # Deleted/expired messages are harmless. Never retry a successful transition.
        pass

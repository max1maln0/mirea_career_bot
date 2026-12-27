"""Private Telegram adapter for the same letters service used by Mini App."""

import asyncio
import logging
import secrets
from urllib.parse import urljoin
from weakref import WeakValueDictionary

from aiogram import BaseMiddleware, F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
    MessageEntity,
    WebAppInfo,
)
from pydantic import ValidationError

from mirea_career.bot.handlers.start import main_menu, pause_resume
from mirea_career.bot.keyboards import SHOW_ABOUT, SHOW_LETTERS, SHOW_MAIN
from mirea_career.bot.letter_dialog import Card, LetterDialog
from mirea_career.bot.private import acknowledge, own_button, own_chat
from mirea_career.consultations.errors import Problem
from mirea_career.consultations.validation import OPTIONS
from mirea_career.limits import RequestLimit
from mirea_career.resume_builder.controls import delete_bot_message, replace_controls

router = Router(name="letters")
router.message.filter(own_chat)
router.callback_query.filter(own_button)
requests = RequestLimit(60)
logger = logging.getLogger(__name__)


async def pause(letters, user, state):
    if not state or not state.pop("token", None):
        return
    state.pop("actions", None)
    state.pop("question", None)
    await letters.set_session(user, state if state.get("draft") or state.get("changed") else None)


class PrivateDialogs(BaseMiddleware):
    """Serialize a student's dialog transitions, including switching to or from a CV."""

    def __init__(self):
        self.locks = WeakValueDictionary()

    async def __call__(self, handler, event, data):
        if isinstance(event, Message):
            if not await own_chat(event):
                return await handler(event, data)
            user = event.chat.id
            command = ((event.text or "").split(maxsplit=1) or [""])[0].partition("@")[0]
            switching = command in {"/start", "/menu", "/help", "/resume"}
        else:
            if not await own_button(event):
                return await handler(event, data)
            user = event.from_user.id
            switching = event.data in {SHOW_ABOUT, SHOW_MAIN, "cv:open"} or (event.data or "").startswith("help:")
        if user in data["settings"].staff_ids:
            return await handler(event, data)
        async with self.locks.setdefault(user, asyncio.Lock()):
            if switching:
                letters = data["letters"]
                await pause(letters, user, await letters.session(user))
            return await handler(event, data)


def keyboard(card: Card, state, url):
    rows, actions = [], []
    token = secrets.token_urlsafe(9)
    if card.policy:
        rows.append([InlineKeyboardButton(text="📄 Положение РТУ МИРЭА", url=OPTIONS["consent"]["url"])])
    for row in card.rows:
        buttons = []
        for label, *action in row:
            style = {"save": "success", "generate": "primary", "delete": "danger"}.get(action[0])
            buttons.append(InlineKeyboardButton(
                text=label, callback_data=f"letter:{token}:{len(actions)}", style=style,
            ))
            actions.append(action)
        rows.append(buttons)
    if card.editor and url:
        rows.insert(1, [InlineKeyboardButton(
            text="📱 Открыть в личном кабинете", web_app=WebAppInfo(url=urljoin(url, f"/letters?letter={card.editor}")),
        )])
    state.update(token=token, actions=actions)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def deliver(message, card, markup, callback):
    entities = []
    if not card.copyable:
        title = card.text.partition("\n")[0]
        entities.append(MessageEntity(type="bold", offset=0, length=len(title.encode("utf-16-le")) // 2))
    options = {"entities": entities, "reply_markup": markup, "link_preview_options": LinkPreviewOptions(is_disabled=True)}
    # Telegram keeps the protection flag on edits. Always send the actual letter
    # as a plain, copyable message without buttons or labels mixed into its text.
    if callback and (card.neutral or bool(message.has_protected_content) != card.copyable):
        try:
            return await message.edit_text(card.text, **options)
        except TelegramBadRequest:
            pass
    return await message.answer(card.text, protect_content=not card.copyable, **options)


async def run(message, settings, builder, letters, *, callback=None, state=None):
    retire_prompt = False
    action = None
    owner = message.chat.id
    if owner in settings.staff_ids:
        if callback:
            await acknowledge(callback)
        return
    try:
        wait = requests.retry_after(owner)
        if wait:
            if callback:
                await acknowledge(callback)
            raise Problem(429, f"Слишком много действий. Повтори через {wait} сек.")
        if state is None:
            state = await letters.session(owner) or {}
        dialog = LetterDialog(letters, owner, state)
        if callback and callback.data != SHOW_LETTERS:
            token, _, index = callback.data.removeprefix("letter:").partition(":")
            actions = state.get("actions", [])
            if (not token or token != state.get("token") or not index.isascii() or not index.isdecimal()
                    or int(index) >= len(actions)):
                try:
                    await callback.answer("Кнопка устарела. Используй последнее сообщение или открой /letters.")
                except TelegramAPIError:
                    pass
                return
            action, *args = actions[int(index)]
            if action == "generate_cloud" and not await letters.consume_confirmation(owner, token):
                await acknowledge(callback)
                return
            await acknowledge(callback)
            if action == "exit":
                await pause(letters, owner, state)
                sent = await main_menu(message, settings, resume=builder is not None, edit=True)
                await replace_controls(message, sent, callback=True)
                return
            if action == "generate_cloud":
                # Replace the consumed confirmation so it cannot be tapped while waiting.
                try:
                    await message.edit_text("✨ Составляем письмо…\n\nЭто может занять до 30 секунд.", reply_markup=None)
                    retire_prompt = True
                except TelegramAPIError:
                    pass
            if not retire_prompt and action == "generate_cloud":
                try:
                    await message.bot.send_chat_action(chat_id=owner, action=ChatAction.TYPING)
                except TelegramAPIError:
                    pass
            card = await dialog.act(action, *args)
        elif callback or (message.text or "").startswith("/"):
            if callback:
                await acknowledge(callback)
            await pause_resume(message, builder)
            card = await dialog.act("home")
        else:
            if not state.get("question"):
                raise Problem(422, "Выбери действие под последним сообщением или открой /letters.")
            if message.message_id <= state.get("last_answer", 0):
                return
            card = await dialog.answer(message.text)
            state["last_answer"] = message.message_id
        markup = keyboard(card, state, settings.mini_app_url)
        await letters.set_session(owner, state)
        sent = await deliver(message, card, markup, bool(callback))
        # A protected prompt cannot become a copyable letter through an edit.
        # Errors with retry options can reuse the waiting message in place.
        replaced = card.copyable and message.has_protected_content and action in ("generate", "generate_cloud")
        retire_prompt = (retire_prompt or replaced) and sent.message_id != message.message_id
        await replace_controls(message, sent, callback=bool(callback))
    except Problem as exc:
        await message.answer(str(exc), protect_content=True)
    except ValidationError:
        await message.answer("Проверь введённые данные. Вернуться к письму можно через /letters.", protect_content=True)
    except Exception as exc:  # noqa: BLE001 - never log answers or Telegram payloads
        logger.error("Letter dialog failed (%s)", type(exc).__name__)
        await message.answer("Не удалось выполнить действие. Вернуться к письмам можно через /letters.")
    finally:
        if retire_prompt and not await delete_bot_message(message, message.message_id):
            try:
                await message.edit_text("Открыть письма → /letters", reply_markup=None)
            except TelegramAPIError:
                pass


@router.message(Command("letters", "letter"))
async def open_letters(message: Message, settings, builder, letters):
    await run(message, settings, builder, letters)


@router.callback_query(F.data.startswith("letter:"))
async def letters_callback(callback: CallbackQuery, settings, builder, letters):
    await run(callback.message, settings, builder, letters, callback=callback)


async def answering_letter(message: Message, settings, letters):
    if message.chat.id in settings.staff_ids or (message.text or "").startswith("/"):
        return False
    state = await letters.session(message.chat.id)
    return {"state": state} if state and state.get("token") else False


@router.message(answering_letter)
async def letters_answer(message: Message, settings, builder, letters, state):
    await run(message, settings, builder, letters, state=state)

"""Private Telegram adapter for the same letters service used by Mini App."""

import asyncio
import secrets
from dataclasses import dataclass
from urllib.parse import urljoin
from weakref import WeakValueDictionary

from aiogram import BaseMiddleware, F, Router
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

from mirea_career.runtime_logs import emit, operation
from mirea_career.bot.handlers.start import main_menu, pause_resume
from mirea_career.bot.keyboards import SHOW_ABOUT, SHOW_LETTERS, SHOW_MAIN
from mirea_career.bot.letter_dialog import Card, LetterDialog
from mirea_career.bot.private import acknowledge, own_button, own_chat
from mirea_career.consultations.errors import Problem
from mirea_career.consultations.validation import OPTIONS
from mirea_career.limits import RequestLimit
from mirea_career.resume_builder.controls import can_edit, replace_controls

router = Router(name="letters")
router.message.filter(own_chat)
router.callback_query.filter(own_button)
requests = RequestLimit(60)
pending = {}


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
        with operation():
            try:
                return await self.dispatch(handler, event, data)
            except Exception as exc:
                emit("bot.failed", error=exc)
                raise

    async def dispatch(self, handler, event, data):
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
        lock = self.locks.setdefault(user, asyncio.Lock())
        async with lock:
            if switching:
                letters = data["letters"]
                await pause(letters, user, await letters.session(user))
            result = await handler(event, data)
            if not isinstance(result, Generation):
                return result
            pending[user] = result
        # Keep the update supervised by aiogram, but release this student's navigation.
        try:
            await result.finish(lock)
        finally:
            pending.pop(user, None)


def keyboard(card: Card, state, url):
    rows, actions = [], []
    token = secrets.token_urlsafe(9)
    if card.policy:
        rows.append([InlineKeyboardButton(text="📄 Положение РТУ МИРЭА", url=OPTIONS["consent"]["url"])])
    for row in card.rows:
        buttons = []
        for label, *action in row:
            style = {"save": "success", "delete": "danger"}.get(action[0])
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
    if callback and can_edit(message) and (card.neutral or bool(message.has_protected_content) != card.copyable):
        try:
            return await message.edit_text(card.text, **options)
        except TelegramBadRequest:
            pass
    return await message.answer(card.text, protect_content=not card.copyable, **options)


async def show(message, dialog, card, url, callback):
    markup = keyboard(card, dialog.state, url)
    await dialog.letters.set_session(dialog.user, dialog.state)
    sent = await deliver(message, card, markup, callback)
    await replace_controls(message, sent, callback=callback, temporary=not card.copyable)
    return sent


@dataclass(repr=False)
class Generation:
    dialog: LetterDialog
    token: str
    another: bool
    url: str | None
    message: Message

    async def wait_screen(self, message, dialog, callback):
        card = Card(
            "✨ Готовим сопроводительное письмо\n\nЭто может занять до 30 секунд. "
            "Можешь выйти в меню и открыть черновик позже через /letters."
        )
        card.row(("⬅️ В главное меню", "exit"))
        dialog.state["generation"] = self.token
        self.message = await show(message, dialog, card, self.url, callback)

    async def finish(self, lock):
        dialog = self.dialog
        try:
            card = await dialog.act("generate_cloud", self.another)
        except Exception as exc:  # noqa: BLE001 - preserve the original draft on provider failure
            emit("letter.failed", error=exc)
            card = dialog.cloud_confirmation(self.another, Problem(503, "Не удалось составить письмо. Попробуй ещё раз."))
        async with lock:
            current = await dialog.letters.session(dialog.user)
            if not current or current.get("generation") != self.token:
                return
            dialog.state.pop("generation", None)
            if not current.get("token"):
                # The student left. Keep the result without waking the dialog or editing the new screen.
                for key in ("token", "actions", "allowed_ai"):
                    dialog.state.pop(key, None)
                if not card.copyable:
                    dialog.state["generation_failed"] = True
                await dialog.letters.set_session(dialog.user, dialog.state)
                return
            try:
                await show(self.message, dialog, card, self.url, True)
            except TelegramAPIError:
                emit("letter.delivery")
                try:
                    await self.message.edit_text("Не удалось показать результат. Открой черновик через /letters.")
                except TelegramAPIError:
                    pass


async def run(message, settings, builder, letters, *, callback=None, state=None):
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
                await main_menu(message, settings, resume=builder is not None, edit=True)
                return
            if action == "generate_cloud":
                job = Generation(dialog, token, bool(args and args[0]), settings.mini_app_url, message)
                await job.wait_screen(message, dialog, True)
                return job
            card = await dialog.act(action, *args)
        elif callback or (message.text or "").startswith("/"):
            if callback:
                await acknowledge(callback)
            await pause_resume(message, builder)
            job = pending.get(owner)
            if job and state.get("generation") == job.token:
                await job.wait_screen(message, dialog, bool(callback))
                return
            if state.pop("generation", None):
                state["generation_failed"] = True
            card = await dialog.act("home")
        else:
            if not state.get("question"):
                raise Problem(422, "Выбери действие под последним сообщением или открой /letters.")
            if message.message_id <= state.get("last_answer", 0):
                return
            card = await dialog.answer(message.text)
            state["last_answer"] = message.message_id
        await show(message, dialog, card, settings.mini_app_url, bool(callback))
    except Problem as exc:
        await message.answer(str(exc), protect_content=True)
    except ValidationError:
        await message.answer("Проверь введённые данные. Вернуться к письму можно через /letters.", protect_content=True)
    except Exception as exc:  # noqa: BLE001 - never log answers or Telegram payloads
        emit("letter.dialog", error=exc)
        await message.answer("Не удалось выполнить действие. Вернуться к письмам можно через /letters.")


@router.message(Command("letters", "letter"))
async def open_letters(message: Message, settings, builder, letters):
    await run(message, settings, builder, letters)


@router.callback_query(F.data.startswith("letter:"))
async def letters_callback(callback: CallbackQuery, settings, builder, letters):
    return await run(callback.message, settings, builder, letters, callback=callback)


async def answering_letter(message: Message, settings, letters):
    if message.chat.id in settings.staff_ids or (message.text or "").startswith("/"):
        return False
    state = await letters.session(message.chat.id)
    return {"state": state} if state and state.get("token") else False


@router.message(answering_letter)
async def letters_answer(message: Message, settings, builder, letters, state):
    await run(message, settings, builder, letters, state=state)

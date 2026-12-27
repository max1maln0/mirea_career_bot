"""Private Telegram adapter. No bot token, résumé data or user-provided text in logs."""

import asyncio
import logging
from io import BytesIO
from urllib.parse import urljoin

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaDocument,
    InputMediaPhoto,
    KeyboardButton,
    LinkPreviewOptions,
    Message,
    MessageEntity,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)

from mirea_career.bot.handlers.start import main_menu
from mirea_career.bot.private import acknowledge, own_button, own_chat
from mirea_career.config import Settings
from mirea_career.limits import RequestLimit

from .controls import (
    can_edit,
    delete_bot_message,
    delete_bot_messages,
    handle_with_controls,
    has_phone_prompt,
    is_latest,
    remember_notice,
    remember_preview,
    replace_controls,
)
from .photos import MAX_BYTES, as_png, portrait
from .service import POLICY, Builder
from .survey import Screen

router = Router(name="resume_builder")
router.message.filter(own_chat)
router.callback_query.filter(own_button)
workers = asyncio.Semaphore(3)
# Slow Telegram downloads must not occupy the slots for buttons and text.
# The photo decoder has its own memory guard. Allow two network downloads.
photo_workers = asyncio.Semaphore(2)
uploads = RequestLimit(5)
# The event loop reserves each owner before waiting for a shared worker.
# The flag prevents duplicate "busy" replies while that operation is pending.
active: dict[int, bool] = {}
# Telegram file IDs are bot-specific. Only bundled, fictional samples have a key.
sample_ids: dict[tuple[int, str], str] = {}


class PhotoBuffer(BytesIO):
    """Stop a download at the byte limit even when Telegram omits its size."""

    def write(self, data):
        if self.tell() + len(data) > MAX_BYTES:
            raise ValueError("Photo too large")
        return super().write(data)


def chunks(text):
    while len(text) > 3500:
        end = text.rfind("\n", 0, 3500)
        if end < 1:
            end = 3500
        yield text[:end]
        text = text[end:].lstrip("\n")
    if text:
        yield text


def button_style(action, label):
    if action == "current":
        return None  # Keep the green check visible on a neutral background.
    if action in ("discard_confirm", "remove", "remove_entry"):
        return "danger"
    if action in ("generate", "done", "keep", "continue", "files") or label.startswith("✅"):
        return "success"
    if action in ("new", "review", "share", "entry") or label == "➡️ Дальше":
        return "primary"
    return None


def keyboard(ui, settings, staff):
    rows = []
    index = 0
    for row in ui.rows:
        buttons = []
        for label, action in row:
            buttons.append(
                InlineKeyboardButton(
                    text=label, callback_data=f"cv:{ui.token}:{index}",
                    style=None if ui.mode == "menu" else button_style(action[0], label),
                )
            )
            index += 1
        rows.append(buttons)
    if ui.mode == "consent":
        rows.insert(0, [InlineKeyboardButton(text="📄 Положение РТУ МИРЭА", url=POLICY["url"])])
    if ui.mode == "ready" and settings.mini_app_url and not staff:
        # Share the first row between formats when the consultation shortcut is present.
        rows[:2] = [rows[0] + rows[1]]
        rows.insert(
            -1,
            [
                InlineKeyboardButton(
                    text="📅 Записаться на консультацию",
                    web_app=WebAppInfo(url=urljoin(settings.mini_app_url, "/request")),
                )
            ],
        )
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


async def send_portrait(message: Message, ui: Screen) -> int | None:
    if not ui.photo:
        return None
    try:
        png = await asyncio.to_thread(as_png, ui.photo)
        portrait = await message.answer_photo(BufferedInputFile(png, filename="photo.png"), protect_content=True)
        return portrait.message_id
    except (TelegramAPIError, OSError, ValueError):
        ui.text = "Предпросмотр фото недоступен. Ты можешь заменить его в личных данных.\n\n" + ui.text
        return None


async def deliver(message, ui, settings, *, extra_parts=None):
    if ui.mode == "share":
        return await message.answer(
            ui.text,
            protect_content=True,
            reply_markup=ReplyKeyboardMarkup(
                keyboard=[
                    [KeyboardButton(text="📱 Отправить номер", request_contact=True, style="primary")]
                ],
                resize_keyboard=True,
                one_time_keyboard=True,
            ),
        )
    markup = keyboard(ui, settings, message.chat.id in settings.staff_ids)
    if ui.preview:
        return await deliver_preview(message, ui, markup)
    entities = None
    if ui.mode in ("menu", "ready", "consent", "question", "confirm"):
        title = ui.text.partition("\n")[0]
        entities = [MessageEntity(type="bold", offset=0, length=len(title.encode("utf-16-le")) // 2)]
    if ui.refresh and message.has_protected_content and message.from_user and message.from_user.is_bot:
        try:
            return await message.edit_text(
                ui.text, entities=entities, reply_markup=markup, link_preview_options=LinkPreviewOptions(is_disabled=True)
            )
        except TelegramBadRequest:
            logging.getLogger(__name__).debug("Keyboard could not be updated in place")
    if ui.files:
        documents = [
            BufferedInputFile(raw, filename=f"{ui.filename}.{ext}") for ext, raw in ui.files.items()
        ]
        try:
            if len(documents) == 1:
                await message.answer_document(documents[0])
            else:
                await message.answer_media_group(media=[InputMediaDocument(media=doc) for doc in documents])
        except TelegramAPIError as exc:
            logging.getLogger(__name__).warning("Resume delivery failed (%s)", type(exc).__name__)
            return await message.answer(
                "Файлы сохранены. Повтори отправку через «Скачать резюме».",
                reply_markup=markup,
                protect_content=True,
            )
    parts = list(chunks(ui.text))
    sent = None
    for index, part in enumerate(parts):
        request = message.answer(
            part,
            entities=entities if index == 0 else None,
            protect_content=True,
            reply_markup=markup if index == len(parts) - 1 else None,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        try:
            sent = await request
        except TelegramRetryAfter as exc:
            if exc.retry_after > 15:
                raise
            await asyncio.sleep(exc.retry_after + 1)
            sent = await request
        if extra_parts is not None and index < len(parts) - 1 and isinstance(sent, Message):
            extra_parts.append(sent.message_id)
    return sent


async def deliver_preview(message, ui, markup):
    key = (message.bot.id, ui.sample_key) if ui.sample_key else None
    cached = sample_ids.get(key) if key else None
    edit = bool(
        ui.refresh and message.photo and message.has_protected_content
        and message.from_user and message.from_user.is_bot
    )
    while True:
        picture = cached or BufferedInputFile(ui.preview, filename="preview.jpg")
        try:
            if edit:
                sent = await message.edit_media(
                    media=InputMediaPhoto(media=picture, caption=ui.text), reply_markup=markup
                )
            else:
                sent = await message.answer_photo(
                    picture, caption=ui.text, reply_markup=markup, protect_content=True
                )
        except TelegramBadRequest:
            if cached:
                sample_ids.pop(key, None)
                cached = None
                continue
            if edit:
                edit = False
                continue
            return await message.answer(
                "Изображение недоступно.\n\n" + ui.text, reply_markup=markup, protect_content=True
            )
        if key and not cached and isinstance(sent, Message) and sent.photo:
            sample_ids[key] = sent.photo[-1].file_id
        return sent


async def process(message, builder, event, payload, username):
    owner = message.chat.id
    if event == "upload":
        allowed = await asyncio.to_thread(builder.wants_photo, owner)
        if allowed is False:
            return
        if allowed is None:
            # An old active survey needs consent before accepting another answer.
            return await handle_with_controls(message, builder, "invalid", "Отправь фото ещё раз.")
        picture = message.photo[-1] if message.photo else message.document
        try:
            if (
                not picture
                or (picture.file_size or 0) > MAX_BYTES
                or (not message.photo and not picture.file_size)
            ):
                raise ValueError
            wait = uploads.retry_after(owner)
            if wait:
                return Screen(f"Можно загрузить пять фото за минуту. Отправь фото повторно через {wait} сек.")
            content = PhotoBuffer()
            await message.bot.download(picture.file_id, destination=content, timeout=20)
            payload = await asyncio.to_thread(portrait, content.getvalue())
            event = "photo"
        except (TelegramAPIError, TimeoutError):
            event, payload = "invalid", "Не удалось скачать фото из Telegram. Отправь его ещё раз."
        except (ValueError, OSError):
            event, payload = (
                "invalid",
                "Пришли JPG, PNG или WebP до 5 МБ и 12 Мп, не меньше 80 × 80.",
            )
    if event != "callback":
        return await handle_with_controls(message, builder, event, payload, username)

    loop = asyncio.get_running_loop()
    done = asyncio.Event()
    progress = None

    async def report_progress():
        try:
            await asyncio.wait_for(done.wait(), timeout=1.2)
            return
        except TimeoutError:
            pass
        try:
            status = await message.answer("📄 Готовим резюме в PDF и Word…", protect_content=True)
            await done.wait()
            await delete_bot_message(message, status.message_id)
        except TelegramAPIError:
            pass

    def schedule():
        nonlocal progress
        if not done.is_set():
            progress = asyncio.create_task(report_progress())

    try:
        return await handle_with_controls(
            message, builder, event, payload, username, on_generate=lambda: loop.call_soon_threadsafe(schedule),
        )
    finally:
        done.set()
        if progress:
            await progress


async def dispatch(message, builder, settings, event, payload=None, username=None, *, from_menu=False):
    if not builder:
        if event in ("open", "callback"):
            await message.answer("Конструктор пока не настроен.")
        return
    owner = message.chat.id
    gallery_tap = event == "callback" and bool(message.photo)
    try:
        if owner in active:
            if gallery_tap or from_menu:
                # Extra chat messages would move the arrows under the user's finger.
                return
            if not active[owner]:
                active[owner] = True
                await message.answer("Ещё обрабатываю предыдущий ответ. Дождись сообщения и повтори действие.")
            return
        active[owner] = False
        try:
            async with photo_workers if event == "upload" else workers:
                ui = await process(message, builder, event, payload, username)
            if not ui:
                return
            if event == "callback" and ui.mode == "stale" and is_latest(message):
                # A second tap can arrive after this same card has already changed.
                return
            if ui.mode == "share":
                if not has_phone_prompt(message):
                    remember_notice(message, await deliver(message, ui, settings))
                return
            if ui.remove_keyboard:
                notice = await message.answer(
                    ui.keyboard_notice if ui.mode != "exit" else "Черновик сохранён.",
                    reply_markup=ReplyKeyboardRemove(), protect_content=True,
                )
                remember_notice(message, notice)
            if ui.mode == "exit":
                # The builder already saved the draft and closed the session.
                await main_menu(message, settings, resume=True, edit=not ui.remove_keyboard)
                return
            if from_menu:
                # Only a tap on the inline menu can edit a greeting, never a user's /resume.
                ui.refresh = can_edit(message)
            portrait_id = await send_portrait(message, ui)
            sent = None
            extra_parts = []
            try:
                sent = await deliver(message, ui, settings, extra_parts=extra_parts)
                if portrait_id or ui.preview or ui.mode == "summary" or extra_parts:
                    await remember_preview(message, sent, builder, ui.token, portrait_id, extra_parts)
            finally:
                if sent is None:
                    # The last message carries the navigation. Discard any partial delivery.
                    await delete_bot_messages(message, set(extra_parts) | ({portrait_id} if portrait_id else set()))
        finally:
            active.pop(owner, None)
        # A new tap can be handled as soon as the new keyboard is visible.
        if ui.token or ui.mode == "stale":
            await replace_controls(
                message, sent if ui.rows else None, callback=event == "callback" or from_menu,
                stale=ui.mode == "stale", gallery=ui.close_preview or (ui.refresh and ui.preview is not None),
                replace_menu=ui.replace_menu or from_menu, portrait_id=portrait_id,
                temporary=True, parts=extra_parts,
            )
    except Exception as exc:  # noqa: BLE001 - scrub Telegram errors at the handler boundary
        logging.getLogger(__name__).error("Resume request failed (%s)", type(exc).__name__)
        await message.answer("Не удалось выполнить действие. Открой /resume, чтобы продолжить.")


@router.message(Command("resume", "resume_admin"))
async def open_resume(message: Message, settings: Settings, builder: Builder | None):
    if not builder:
        await message.answer("Конструктор пока не настроен.")
        return
    event = "admin" if message.text.split()[0].split("@")[0] == "/resume_admin" else "open"
    await dispatch(message, builder, settings, event, username=message.from_user.username)


@router.callback_query(F.data.startswith("cv:"))
async def resume_callback(callback: CallbackQuery, settings: Settings, builder: Builder | None):
    event = "open" if callback.data == "cv:open" else "callback"
    # Do not delay the media edit by a full Telegram round trip.
    await asyncio.gather(
        acknowledge(callback),
        dispatch(callback.message, builder, settings, event, callback.data[3:], callback.from_user.username,
                 from_menu=event == "open"),
    )


@router.message()
async def resume_answer(message: Message, settings: Settings, builder: Builder | None):
    if message.contact:
        if message.contact.user_id == message.from_user.id:
            event, payload = "contact", message.contact.phone_number
        else:
            event, payload = "invalid", "Пришли свой контакт или напиши номер вручную."
    elif message.photo or message.document:
        event, payload = "upload", None
    elif message.text and not message.text.startswith("/"):
        event, payload = "text", message.text
    elif message.text:
        return  # Unrelated slash commands are not answers to the current question.
    else:
        event, payload = "invalid", "Ответь текстом или воспользуйся кнопками под вопросом."
    await dispatch(message, builder, settings, event, payload, message.from_user.username)

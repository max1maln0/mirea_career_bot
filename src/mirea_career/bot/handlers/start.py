from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)

from mirea_career.bot.help import help_screen
from mirea_career.bot.keyboards import (
    SHOW_ABOUT,
    SHOW_MAIN,
    about_keyboard,
    main_keyboard,
)
from mirea_career.bot.private import acknowledge, own_button, own_chat
from mirea_career.bot.texts import ABOUT, greeting
from mirea_career.config import Settings
from mirea_career.resume_builder.controls import (
    can_edit,
    current_menu,
    handle_with_controls,
    remember_notice,
    replace_controls,
)

router = Router(name="start")
router.message.filter(own_chat)
router.callback_query.filter(own_button)


async def pause_resume(message: Message, builder) -> None:
    if not builder or current_menu(message):
        return
    if await handle_with_controls(message, builder, "pause"):
        notice = await message.answer("Черновик сохранён.", reply_markup=ReplyKeyboardRemove(), protect_content=True)
        remember_notice(message, notice)


async def send_menu(
    message: Message, text: str, markup: InlineKeyboardMarkup, *, resume: bool, edit: bool = False,
):
    sent = None
    if edit and can_edit(message):
        try:
            sent = await message.edit_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)
        except TelegramBadRequest as exc:
            if "message is not modified" in exc.message.lower():
                sent = message
            # The old message may no longer be editable.
    # Telegram keeps the protection flag when this message becomes a private résumé screen.
    if sent is None:
        sent = await message.answer(text, reply_markup=markup, parse_mode=ParseMode.HTML, protect_content=resume)
    await replace_controls(message, sent, callback=edit, replace_menu=edit, temporary=True, menu=True)
    return sent


async def main_menu(message: Message, settings: Settings, *, resume: bool, edit: bool = False):
    staff = message.chat.id in settings.staff_ids
    text = greeting(settings.mini_app_url, staff=staff)
    markup = main_keyboard(settings.mini_app_url, staff=staff, resume=resume)
    return await send_menu(message, text, markup, resume=resume, edit=edit)


@router.message(Command("menu"))
@router.message(CommandStart())
async def start(message: Message, settings: Settings, builder=None) -> Message:
    await pause_resume(message, builder)
    return await main_menu(message, settings, resume=builder is not None)


@router.message(Command("help"))
async def help_command(message: Message, settings: Settings, builder=None) -> Message:
    await pause_resume(message, builder)
    screen = help_screen(
        "home", settings.mini_app_url, staff=message.chat.id in settings.staff_ids, resume=builder is not None,
    )
    return await send_menu(message, *screen, resume=builder is not None)


@router.callback_query(F.data.startswith("help:"))
async def show_help(callback: CallbackQuery, settings: Settings, builder=None) -> None:
    await acknowledge(callback)
    message = callback.message
    # A previous /help can still be visible while a student is answering the form.
    await pause_resume(message, builder)
    screen = help_screen(
        callback.data.removeprefix("help:"), settings.mini_app_url,
        staff=message.chat.id in settings.staff_ids, resume=builder is not None,
    )
    await send_menu(message, *screen, resume=builder is not None, edit=True)


@router.callback_query(F.data == SHOW_ABOUT)
async def show_about(callback: CallbackQuery, builder=None) -> None:
    await acknowledge(callback)
    await pause_resume(callback.message, builder)
    await send_menu(callback.message, ABOUT, about_keyboard(), resume=builder is not None, edit=True)


@router.callback_query(F.data == SHOW_MAIN)
async def show_main(callback: CallbackQuery, settings: Settings, builder=None) -> None:
    await acknowledge(callback)
    await pause_resume(callback.message, builder)
    await main_menu(callback.message, settings, resume=builder is not None, edit=True)

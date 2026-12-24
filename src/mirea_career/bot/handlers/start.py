import asyncio

from aiogram import F, Router
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardRemove

from mirea_career.bot.help import help_screen
from mirea_career.bot.keyboards import (
    SHOW_ABOUT,
    SHOW_MAIN,
    about_keyboard,
    main_keyboard,
)
from mirea_career.bot.texts import ABOUT, greeting
from mirea_career.config import Settings
from mirea_career.resume_builder.controls import is_latest, replace_controls

router = Router(name="start")


async def pause_resume(message: Message, builder) -> None:
    if not builder:
        return
    if await asyncio.to_thread(builder.handle, message.chat.id, "pause"):
        await message.answer("Черновик сохранён.", reply_markup=ReplyKeyboardRemove())
    if not is_latest(message):
        await replace_controls(message)


async def send_menu(
    message: Message, text: str, markup: InlineKeyboardMarkup, *, resume: bool, edit: bool = False,
):
    if edit:
        try:
            return await message.edit_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)
        except TelegramBadRequest as exc:
            if "message is not modified" in exc.message.lower():
                return message
            # The old message may no longer be editable.
    # Telegram keeps the protection flag when this message becomes a private résumé screen.
    return await message.answer(text, reply_markup=markup, parse_mode=ParseMode.HTML, protect_content=resume)


async def main_menu(message: Message, settings: Settings, *, resume: bool, edit: bool = False):
    staff = message.chat.id in settings.staff_ids
    text = greeting(settings.mini_app_url, staff=staff)
    markup = main_keyboard(settings.mini_app_url, staff=staff, resume=resume)
    return await send_menu(message, text, markup, resume=resume, edit=edit)


@router.message(Command("menu"), F.chat.type == ChatType.PRIVATE)
@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start(message: Message, settings: Settings, builder=None) -> Message:
    await pause_resume(message, builder)
    return await main_menu(message, settings, resume=builder is not None)


@router.message(Command("help"), F.chat.type == ChatType.PRIVATE)
async def help_command(message: Message, settings: Settings, builder=None) -> Message:
    await pause_resume(message, builder)
    screen = help_screen(
        "home", settings.mini_app_url, staff=message.chat.id in settings.staff_ids, resume=builder is not None,
    )
    return await send_menu(message, *screen, resume=builder is not None)


@router.callback_query(F.data.startswith("help:"))
async def show_help(callback: CallbackQuery, settings: Settings, builder=None) -> None:
    await callback.answer()
    message = callback.message
    if (
        not isinstance(message, Message)
        or message.chat.type != ChatType.PRIVATE
        or message.chat.id != callback.from_user.id
    ):
        return
    # The menu already paused the builder. Browsing help never needs a database connection.
    screen = help_screen(
        callback.data.removeprefix("help:"), settings.mini_app_url,
        staff=message.chat.id in settings.staff_ids, resume=builder is not None,
    )
    await send_menu(message, *screen, resume=builder is not None, edit=True)


@router.callback_query(F.data == SHOW_ABOUT)
async def show_about(callback: CallbackQuery, builder=None) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await pause_resume(callback.message, builder)
        await callback.message.edit_text(
            ABOUT,
            reply_markup=about_keyboard(),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data == SHOW_MAIN)
async def show_main(callback: CallbackQuery, settings: Settings, builder=None) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await pause_resume(callback.message, builder)
        await main_menu(callback.message, settings, resume=builder is not None, edit=True)

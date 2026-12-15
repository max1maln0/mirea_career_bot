import asyncio

from aiogram import F, Router
from aiogram.enums import ChatType, ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from mirea_career.bot.keyboards import (
    SHOW_ABOUT,
    SHOW_MAIN,
    about_keyboard,
    main_keyboard,
)
from mirea_career.bot.texts import ABOUT, greeting
from mirea_career.config import Settings

router = Router(name="start")


@router.message(Command("menu", "help"), F.chat.type == ChatType.PRIVATE)
@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start(message: Message, settings: Settings, builder=None) -> Message:
    if builder and await asyncio.to_thread(builder.handle, message.chat.id, "pause"):
        await message.answer("Черновик сохранён.", reply_markup=ReplyKeyboardRemove())
    staff = message.chat.id in settings.staff_ids
    return await message.answer(
        greeting(settings.mini_app_url, staff=staff),
        reply_markup=main_keyboard(settings.mini_app_url, staff=staff, resume=builder is not None),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == SHOW_ABOUT)
async def show_about(callback: CallbackQuery, builder=None) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        if builder and await asyncio.to_thread(builder.handle, callback.from_user.id, "pause"):
            await callback.message.answer("Черновик сохранён.", reply_markup=ReplyKeyboardRemove())
        await callback.message.edit_text(
            ABOUT,
            reply_markup=about_keyboard(),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data == SHOW_MAIN)
async def show_main(callback: CallbackQuery, settings: Settings, builder=None) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        if builder and await asyncio.to_thread(builder.handle, callback.from_user.id, "pause"):
            await callback.message.answer("Черновик сохранён.", reply_markup=ReplyKeyboardRemove())
        staff = callback.from_user.id in settings.staff_ids
        await callback.message.edit_text(
            greeting(settings.mini_app_url, staff=staff),
            reply_markup=main_keyboard(settings.mini_app_url, staff=staff, resume=builder is not None),
            parse_mode=ParseMode.HTML,
        )

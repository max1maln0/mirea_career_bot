from urllib.parse import urljoin

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

SHOW_ABOUT = "menu:about"
SHOW_MAIN = "menu:main"
SHOW_HELP = "help:home"


def career_links() -> list[InlineKeyboardButton]:
    return [
        InlineKeyboardButton(
            text="📣 Telegram-канал",
            url="https://t.me/CenterCareer_RTU_MIREA",
        ),
        InlineKeyboardButton(text="🌐 Сайт ЦК", url="https://career.mirea.ru/"),
    ]


def main_keyboard(
    mini_app_url: str | None, *, staff: bool = False, resume: bool = True
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="ℹ️ О нас", callback_data=SHOW_ABOUT),
            InlineKeyboardButton(text="❓ Помощь", callback_data=SHOW_HELP),
        ],
        career_links(),
    ]
    if resume:
        rows.insert(0, [InlineKeyboardButton(text="📄 Конструктор резюме", callback_data="cv:open")])
    if mini_app_url:
        rows.insert(
            0,
            [
                InlineKeyboardButton(
                    text="💼 Кабинет сотрудника" if staff else "🎓 Открыть личный кабинет",
                    web_app=WebAppInfo(url=urljoin(mini_app_url, "/staff") if staff else mini_app_url),
                ),
            ],
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def about_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            career_links(),
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data=SHOW_MAIN)],
        ],
    )

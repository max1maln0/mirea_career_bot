from urllib.parse import urljoin

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

SHOW_ABOUT = "menu:about"
SHOW_MAIN = "menu:main"
SHOW_HELP = "help:home"
SHOW_LETTERS = "letter:open"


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
    rows = []
    if mini_app_url:
        rows.append([InlineKeyboardButton(
            text="💼 Кабинет сотрудника" if staff else "🎓 Открыть личный кабинет",
            web_app=WebAppInfo(url=urljoin(mini_app_url, "/staff") if staff else mini_app_url),
        )])
    if resume:
        rows.append([InlineKeyboardButton(text="📄 Конструктор резюме", callback_data="cv:open")])
    about = InlineKeyboardButton(text="ℹ️ О нас", callback_data=SHOW_ABOUT)
    if not staff and resume:
        rows.append([InlineKeyboardButton(text="✉️ Сопроводительное письмо", callback_data=SHOW_LETTERS)])
        rows.append([about])
    else:
        help_button = InlineKeyboardButton(text="❓ Помощь", callback_data=SHOW_HELP)
        rows.extend([[about, help_button]] if mini_app_url and resume else [[about], [help_button]])
    rows.append(career_links())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def about_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            career_links(),
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data=SHOW_MAIN)],
        ],
    )

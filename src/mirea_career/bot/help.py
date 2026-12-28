"""Short help cards. Only link to actions available to the current account."""

from urllib.parse import urljoin

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from mirea_career.consultations.validation import OPTIONS

from .keyboards import SHOW_HELP, SHOW_LETTERS, SHOW_MAIN, career_links
from .texts import CONTACTS, EMAIL

RESUME_TOPICS = {
    "create": (
        "📄 <b>Как создать резюме?</b>\n\n"
        "1. Открой конструктор и нажми «Создать резюме» или «Создать».\n"
        "2. Заполни анкету. Если опыта работы пока нет, расскажи об учебных проектах.\n"
        "3. На этапе «Проверка» выбери шаблон и нажми «Сформировать резюме».\n\n"
        "Ответы сохраняются автоматически. Вернуться к анкете можно через «Черновики»."
    ),
    "files": (
        "📂 <b>Где найти резюме?</b>\n\n"
        "<b>Готовое резюме</b>\n"
        "В конструкторе открой «Мои резюме», выбери документ и нажми «Скачать резюме». "
        "Можно получить PDF, Word или оба файла сразу.\n\n"
        "<b>Незаконченная анкета</b>\n"
        "Открой «Черновики», выбери анкету и нажми «Продолжить заполнение»."
    ),
    "delete": (
        "🗑 <b>Как удалить резюме?</b>\n\n"
        "<b>Готовое резюме</b>\n"
        "«Мои резюме» → выбери документ → «Управление» → «Удалить».\n\n"
        "<b>Черновик</b>\n"
        "«Черновики» → выбери анкету → «Удалить черновик».\n\n"
        "Проверь название и подтверди удаление. Уже отправленные файлы останутся в чате."
    ),
}

BOOKING = (
    "📅 <b>Как записаться на консультацию?</b>\n\n"
    "1. В разделе «Консультации» нажми «Записаться на консультацию» или «Новая заявка».\n"
    "2. Выбери тему и формат встречи. Предложи время хотя бы в два разных рабочих дня. "
    "Время московское.\n"
    "3. Проверь данные и отправь заявку.\n\n"
    "Консультант подтвердит встречу или предложит другое время. "
    "Ответ появится в разделе «Консультации» → «Активные»."
)

STAFF_BOOKING = (
    "📋 <b>Как назначить консультацию?</b>\n\n"
    "В разделе «Заявки» открой заявку студента. Выбери подходящее время и нажми "
    "«Назначить встречу». Если варианты не подходят, предложи другое время.\n\n"
    "Ссылку на онлайн-встречу можно добавить позже в карточке заявки. "
    "После встречи отметь результат консультации."
)

PRIVACY = (
    "🔐 <b>Персональные данные</b>\n\n"
    "Перед созданием резюме бот запрашивает согласие на обработку данных. "
    "Конструктор сохраняет ответы и фотографию, если ты её добавишь.\n\n"
    "Резюме и черновики можно удалить по отдельности. Это не затронет профиль "
    "и заявки на консультации."
)


def help_screen(topic: str, url: str | None, *, staff: bool, resume: bool) -> tuple[str, InlineKeyboardMarkup]:
    def button(label, key):
        return InlineKeyboardButton(text=label, callback_data=f"help:{key}")

    rows = []
    if resume and topic in RESUME_TOPICS:
        text = RESUME_TOPICS[topic]
        rows.append([InlineKeyboardButton(text="📄 Открыть конструктор", callback_data="cv:open")])
    elif topic == "letters" and resume and not staff:
        text = (
            "✉️ <b>Как подготовить сопроводительное письмо?</b>\n\n"
            "1. Открой /letters и выбери вакансию Центра карьеры или введи свою.\n"
            "2. Данные из профиля подставятся сами. Дополни недостающее или выбери резюме. Правки останутся в этом письме.\n"
            "3. Проверь данные и выбери стиль. Можно составить письмо сразу без ИИ. "
            "Для обращения к ИИ бот отдельно спросит разрешение.\n"
            "4. Проверь результат. Чтобы скопировать письмо, зажми текст или нажми правой кнопкой мыши "
            "и выбери «Копировать».\n\n"
            "Черновик доступен час после последнего действия. Сохранённые письма можно найти "
            "и удалить в разделе «Мои письма». Работодателю бот ничего не отправляет."
        )
        rows.append([InlineKeyboardButton(text="✉️ Сопроводительное письмо", callback_data=SHOW_LETTERS)])
    elif topic == "booking":
        text = STAFF_BOOKING if staff else BOOKING
        if url:
            rows.append([InlineKeyboardButton(
                text="📋 Открыть заявки" if staff else "📅 Открыть консультации",
                web_app=WebAppInfo(url=urljoin(url, "/staff" if staff else "/consultations")),
            )])
        else:
            text += "\n\nВ этом боте личный кабинет не подключён."
            rows.append([button("📍 Контакты Центра", "contacts")])
    elif topic == "contacts":
        text = f"📍 <b>Центр карьеры РТУ МИРЭА</b>\n\n{CONTACTS}"
        rows.append(career_links())
    elif topic == "privacy":
        text = PRIVACY
        rows.append([InlineKeyboardButton(text="📄 Положение РТУ МИРЭА", url=OPTIONS["consent"]["url"])])
        if resume:
            rows.append([button("🗑 Как удалить резюме?", "delete")])
    else:
        text = (
            "❓ <b>Помощь</b>\n\n"
            "Выбери тему, чтобы открыть инструкцию. Если останутся вопросы, напиши нам.\n"
            f"✉️ {EMAIL}"
        )
        if resume:
            rows.append([button("📄 Резюме", "create"), button("📂 Мои файлы", "files")])
            if not staff:
                rows.append([button("✉️ Сопроводительное письмо", "letters")])
        rows.append([
            button("📋 Заявки" if staff else "📅 Консультации", "booking"),
            button("📍 Контакты", "contacts"),
        ])
        rows.append([button("🔐 Мои данные", "privacy")])
        if resume:
            rows[-1].append(button("🗑 Удаление", "delete"))
        rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data=SHOW_MAIN)])
        return text, InlineKeyboardMarkup(inline_keyboard=rows)

    rows.append([
        InlineKeyboardButton(text="⬅️ К темам", callback_data=SHOW_HELP),
        InlineKeyboardButton(text="🏠 В меню", callback_data=SHOW_MAIN),
    ])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)

"""Question catalogue and validation shared by the chat and document gate."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from mirea_career.consultations.validation import GUIDE, OPTIONS, valid_email
from mirea_career.urls import checked_https

SECTIONS = (
    "Личные данные и контакты",
    "Желаемая должность",
    "Условия работы",
    "Опыт и стажировки",
    "Образование",
    "Навыки",
    "Иностранные языки",
    "Проекты, курсы и достижения",
    "О себе",
    "Проверка",
)
STEPS = (
    ("name", "city", "phone", "email", "telegram", "preferred", "portfolio", "photo"),
    ("role", "salary"),
    ("employment", "mode", "schedule", "relocation", "travel"),
    ("jobs",),
    ("school", "level", "faculty", "direction", "course", "graduation"),
    ("track", "skills"),
    ("languages",),
    ("projects",),
    ("about",),
)
GROUPS = {
    "jobs": ("company", "position", "since", "until", "tasks", "tools", "results"),
    "languages": ("language", "fluency"),
    "projects": ("kind", "title", "org", "year", "result", "link"),
}
FIELDS = {
    "name": ("Фамилия и имя", "Иванов Иван. Можно добавить отчество."),
    "city": ("Город", "Москва"),
    "phone": ("Телефон", "+7 999 123-45-67. Введи номер или нажми «Отправить мой номер»."),
    "email": ("Электронная почта", "student@example.com"),
    "telegram": ("Имя в Telegram", "@student_example. Укажи свой ник или подтверди предложенный."),
    "preferred": ("Как лучше связаться?", "Выбери один из указанных контактов."),
    "portfolio": ("Ссылка на портфолио", "https://example.com/portfolio"),
    "photo": (
        "Фото",
        "Отправь портрет, на котором хорошо видно лицо. В резюме останется круглая центральная часть.",
    ),
    "role": ("Кем хочешь работать?", "Стажёр-аналитик"),
    "salary": ("Желаемая зарплата в месяц", "60 000 руб."),
    "employment": ("Тип занятости", "Стажировка и частичная занятость"),
    "mode": ("Формат работы", "Гибрид"),
    "schedule": ("График", "Гибкий график"),
    "relocation": ("Готовность к переезду", "Выбери подходящий вариант."),
    "travel": ("Готовность к командировкам", "Выбери подходящий вариант."),
    "jobs": ("Где ты работал или стажировался?", "Добавь место работы или переходи к образованию."),
    "company": ("Организация", "Студия «Среда»"),
    "position": ("Должность", "Стажёр отдела аналитики"),
    "since": ("Начало работы", "06.2025 · ММ.ГГГГ"),
    "until": ("Окончание работы", "09.2025 · ММ.ГГГГ"),
    "tasks": (
        "Какие задачи ты выполнял?",
        "Собрал требования и подготовил 10 тестовых сценариев. Каждая строка станет пунктом списка.",
    ),
    "tools": ("Инструменты", "SQL, Postman, Git"),
    "results": ("Чего удалось добиться?", "Сократил время подготовки отчёта с двух часов до 15 минут."),
    "school": ("Учебное заведение", "РТУ МИРЭА. Напиши своё или выбери из списка."),
    "level": ("Уровень образования", "Бакалавриат"),
    "faculty": ("Институт или факультет", "ИИТ. Можно ввести свой вариант."),
    "direction": ("Направление подготовки", "Прикладная информатика. Можно ввести вручную."),
    "course": ("Курс обучения", "3 курс"),
    "graduation": ("Год выпуска или ожидаемого окончания", "2027"),
    "track": ("Профессиональное направление", "Выбери подборку навыков или пропусти, чтобы ввести свои."),
    "skills": (
        "Профессиональные навыки",
        "SQL, Excel, BPMN. Добавь свои через запятую, затем нажми «Готово».",
    ),
    "languages": ("Какими языками ты владеешь?", "Добавь язык и уровень владения."),
    "language": ("Иностранный язык", "Английский"),
    "fluency": ("Уровень владения", "B2"),
    "projects": ("Что ещё стоит показать работодателю?", "Добавь проект, курс или достижение."),
    "kind": ("Тип записи", "Выбери, например, хакатон."),
    "title": ("Название", "Данные для города"),
    "org": ("Организация или организатор", "РТУ МИРЭА"),
    "year": ("Год", "2025"),
    "result": (
        "Твой вклад или результат",
        "Подготовил дашборд по открытым данным. Команда заняла второе место.",
    ),
    "link": ("Ссылка на работу или документ", "https://example.com/project"),
    "about": ("О себе", "Учусь на прикладной информатике и хочу развиваться в системном анализе."),
}
CONTACTS = {"phone": "Телефон", "email": "Email", "telegram": "Telegram"}
REQUIRED = {"name", "role", "company", "position", "since", "until", "language", "fluency", "kind", "title"}
MULTI = {"employment", "mode", "schedule", "skills"}
OPTIONAL = {"city", "portfolio", "photo", "salary", "relocation", "travel", "tools", "course", "org", "link"}
SKILLS = {
    "Аналитика": ["SQL", "Excel", "BPMN", "UML", "Power BI", "Python"],
    "Разработка": ["Python", "Java", "C++", "JavaScript", "Git", "Docker", "SQL"],
    "Дизайн": ["Figma", "UX-исследования", "Типографика", "Прототипирование"],
    "Инженерия": ["AutoCAD", "КОМПАС-3D", "MATLAB", "SolidWorks"],
    "Информационная безопасность": ["Linux", "TCP/IP", "SIEM", "Python"],
    "Менеджмент": ["Планирование", "Scrum", "Excel", "Переговоры"],
}
OPTIONS_BY_KEY = {
    "salary": ["По договорённости"],
    "employment": ["Полная занятость", "Частичная занятость", "Стажировка", "Проектная работа"],
    "mode": ["В офисе", "Удалённо", "Гибрид"],
    "schedule": ["Полный день", "Гибкий график", "Сменный график", "Неполный день"],
    "relocation": ["Да", "Нет", "Обсуждается"],
    "travel": ["Да", "Нет", "Иногда"],
    "until": ["По настоящее время"],
    "school": ["РТУ МИРЭА"],
    "level": ["Бакалавриат", "Специалитет", "Магистратура", "Аспирантура", "СПО"],
    "course": OPTIONS["courses"],
    "language": ["Английский", "Немецкий", "Французский", "Китайский"],
    "fluency": ["A1", "A2", "B1", "B2", "C1", "C2", "Родной"],
    "kind": ["Проект", "Курс", "Сертификат", "Хакатон", "Олимпиада", "Волонтёрство", "Публикация"],
}
LONG = {"tasks", "results", "result", "about"}


def choices(key, data, config, username):
    if key == "telegram":
        return ["@" + username] if username else []
    if key == "preferred":
        return [v for k, v in CONTACTS.items() if data.get(k)]
    if key == "track":
        return list(config.get("skills", SKILLS))
    if key == "skills":
        return list(
            dict.fromkeys(config.get("skills", SKILLS).get(data.get("track"), []) + data.get("skills", []))
        )
    if data.get("school") == "РТУ МИРЭА":
        level = {"Магистратура": "masters", "Аспирантура": "postgraduate"}.get(
            data.get("level"), "undergraduate"
        )
        faculties = GUIDE[level]
        if key == "faculty":
            return list(faculties)
        if key == "direction":
            faculty = data.get("faculty", "")
            return config.get("directions", {}).get(level + "/" + faculty, faculties.get(faculty, []))
    return OPTIONS_BY_KEY.get(key, [])


def clean(text, limit):
    value = text.strip().replace("\r\n", "\n").replace("\u00a0", " ").replace("\u202f", " ")
    if not value or len(value) > limit or any(c != "\n" and not c.isprintable() for c in value):
        raise ValueError(f"Введи текст до {limit} символов без служебных знаков.")
    if any(ord(c) > 0xFFFF or "\u2600" <= c <= "\u27bf" for c in value):
        raise ValueError("Убери эмодзи из текста резюме.")
    return value


def validate(key, text, entry):
    limit = 1000 if key in LONG else 400 if key in ("portfolio", "link") else 160
    value = clean(text, limit)
    if key not in LONG and "\n" in value:
        raise ValueError("Ответ нужен в одну строку.")
    now = datetime.now(ZoneInfo("Europe/Moscow"))
    if key == "name":
        parts = value.split()
        if len(parts) < 2 or not all(p.isalpha() for w in parts for p in re.split("[-'’]", w)):
            raise ValueError("Укажи фамилию и имя буквами.")
        value = " ".join(parts)
    if key == "role" and sum(c.isalpha() for c in value) < 2:
        raise ValueError("Укажи название должности словами.")
    if key == "phone":
        if not re.fullmatch(r"\+?[0-9 ()-]+", value):
            raise ValueError("Проверь формат номера.")
        digits = re.sub("[ ()-]", "", value)
        if len(digits) == 10 and not digits.startswith("+"):
            digits = "+7" + digits
        elif len(digits) == 11 and digits[0] in "78":
            digits = "+7" + digits[1:]
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", digits) or (digits.startswith("+7") and len(digits) != 12):
            raise ValueError("Укажи телефон с кодом страны.")
        if digits.startswith("+7"):
            value = f"+7 {digits[2:5]} {digits[5:8]}-{digits[8:10]}-{digits[10:]}"
        else:
            value = digits
    if key == "email" and not valid_email(value):
        raise ValueError("Проверь адрес электронной почты.")
    if key == "telegram":
        value = "@" + value.removeprefix("@")
        if not re.fullmatch(r"@[a-zA-Z][a-zA-Z0-9_]{3,30}[a-zA-Z0-9]", value):
            raise ValueError("Введи Telegram-имя от 5 до 32 символов, например @student_example.")
    if key in ("portfolio", "link"):
        try:
            checked_https(value)
        except ValueError:
            raise ValueError("Нужна полная ссылка на сайт, начинающаяся с https://.") from None
    if key == "salary" and value != "По договорённости":
        amount = re.sub(r"\s|руб\.?$|₽$", "", value.lower())
        if not re.fullmatch("[1-9][0-9]{0,7}", amount):
            raise ValueError("Введи сумму в рублях без копеек.")
        value = f"{int(amount):,}".replace(",", " ") + " ₽"
    if key in ("since", "until") and not (key == "until" and value == "По настоящее время"):
        if not re.fullmatch(r"(0[1-9]|1[0-2])\.[0-9]{4}", value):
            raise ValueError("Нужны месяц и год в формате ММ.ГГГГ.")
        year = int(value[3:])
        if year < 1950 or (year, int(value[:2])) > (now.year, now.month):
            raise ValueError("Проверь дату. Месяц работы ещё не наступил или год раньше 1950.")
        if key == "until" and value[3:] + value[:2] < entry["since"][3:] + entry["since"][:2]:
            raise ValueError("Окончание не может быть раньше начала работы.")
    if key in ("graduation", "year"):
        last = now.year + (10 if key == "graduation" else 0)
        if not re.fullmatch("[0-9]{4}", value) or not 1950 <= int(value) <= last:
            raise ValueError(f"Год должен быть от 1950 до {last}.")
    return value

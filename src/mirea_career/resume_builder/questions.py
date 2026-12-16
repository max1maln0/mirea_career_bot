"""Survey wording, choices and validation shared by the chat and document gate."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from mirea_career.consultations.validation import GUIDE, birth_date, valid_email
from mirea_career.urls import checked_https

SECTIONS = (
    "Личные данные и контакты",
    "Желаемая должность",
    "Условия работы",
    "Опыт и стажировки",
    "Образование",
    "Навыки",
    "Языки",
    "Проекты, курсы и достижения",
    "О себе",
    "Проверка",
)
EDUCATION = ("school", "faculty", "direction", "course", "graduation")
STEPS = (
    ("name", "city", "phone", "email", "telegram", "photo", "birthDate"),
    ("role", "salary"),
    ("employment", "mode", "schedule", "relocation", "travel"),
    ("jobs",),
    (
        "school",
        "level",
        "faculty",
        "direction",
        "course",
        "graduation",
        "masters",
        *("master_" + k for k in EDUCATION),
    ),
    ("skills",),
    ("languages",),
    ("projects",),
    ("about",),
)
GROUPS = {
    "jobs": ("company", "position", "since", "until", "tasks", "results"),
    "languages": ("language", "fluency"),
    "projects": ("kind", "title", "org", "year", "result", "link"),
}

# Short labels are used for summaries. Questions and examples are shown only in the chat.
FIELDS = {
    "name": ("Фамилия и имя", "Напиши, пожалуйста, свою фамилию и имя ✍️", "Иванов Иван"),
    "birthDate": (
        "Дата рождения",
        "Хочешь добавить дату рождения в резюме? 🎂 Введи её в формате ДД.ММ.ГГГГ или пропусти этот шаг.",
        "15.04.2003",
    ),
    "city": ("Город", "В каком городе ты живёшь? 📍", "Москва"),
    "phone": ("Телефон", "Оставь номер, по которому с тобой можно связаться 📱", "+7 999 123-45-67"),
    "email": ("Почта", "На какую почту тебе могут написать работодатели? ✉️", "ivan@example.com"),
    "telegram": (
        "Telegram",
        "Добавим твой Telegram? Подтверди свой ник или напиши его вручную.",
        "@ivan_example",
    ),
    "photo": ("Фото", "Хочешь добавить фото? Пришли портрет, на котором лицо в центре 📷", ""),
    "role": ("Должность", "Кем ты хочешь работать? 🎯", "Стажёр-аналитик данных"),
    "salary": ("Зарплата", "На какую зарплату в месяц ты рассчитываешь?", "60 000 ₽"),
    "employment": ("Занятость", "Какие варианты занятости тебе подходят? 💼", ""),
    "mode": ("Формат", "Где тебе удобно работать?", ""),
    "schedule": ("График", "Какой график тебе подойдёт?", ""),
    "relocation": ("Переезд", "Рассматриваешь переезд ради работы?", ""),
    "travel": ("Командировки", "Сможешь ездить в командировки?", ""),
    "jobs": ("Опыт", "Расскажи о работе или стажировке 💼", ""),
    "company": (
        "Организация",
        "Как называется компания, где ты работал или проходил стажировку?",
        "Яндекс",
    ),
    "position": ("Должность", "Как называлась твоя должность?", "Стажёр отдела аналитики"),
    "since": ("Начало работы", "Укажи месяц и год начала работы.", "06.2025"),
    "until": ("Окончание работы", "Когда ты закончил работу в этой компании?", "09.2025"),
    "tasks": (
        "Задачи",
        "Чем ты занимался? Напиши каждую задачу с новой строки.",
        "Готовил еженедельные отчёты по активности пользователей.",
    ),
    "results": (
        "Результаты",
        "Что изменилось благодаря твоей работе?",
        "Автоматизировал сверку данных и сократил подготовку отчёта с двух часов до 40 минут.",
    ),
    "school": ("Учебное заведение", "Где ты учишься или учился? 🎓", "РТУ МИРЭА"),
    "level": (
        "Уровень",
        "Выбери программу. Если учишься в магистратуре, сначала укажи бакалавриат или специалитет.",
        "",
    ),
    "faculty": ("Институт", "В каком институте или на каком факультете ты учишься?", "ИИТ"),
    "direction": ("Направление", "Укажи своё направление подготовки.", "Прикладная информатика"),
    "course": ("Курс", "На каком ты курсе? Если уже есть диплом, пропусти этот шаг.", ""),
    "graduation": ("Год выпуска", "В каком году ты получил или планируешь получить диплом?", "2027"),
    "masters": ("Магистратура", "Добавим магистратуру отдельной записью? 🎓", ""),
    "skills": (
        "Навыки",
        "Перечисли свои навыки 🛠\n\nНапиши, что ты уже умеешь делать. Разделяй навыки запятыми или пиши каждый с новой строки.",
        "работа в Excel, анализ данных, подготовка презентаций",
    ),
    "languages": ("Языки", "Какими языками ты владеешь? 🌍", ""),
    "language": ("Язык", "Напиши название языка.", "Английский"),
    "fluency": (
        "Уровень",
        "Как ты оцениваешь свой уровень? Напиши его своими словами или по шкале A1–C2.",
        "B2 или свободно общаюсь",
    ),
    "projects": ("Достижения", "Что ещё хочешь показать работодателю? 🏆", ""),
    "kind": ("Тип записи", "Что добавим в резюме?", ""),
    "title": ("Название", "Как называется проект, курс или мероприятие?", "Хакатон «Кубок ИРИП»"),
    "org": ("Организатор", "Кто был организатором?", "РТУ МИРЭА"),
    "year": ("Год", "В каком году это было?", "2025"),
    "result": (
        "Вклад и результат",
        "Расскажи, что сделал именно ты и чего удалось добиться.",
        "Разработал сервис записи на консультации. Команда заняла второе место.",
    ),
    "link": (
        "Ссылка",
        "Есть ссылка на проект или сертификат? Пришли её целиком.",
        "https://example.com/project",
    ),
    "about": (
        "О себе",
        "Расскажи о себе в двух-трёх предложениях. Что у тебя получается и чему хочешь научиться? 💬",
        "Изучаю прикладную информатику. Пишу SQL-запросы и хочу научиться оценивать продуктовые метрики.",
    ),
}
for field in EDUCATION:
    label, prompt, example = FIELDS[field]
    FIELDS["master_" + field] = ("Магистратура, " + label.lower(), prompt, example)
FIELDS["master_school"] = ("Вуз магистратуры", "Где ты учишься или учился в магистратуре?", "РТУ МИРЭА")

REQUIRED = {
    "name",
    "phone",
    "email",
    "role",
    "company",
    "position",
    "since",
    "until",
    "language",
    "fluency",
    "kind",
    "title",
    "master_school",
}
MULTI = {"employment", "mode", "schedule"}
OPTIONAL = {"birthDate", "city", "photo", "salary", "relocation", "travel", "course", "master_course", "org", "link"}
OPTIONS_BY_KEY = {
    "salary": ["По договорённости"],
    "employment": ["Полная занятость", "Частичная занятость", "Стажировка", "Проектная работа"],
    "mode": ["В офисе", "Удалённо", "Гибрид"],
    "schedule": ["Полный день", "Гибкий график", "Сменный график", "Неполный день"],
    "relocation": ["Да", "Нет", "Обсуждается"],
    "travel": ["Да", "Нет", "Иногда"],
    "until": ["По настоящее время"],
    "school": ["РТУ МИРЭА"],
    "level": ["Бакалавриат", "Специалитет", "Аспирантура", "СПО"],
    "masters": ["Да, добавить", "Нет"],
    "kind": [
        "Проект",
        "Курс",
        "Сертификат",
        "Хакатон",
        "Олимпиада",
        "Волонтёрство",
        "Публикация",
        "Другое",
    ],
}
LONG = {"tasks", "results", "result", "about"}


def choices(key, data, config, username):
    if key == "telegram":
        return ["@" + username] if username else []
    prefix = "master_" if key.startswith("master_") else ""
    key = key.removeprefix(prefix)
    level = "Магистратура" if prefix else data.get("level")
    if key == "course":
        years = {"Бакалавриат": 4, "Специалитет": 6, "Магистратура": 2, "Аспирантура": 4, "СПО": 4}
        return [f"{i} курс" for i in range(1, years.get(level, 0) + 1)]
    if data.get(prefix + "school") == "РТУ МИРЭА" and level != "СПО":
        guide = {"Магистратура": "masters", "Аспирантура": "postgraduate"}.get(level, "undergraduate")
        faculties = GUIDE[guide]
        if key == "faculty":
            return list(faculties)
        if key == "direction":
            faculty = data.get(prefix + "faculty", "")
            items = config.get("directions", {}).get(guide + "/" + faculty)
            if items is not None:
                return items
            code = {"Бакалавриат": ".03.", "Специалитет": ".05."}.get(level)
            return [v for v in faculties.get(faculty, []) if not code or code in v.split()[0]]
    return OPTIONS_BY_KEY.get(key, [])


def clean(text, limit):
    value = text.strip().replace("\r\n", "\n").replace("\u00a0", " ").replace("\u202f", " ")
    if not value or len(value) > limit or any(c != "\n" and not c.isprintable() for c in value):
        raise ValueError(f"Введи текст до {limit} символов без служебных знаков.")
    if any(ord(c) > 0xFFFF or "\u2600" <= c <= "\u27bf" for c in value):
        raise ValueError("Убери эмодзи из текста резюме.")
    return value


def validate(key, text, entry):
    if key in (
        "course",
        "master_course",
        "level",
        "masters",
        "travel",
        "relocation",
    ) and text not in choices(key, entry, {}, None):
        raise ValueError("Выбери вариант под вопросом.")
    if (
        key == "master_graduation"
        and entry.get("graduation")
        and text.isdecimal()
        and len(text) == 4
        and int(text) < int(entry["graduation"])
    ):
        raise ValueError(
            "Проверь годы выпуска. Магистратура не может закончиться раньше предыдущей программы."
        )
    key = key.removeprefix("master_")
    limit = 1000 if key in LONG else 400 if key == "link" else 160
    value = clean(text, limit)
    if key not in LONG and "\n" in value:
        raise ValueError("Ответ нужен в одну строку.")
    now = datetime.now(ZoneInfo("Europe/Moscow"))
    if key == "birthDate":
        return birth_date(value).strftime("%d.%m.%Y")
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
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", digits) or (
            digits.startswith("+7") and len(digits) != 12
        ):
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
    if key == "link":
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

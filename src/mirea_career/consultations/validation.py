import json
import re
from datetime import date, timedelta
from importlib.resources import files

from pydantic import ValidationInfo

OPTIONS = json.loads(files("mirea_career.contracts").joinpath("options.json").read_text(encoding="utf-8"))
CHOICES = {"course": "courses", "institute": "institutes", "topic": "topics"}
MESSAGES = {
    "consent": "Подтверди согласие на обработку персональных данных.",
    "fullName": "Укажи фамилию и имя буквами. Отчество добавь, если оно есть.",
    "email": "Укажи адрес почты, например student@example.org.",
    "phone": "Укажи номер из 10 цифр с кодом +7, 8 или без кода.",
    "institute": "Выбери институт из списка.",
    "course": "Выбери курс из списка.",
    "group": "Укажи группу в формате ИКБО-12-23.",
    "direction": "Укажи код вида 09.03.03 или название направления.",
    "topic": "Выбери тему консультации.",
    "format": "Выбери формат встречи.",
    "comment": "Проверь комментарий. Для темы «Другое» опиши вопрос. Максимум 1000 символов.",
    "appointment": "Проверь дату, время и место встречи.",
    "intervals": "Выбери до трёх интервалов минимум в два разных рабочих дня.",
}
EMAIL_LOCAL = re.compile(r"[a-zA-Z0-9!#$%&'*+/=?^_\x60{|}~.-]{1,64}")
DOMAIN_PART = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


def bookable(day: date) -> bool:
    return (day.weekday() < 5 and day.isoformat()[5:] not in OPTIONS["holidays"]
            and day.isoformat() not in OPTIONS["daysOff"])


def next_bookable(day: date) -> date:
    day += timedelta(days=1)
    while not bookable(day):
        day += timedelta(days=1)
    return day


def valid_email(value: str) -> bool:
    local, _, domain = value.partition("@")
    parts = domain.split(".")
    return bool(
        EMAIL_LOCAL.fullmatch(local)
        and not local.startswith(".") and not local.endswith(".") and ".." not in local
        and len(parts) >= 2 and re.fullmatch(r"[a-zA-Z]{2,63}", parts[-1])
        and all(DOMAIN_PART.fullmatch(part) for part in parts)
    )


def validate_student_field(value: str, info: ValidationInfo) -> str:
    field = info.field_name
    if field in CHOICES:
        valid = value in OPTIONS[CHOICES[field]]
    elif field == "phone":
        compact = re.sub(r"[ \u00a0\u202f\u2010-\u2014\u2212-]", "", value)
        match = re.fullmatch(r"(?:\+?7|8)?(\([0-9]{3}\)|[0-9]{3})([0-9]{7})", compact)
        if not match:
            raise ValueError(MESSAGES[field])
        digits = match[1].strip("()") + match[2]
        valid = digits[0] != "0" and len(set(digits)) > 1
        value = "+7" + digits
    elif field == "email":
        valid = valid_email(value)
    elif field == "fullName":
        value = " ".join(value.split())
        parts = value.split()
        valid = len(parts) >= 2 and all(
            all(chunk.isalpha() for chunk in re.split("[-'’]", word)) for word in parts
        )
    elif field == "group":
        value = re.sub(r"\s*[-\u2010-\u2014\u2212]\s*", "-", value.upper())
        valid = re.fullmatch(r"[А-ЯЁA-Z]{2,10}-[0-9]{1,3}-[0-9]{2}", value)
    elif field == "direction":
        code = r"[0-9]{2}\.[0-9]{2}\.[0-9]{2}"
        name = re.sub("^" + code + " +", "", value)
        valid = re.fullmatch(code, value) or (
            name[:1].isalpha() and sum(c.isalpha() for c in name) >= 3
            and all(c.isalnum() or c in " .,:()«»&/-+" for c in name)
        )
    elif field == "comment":
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", value):
            raise ValueError("invalid control character")
        valid = info.data.get("topic") != "Другое" or sum(c.isalpha() for c in value) >= 3
    else:
        raise ValueError("unknown field")
    if not valid:
        raise ValueError(MESSAGES[field])
    return value

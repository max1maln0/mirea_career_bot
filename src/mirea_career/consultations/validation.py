import json
import re
from importlib.resources import files

from pydantic import ValidationInfo

OPTIONS = json.loads(files("mirea_career.contracts").joinpath("options.json").read_text(encoding="utf-8"))
CHOICES = {"course": "courses", "institute": "institutes", "topic": "topics"}
MESSAGES = {
    "fullName": "Укажи фамилию и имя буквами. Отчество добавь, если оно есть.",
    "email": "Укажи адрес почты, например student@example.org.",
    "phone": "Укажи номер из 10 цифр с кодом +7, 8 или без кода.",
    "institute": "Выбери институт из списка.",
    "course": "Выбери курс из списка.",
    "group": "Укажи группу в формате ИКБО-12-23.",
    "direction": "Укажи код вида 09.03.03 или название направления.",
    "topic": "Выбери тему консультации.",
    "format": "Выбери формат встречи.",
    "comment": "Опиши вопрос для темы «Другое». Максимум 1000 символов.",
    "appointment": "Проверь дату, время и место встречи.",
    "intervals": "Выбери от одного до трёх будущих интервалов без пересечений.",
}
EMAIL_LOCAL = re.compile(r"[a-zA-Z0-9!#$%&'*+/=?^_\x60{|}~.-]{1,64}")
DOMAIN_PART = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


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
        digits = re.sub(r"[^0-9]", "", value)
        valid = (re.fullmatch(r"(?:(?:\+?7|8)[ -]?)?(?:\([0-9]{3}\)|[0-9]{3})[ -]?[0-9]{3}[ -]?[0-9]{2}[ -]?[0-9]{2}", value)
                 and digits[-10] != "0" and len(set(digits[-10:])) > 1)
        value = "+7" + digits[-10:]
    elif field == "email":
        valid = valid_email(value)
    elif field == "fullName":
        value = " ".join(value.split())
        parts = value.split()
        valid = len(parts) >= 2 and all(
            all(chunk.isalpha() for chunk in re.split("[-'’]", word)) for word in parts
        )
    elif field == "group":
        value = value.upper()
        valid = re.fullmatch(r"[А-ЯЁA-Z]{2,10}-[0-9]{1,3}-[0-9]{2}", value)
    elif field == "direction":
        code = r"[0-9]{2}\.[0-9]{2}\.[0-9]{2}"
        name = re.sub("^" + code + " +", "", value)
        valid = re.fullmatch(code, value) or (
            name[:1].isalpha() and sum(c.isalpha() for c in name) >= 3
            and all(c.isalnum() or c in " .,:()«»&/-+" for c in name)
        )
    elif field == "comment":
        valid = info.data.get("topic") != "Другое" or sum(c.isalpha() for c in value) >= 3
    else:
        raise ValueError("unknown field")
    if not valid:
        raise ValueError(MESSAGES[field])
    return value

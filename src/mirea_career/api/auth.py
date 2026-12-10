import re
import time
from urllib.parse import parse_qsl

from aiogram.utils.web_app import safe_parse_webapp_init_data

from mirea_career.consultations.errors import Problem


def authenticate(token: str, raw: str) -> tuple[int, str]:
    try:
        if not raw or len(raw) > 8192 or not raw.isascii():
            raise ValueError("invalid init data size or encoding")
        fields = parse_qsl(raw, errors="strict", keep_blank_values=True, strict_parsing=True, max_num_fields=32)
        if len(dict(fields)) != len(fields) or any(
            not re.fullmatch(r"[a-zA-Z0-9_]+", k) or "\n" in v or "\r" in v for k, v in fields
        ):
            raise ValueError("ambiguous init data")
        data = safe_parse_webapp_init_data(token, raw)
        age = time.time() - data.auth_date.timestamp()
        if data.user and 0 < data.user.id < 2**53 and -30 <= age <= 3600:
            return data.user.id, data.user.first_name.strip()[:64]
    except (ValueError, OverflowError, RecursionError):
        pass
    raise Problem(401, "Откройте мини-приложение заново через Telegram.")

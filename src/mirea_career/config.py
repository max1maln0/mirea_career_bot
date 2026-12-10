from dataclasses import dataclass, field
from os import getenv

from aiogram.utils.token import TokenValidationError, validate_token
from dotenv import load_dotenv

from mirea_career.urls import checked_https


def parse_staff_ids(value: str) -> frozenset[int]:
    result = set()
    for part in value.split(","):
        raw = part.strip()
        if not raw:
            continue
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 16 or not 0 < int(raw) < 2**53:
            raise ValueError("В STAFF_TELEGRAM_IDS нужны положительные Telegram ID через запятую.")
        result.add(int(raw))
    return frozenset(result)


@dataclass(frozen=True)
class Settings:
    bot_token: str = field(repr=False)
    mini_app_url: str | None
    staff_ids: frozenset[int] = field(default_factory=frozenset, repr=False)

    consultant: int | None = field(default=None, repr=False)

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(".env")
        bot_token = getenv("BOT_TOKEN", "").strip()
        mini_app_url = getenv("MINI_APP_URL", "").strip()

        try:
            validate_token(bot_token)
        except TokenValidationError:
            raise ValueError("Укажите токен BotFather в BOT_TOKEN.") from None

        raw_staff = getenv("STAFF_TELEGRAM_IDS", "")
        staff_ids = parse_staff_ids(raw_staff)
        consultant = next((int(part) for part in raw_staff.split(",") if part.strip()), None)
        if not mini_app_url:
            return cls(bot_token=bot_token, mini_app_url=None, staff_ids=staff_ids, consultant=consultant)

        try:
            checked_https(mini_app_url)
        except ValueError:
            raise ValueError("Укажите корректный HTTPS-адрес в MINI_APP_URL.") from None

        return cls(bot_token=bot_token, mini_app_url=mini_app_url, staff_ids=staff_ids, consultant=consultant)

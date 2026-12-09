from dataclasses import dataclass, field
from os import getenv
from urllib.parse import urlsplit

from aiogram.utils.token import TokenValidationError, validate_token
from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str = field(repr=False)
    mini_app_url: str | None

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(".env")
        bot_token = getenv("BOT_TOKEN", "").strip()
        mini_app_url = getenv("MINI_APP_URL", "").strip()

        try:
            validate_token(bot_token)
        except TokenValidationError:
            raise ValueError("Укажите токен BotFather в BOT_TOKEN.") from None

        if not mini_app_url:
            return cls(bot_token=bot_token, mini_app_url=None)

        try:
            url = urlsplit(mini_app_url)
        except ValueError:
            raise ValueError("Укажите корректный HTTPS-адрес в MINI_APP_URL.") from None

        if url.scheme != "https" or not url.hostname:
            raise ValueError("Укажите корректный HTTPS-адрес в MINI_APP_URL.")

        return cls(bot_token=bot_token, mini_app_url=mini_app_url)

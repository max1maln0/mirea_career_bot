import argparse
import os
from pathlib import Path

from aiohttp import web

from mirea_career.config import Settings

from .server import app_for
from .store import Store


def parse_staff_ids(value: str) -> set[int]:
    result = set()
    for part in value.split(","):
        raw = part.strip()
        if not raw:
            continue
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 16 or not 0 < int(raw) < 2**53:
            raise ValueError("В STAFF_TELEGRAM_IDS нужны положительные Telegram ID через запятую.")
        result.add(int(raw))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Isolated local database without Telegram")
    args = parser.parse_args()
    demo = args.demo
    token = "" if demo else Settings.load().bot_token
    staff = set() if demo else parse_staff_ids(os.getenv("STAFF_TELEGRAM_IDS", ""))
    store = Store(Path("data") / ("demo.sqlite3" if demo else "career.sqlite3"))
    app = app_for(store, token, staff, demo=demo)
    web.run_app(app, host="127.0.0.1", port=8011 if demo else 8010, access_log=None)


if __name__ == "__main__":
    main()

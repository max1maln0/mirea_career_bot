import argparse
import os
from pathlib import Path

from aiohttp import web

from mirea_career.config import Settings

from .server import app_for
from .store import Store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Isolated local database without Telegram")
    demo = parser.parse_args().demo
    token = "" if demo else Settings.load().bot_token
    staff = {int(v) for v in os.getenv("STAFF_TELEGRAM_IDS", "").split(",") if v.strip()}
    store = Store(Path("data") / ("demo.sqlite3" if demo else "career.sqlite3"))
    app = app_for(store, token, staff, demo=demo)
    web.run_app(app, host="127.0.0.1", port=8011 if demo else 8010, access_log=None)


if __name__ == "__main__":
    main()

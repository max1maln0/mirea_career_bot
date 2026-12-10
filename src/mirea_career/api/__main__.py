import argparse
from pathlib import Path

from aiohttp import web

from mirea_career.config import Settings
from mirea_career.consultations.repository import ConsultationRepository

from .server import app_for


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Isolated local database without Telegram")
    args = parser.parse_args()
    demo = args.demo
    settings = None if demo else Settings.load()
    token = settings.bot_token if settings else ""
    staff = settings.staff_ids if settings else frozenset()
    store = ConsultationRepository(Path("data") / ("demo.sqlite3" if demo else "career.sqlite3"))
    app = app_for(store, token, staff, demo=demo, notify=not demo)
    web.run_app(app, host="127.0.0.1", port=8011 if demo else 8010, access_log=None)


if __name__ == "__main__":
    main()

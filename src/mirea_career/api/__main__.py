import argparse

from aiohttp import web

from mirea_career.config import Settings
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.database import Database
from mirea_career.runtime_logs import service_logging

from .server import app_for


def main():
    with service_logging("api"):
        serve()


def serve():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", action="store_true", help="Listen on the private Compose network")
    args = parser.parse_args()
    settings = Settings.load()
    if args.container and (not settings.mini_app_url or not settings.consultant):
        raise ValueError("Для запуска на сервере задайте адрес миниаппы и Telegram ID консультанта.")
    with Database() as database:
        store = ConsultationRepository(database)
        app = app_for(store, settings.bot_token, settings.staff_ids, notify=True,
                      consultant=settings.consultant, app_url=settings.mini_app_url)
        web.run_app(app, host="0.0.0.0" if args.container else "127.0.0.1", port=8010, access_log=None, print=None)


if __name__ == "__main__":
    main()

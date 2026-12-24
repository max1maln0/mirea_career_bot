import asyncio

from aiogram import Bot, Dispatcher

from mirea_career.bot.handlers.start import router
from mirea_career.config import Settings
from mirea_career.database import Database
from mirea_career.resume_builder.service import Builder
from mirea_career.resume_builder.telegram import router as resume_router
from mirea_career.runtime_logs import configure_logging


async def run_bot(settings: Settings) -> None:
    with Database() as database:
        builder = Builder(database, settings.staff_ids)
        dispatcher = Dispatcher(settings=settings, builder=builder)
        dispatcher.include_routers(router, resume_router)
        async with Bot(token=settings.bot_token) as bot:
            await dispatcher.start_polling(bot, close_bot_session=False, tasks_concurrency_limit=32)


def main() -> None:
    try:
        settings = Settings.load()
    except ValueError as error:
        raise SystemExit(str(error)) from None

    configure_logging()
    asyncio.run(run_bot(settings))


if __name__ == "__main__":
    main()

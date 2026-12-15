import asyncio
import logging
import os
from contextlib import ExitStack

from aiogram import Bot, Dispatcher

from mirea_career.bot.handlers.start import router
from mirea_career.config import Settings
from mirea_career.database import Database
from mirea_career.resume_builder.service import Builder
from mirea_career.resume_builder.encryption import ResumeCipher
from mirea_career.resume_builder.telegram import router as resume_router


async def run_bot(settings: Settings) -> None:
    with ExitStack() as stack:
        builder = None
        if key := os.getenv("CV_RSA_PRIVATE_KEY_B64"):
            database = stack.enter_context(Database())
            try:
                cipher = ResumeCipher(key)
                with database.pool.connection() as db:
                    cipher.bind(db)
            except ValueError as exc:
                logging.getLogger(__name__).error("Resume builder disabled: %s", exc)
            else:
                builder = Builder(database, cipher, settings.staff_ids)
        else:
            logging.getLogger(__name__).warning("Resume builder disabled: CV_RSA_PRIVATE_KEY_B64 is missing")
        dispatcher = Dispatcher(settings=settings, builder=builder)
        dispatcher.include_routers(router, resume_router)
        async with Bot(token=settings.bot_token) as bot:
            await dispatcher.start_polling(bot, close_bot_session=False, tasks_concurrency_limit=32)


def main() -> None:
    try:
        settings = Settings.load()
    except ValueError as error:
        raise SystemExit(str(error)) from None

    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_bot(settings))


if __name__ == "__main__":
    main()

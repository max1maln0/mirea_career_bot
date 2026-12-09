import asyncio
import logging

from aiogram import Bot, Dispatcher

from mirea_career.bot.handlers.start import router
from mirea_career.config import Settings


async def run_bot(settings: Settings) -> None:
    dispatcher = Dispatcher(settings=settings)
    dispatcher.include_router(router)

    async with Bot(token=settings.bot_token) as bot:
        await dispatcher.start_polling(bot, close_bot_session=False)


def main() -> None:
    try:
        settings = Settings.load()
    except ValueError as error:
        raise SystemExit(str(error)) from None

    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_bot(settings))


if __name__ == "__main__":
    main()

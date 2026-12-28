import asyncio

from aiogram import Bot, Dispatcher

from mirea_career.bot.handlers.letters import PrivateDialogs
from mirea_career.bot.handlers.letters import router as letters_router
from mirea_career.bot.handlers.start import router
from mirea_career.config import Settings
from mirea_career.database import Database
from mirea_career.letters.service import Letters
from mirea_career.resume_builder.service import Builder
from mirea_career.resume_builder.telegram import router as resume_router
from mirea_career.runtime_logs import service_logging, start_summaries


async def run_bot(settings: Settings) -> None:
    with Database() as database:
        start_summaries()
        builder = Builder(database, settings.staff_ids)
        dispatcher = Dispatcher(settings=settings, builder=builder, letters=Letters(database))
        dialogs = PrivateDialogs()
        dispatcher.message.outer_middleware(dialogs)
        dispatcher.callback_query.outer_middleware(dialogs)
        dispatcher.include_routers(router, letters_router, resume_router)
        async with Bot(token=settings.bot_token) as bot:
            await dispatcher.start_polling(bot, close_bot_session=False, tasks_concurrency_limit=32)


def main() -> None:
    with service_logging("bot"):
        asyncio.run(run_bot(Settings.load()))


if __name__ == "__main__":
    main()

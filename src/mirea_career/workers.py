"""Lifecycle and health of the API's Telegram delivery workers."""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from time import monotonic

from aiogram import Bot

log = logging.getLogger(__name__)


class DeliveryWorkers:
    def __init__(self):
        self.jobs: dict[str, tuple[Callable[[Bot], Awaitable[bool]], int]] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self.last_ok: dict[str, float] = {}

    def add(self, name, job, *, max_idle=90):
        self.jobs[name] = job, max_idle

    def healthy(self):
        now = monotonic()
        return all(
            name in self.tasks and not self.tasks[name].done()
            and now - self.last_ok[name] < max_idle
            for name, (_, max_idle) in self.jobs.items()
        )

    async def run(self, name, job, bot):
        while True:
            try:
                busy = await job(bot)
                self.last_ok[name] = monotonic()
                if busy:
                    continue
            except Exception as exc:  # noqa: BLE001 - supervise one queue without stopping the others
                log.error("Worker %s failed (%s)", name, type(exc).__name__)
            await asyncio.sleep(3)

    def enable(self, app, token):
        async def lifecycle(_app):
            async with Bot(token=token) as bot:
                try:
                    for name, (job, _) in self.jobs.items():
                        self.last_ok[name] = monotonic()
                        self.tasks[name] = asyncio.create_task(self.run(name, job, bot), name=name)
                    yield
                finally:
                    for task in self.tasks.values():
                        task.cancel()
                    await asyncio.gather(*self.tasks.values(), return_exceptions=True)

        app.cleanup_ctx.append(lifecycle)

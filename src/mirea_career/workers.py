"""Lifecycle and health of the API's Telegram delivery workers."""
import asyncio
from collections.abc import Awaitable, Callable
from time import monotonic

from aiogram import Bot

from .runtime_logs import elapsed, emit, operation


class DeliveryWorkers:
    def __init__(self):
        self.jobs: dict[str, tuple[Callable[[Bot], Awaitable[bool]], int]] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self.last_ok: dict[str, float] = {}

    def add(self, name, job, *, max_idle=90):
        self.jobs[name] = job, max_idle

    def healthy(self):
        now = monotonic()
        ready = True
        for name, (_, max_idle) in self.jobs.items():
            task = self.tasks.get(name)
            if task is None or task.done() or now - self.last_ok[name] >= max_idle:
                emit("worker.stalled", worker=name)
                ready = False
        return ready

    async def run(self, name, job, bot):
        failed = False
        while True:
            with operation():
                started = monotonic()
                try:
                    busy = await job(bot)
                except Exception as exc:  # Supervise one queue without stopping the others.
                    emit("worker.failed", worker=name, error=exc)
                    failed = True
                else:
                    self.last_ok[name] = monotonic()
                    duration = elapsed(started)
                    if duration > 15000:
                        emit("worker.slow", worker=name, duration_ms=duration)
                    if failed:
                        emit("worker.recovered", worker=name)
                        failed = False
                    if busy:
                        continue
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

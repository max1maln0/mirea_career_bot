"""One bounded workbook builder and a durable staff-only Telegram outbox."""
import asyncio
import logging
from uuid import uuid4

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import BufferedInputFile
from pydantic import ValidationError

from ..resume_builder.encryption import EncryptedDataError
from .archive import filename, registry
from .errors import Problem
from .reporting import Export

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 6


def enqueue(database, user, export):
    key = uuid4()
    owner = database.privacy.token("staff-report", user)
    fingerprint = database.privacy.token("report", export.model_dump_json())
    payload = database.privacy.pack(f"report:{key}:{owner.hex()}",
                                    {"user": user, "request": export.model_dump(mode="json")})
    with database.pool.connection() as db:
        row = db.execute("""
            INSERT INTO report_outbox(id, owner, fingerprint, payload) VALUES (%s, %s, %s, %s)
            ON CONFLICT (owner, fingerprint) WHERE status='queued'
            DO UPDATE SET fingerprint=EXCLUDED.fingerprint RETURNING id
        """, (key, owner, fingerprint, payload)).fetchone()
        return {"id": str(row[0]), "status": "queued"}


def status(database, user, key):
    with database.pool.connection() as db:
        row = db.execute("SELECT status FROM report_outbox WHERE id=%s AND owner=%s",
                         (key, database.privacy.token("staff-report", user))).fetchone()
    if not row:
        raise Problem(404, "Задача не найдена или срок её хранения истёк.")
    return {"id": str(key), "status": row[0]}


def claim(database):
    with database.pool.connection() as db:
        db.execute("DELETE FROM report_outbox WHERE created < now() - interval '24 hours'")
        # A crashed worker leaves a finite lease. The attempt number fences stale completions.
        return db.execute("""
            UPDATE report_outbox SET due=now()+interval '10 minutes', attempts=attempts+1
            WHERE id=(SELECT id FROM report_outbox WHERE status='queued' AND due<=now()
                      ORDER BY due, id LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING id, owner, payload, attempts
        """).fetchone()


def renew(database, key, attempt):
    # Revalidate the lease after waiting for a slow workbook or a competing worker.
    with database.pool.connection() as db:
        return db.execute("""
            UPDATE report_outbox SET due=now()+interval '2 minutes'
            WHERE id=%s AND attempts=%s AND status='queued' AND created > now()-interval '24 hours'
        """, (key, attempt)).rowcount == 1


def finish(database, key, attempt, outcome, delay):
    with database.pool.connection() as db:
        return db.execute("""
            UPDATE report_outbox SET status=%s,
                payload=CASE WHEN %s='queued' THEN payload ELSE NULL END,
                due=now()+make_interval(secs => %s)
            WHERE id=%s AND attempts=%s AND status='queued'
        """, (outcome, outcome, delay, key, attempt)).rowcount == 1


class Reports:
    def __init__(self, database, staff_ids):
        self.database = database
        self.staff_ids = staff_ids
        self.workbook = asyncio.Lock()
        self.previews = asyncio.Semaphore(2)

    async def build(self, export):
        # A disconnected browser must not release the slot while its thread is still writing.
        async with self.workbook:
            task = asyncio.create_task(asyncio.to_thread(registry, self.database, export))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await asyncio.gather(task, return_exceptions=True)
                raise

    async def deliver(self, bot):
        job = await asyncio.to_thread(claim, self.database)
        if not job:
            return False
        key, owner, blob, attempt = job
        outcome, delay = "failed", 0
        user = None
        try:
            request = self.database.privacy.unpack(f"report:{key}:{owner.hex()}", blob)
            user = request["user"]
            export = Export.model_validate(request["request"])
            authorized = (user in self.staff_ids and self.database.privacy.token("staff-report", user) == owner)
            if authorized and export.mode == "telegram" and attempt <= MAX_ATTEMPTS:
                data = await self.build(export)
                if user in self.staff_ids and await asyncio.to_thread(renew, self.database, key, attempt):
                    await bot.send_document(user, BufferedInputFile(data, filename=filename(export)),
                                            protect_content=True, request_timeout=60)
                    outcome = "sent"
        except Problem as exc:
            outcome = {409: "stale", 413: "too_large"}.get(exc.status, "failed")
        except (EncryptedDataError, ValidationError, TelegramBadRequest, TelegramForbiddenError) as exc:
            log.warning("Report delivery rejected (%s)", type(exc).__name__)
        except Exception as exc:
            log.warning("Report delivery interrupted (%s)", type(exc).__name__)
            if attempt < MAX_ATTEMPTS:
                delay = min(600, 10 * 2 ** (attempt - 1))
                if isinstance(exc, TelegramRetryAfter):
                    delay = max(delay, exc.retry_after)
                outcome = "queued"
        finished = await asyncio.to_thread(finish, self.database, key, attempt, outcome, delay)
        if finished and outcome in ("stale", "too_large") and user in self.staff_ids:
            text = ("Заявки изменились. Обновите архив и запросите отчёт заново."
                    if outcome == "stale" else
                    "Реестр слишком большой. Сократите период или запросите только статистику.")
            try:
                await bot.send_message(user, text, request_timeout=12)
            except (TelegramAPIError, TimeoutError):
                log.warning("Report status notice unavailable")
        return True

    def enable(self, app, token):
        async def worker():
            async with Bot(token=token) as bot:
                while True:
                    try:
                        if await self.deliver(bot):
                            continue
                    except Exception as exc:
                        log.warning("Report queue unavailable (%s)", type(exc).__name__)
                    await asyncio.sleep(3)

        async def lifecycle(_app):
            task = asyncio.create_task(worker())
            try:
                yield
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        app.cleanup_ctx.append(lifecycle)

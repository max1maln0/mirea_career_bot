"""Deliver consultation notices and meeting links. The queue never copies contact data."""
import asyncio
import logging
import os
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from urllib.parse import urljoin
from uuid import UUID

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    WebAppInfo,
)
from psycopg import Error as DatabaseError

from .consultations.notices import InvalidMeetingLink, for_consultant, notice
from .consultations.reminders import enqueue
from .consultations.validation import valid_email
from .resume_builder.encryption import EncryptedDataError
from .urls import checked_https

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    host: str
    port: int
    sender: str
    user: str
    password: str = field(repr=False)

    @classmethod
    def load(cls):
        host, sender, user, password = (os.getenv("SMTP_" + key, "") for key in ("HOST", "FROM", "USER", "PASSWORD"))
        if not any((host, sender, user, password)):
            return None
        if not (host and valid_email(sender) and user and password):
            raise ValueError("Проверьте настройки SMTP в .env")
        return cls(host, int(os.getenv("SMTP_PORT") or "465"), sender, user, password)

    def send(self, recipient, text):
        if not valid_email(recipient):
            raise ValueError("Invalid recipient")
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = recipient
        message["Subject"] = "Ссылка на карьерную консультацию РТУ МИРЭА"
        message.set_content(text)
        context = ssl.create_default_context()
        if self.port == 465:
            client = smtplib.SMTP_SSL(self.host, self.port, timeout=12, context=context)
        else:
            client = smtplib.SMTP(self.host, self.port, timeout=12)
        with client:
            if self.port != 465:
                client.starttls(context=context)
            client.login(self.user, self.password)
            client.send_message(message)


def claim(database, staff_enabled=True):
    with database.pool.connection() as db:
        now = int(time.time())
        row = db.execute("""
            SELECT q.id, q.channel, q.attempts, c.id, c.owner, c.payload FROM link_outbox q
            JOIN consultations c ON c.id=q.request_id
            WHERE q.due <= %s AND (%s OR NOT (
                starts_with(q.channel, 'staff:') OR starts_with(q.channel, 'delivery:')
                OR q.channel IN ('staff_reminder', 'missing_link', 'outcome')
            ))
            ORDER BY q.due, q.id LIMIT 1 FOR UPDATE OF q SKIP LOCKED
        """, (now, staff_enabled)).fetchone()
        if row:
            db.execute("UPDATE link_outbox SET due=%s WHERE id=%s", (now + 120, row[0]))
    if row:
        # Keep the lease on a damaged message so it cannot block other recipients.
        return (*row[:3], database.privacy.item(*row[3:]))


def finish(database, key, delay, followups=()):
    # Serialize follow-ups with a link replacement or cancellation. A superseded
    # job cannot create an alert for the new appointment.
    with (database.calendar_write() if followups else database.pool.connection()) as db:
        if delay:
            row = db.execute("UPDATE link_outbox SET due=%s, attempts=attempts+1 WHERE id=%s RETURNING request_id",
                             (int(time.time()) + delay, key)).fetchone()
        else:
            row = db.execute("DELETE FROM link_outbox WHERE id=%s RETURNING request_id", (key,)).fetchone()
        if row:
            for channel in followups:
                enqueue(db, {"id": row[0]}, channel)


def keyboard(base, key, staff, *, new_dates=False):
    if not base:
        return None
    route = "/staff/requests/" if staff else "/consultations/"
    url = checked_https(urljoin(base, route + str(UUID(key)) + ("?edit=dates" if new_dates else "")))
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Выбрать новые даты" if new_dates else "Открыть заявку", web_app=WebAppInfo(url=url))
    ]])


async def deliver_one(database, bot, mail, consultant=None, base=None):
    row = await asyncio.to_thread(claim, database, bool(consultant))
    if not row:
        return False
    key, channel, attempts, item = row
    transport = channel.partition(":")[0]
    delay = 0
    followups = []
    sends_link = transport in ("telegram", "email")
    try:
        staff = for_consultant(channel)
        recipient = consultant if staff else item["_owner"]
        text = notice(item, channel)
        if text and recipient and item["_owner"] > 0:
            if transport == "email":
                if not mail:
                    raise RuntimeError("Channel unavailable")
                await asyncio.to_thread(mail.send, item["email"], text)
            else:
                markup = keyboard(base, item["id"], staff, new_dates=channel == "update:closed")
                await bot.send_message(recipient, text, reply_markup=markup,
                                       link_preview_options=LinkPreviewOptions(is_disabled=True), request_timeout=12)
    except InvalidMeetingLink:
        log.warning("Stored meeting link rejected (%s)", channel)
        followups.append("delivery:invalid")
        if transport != "email":
            followups.append("link_pending")
    except (TelegramForbiddenError, TelegramBadRequest, ValueError, KeyError, TypeError,
            smtplib.SMTPRecipientsRefused) as exc:
        log.warning("Notification rejected (%s, %s)", channel, type(exc).__name__)
        if sends_link:
            followups.append("delivery:" + transport)
    except Exception as exc:
        # Allow roughly an hour for a temporary outage. Superseded jobs are removed
        # by notify_change and time-sensitive messages are checked on each attempt.
        if sends_link and attempts == 2:
            followups.append("delivery:" + transport)
        if attempts < 12 or sends_link:
            delay = min(600, 10 * 2 ** min(attempts, 6))
            if isinstance(exc, TelegramRetryAfter):
                delay = max(delay, exc.retry_after)
        log.warning("Notification delivery failed (%s, %s)", channel, type(exc).__name__)
    await asyncio.to_thread(finish, database, key, delay, followups)
    return True


def enable_notifications(app, store, token, app_url: str | None = None):
    mail = Mail.load()
    store.channels = ("telegram", "email") if mail else ("telegram",)

    async def worker():
        async with Bot(token=token) as bot:
            while True:
                try:
                    if await deliver_one(store.database, bot, mail, store.consultant, app_url):
                        continue
                except EncryptedDataError:
                    log.error("Cannot decrypt notification record")
                except DatabaseError:
                    log.warning("Notification queue unavailable")
                await asyncio.sleep(3)

    async def lifecycle(_app):
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    app.cleanup_ctx.append(lifecycle)

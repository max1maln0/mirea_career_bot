"""Deliver consultation notices and meeting links. The queue never copies contact data."""
import asyncio
import logging
import os
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from datetime import datetime

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardMarkup, LinkPreviewOptions
from psycopg import Error as DatabaseError

from .consultations.models import MOSCOW
from .consultations.notice_cards import cabinet_button, keyboard, reference, remember, retire_one
from .consultations.notices import InvalidMeetingLink, for_consultant, notice, telegram_text
from .consultations.reminders import check_dates, enqueue
from .consultations.review import digest, finish_digest
from .consultations.validation import valid_email
from .resume_builder.encryption import EncryptedDataError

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
            SELECT q.id, q.channel, q.attempts, c.id, c.owner, c.payload,
                   EXISTS (SELECT 1 FROM link_outbox r WHERE r.request_id=c.id AND r.channel='reminder'
                           AND r.attempts=0 AND r.due>%s),
                   EXISTS (SELECT 1 FROM link_outbox r WHERE r.request_id=c.id AND r.channel='watch'
                           AND r.due<=%s)
            FROM link_outbox q
            JOIN consultations c ON c.id=q.request_id
            WHERE q.due <= %s AND (%s OR NOT (
                starts_with(q.channel, 'staff:') OR starts_with(q.channel, 'delivery:')
                OR q.channel IN ('staff_reminder', 'missing_link', 'outcome')
            ))
            ORDER BY q.due, (q.channel='watch') DESC, q.id LIMIT 1 FOR UPDATE OF q SKIP LOCKED
        """, (now, now, now, staff_enabled)).fetchone()
        if row:
            db.execute("UPDATE link_outbox SET due=%s WHERE id=%s", (now + 120, row[0]))
    if row:
        # Keep the lease on a damaged message so it cannot block other recipients.
        item = database.privacy.item(*row[3:6])
        item["_reminderPending"] = row[6]
        item["_datesElapsed"] = row[7]
        return (*row[:3], item)


def finish(database, key, delay, followups=(), card=None):
    # Serialize follow-ups with a link replacement or cancellation. A superseded
    # job cannot create an alert for the new appointment.
    with (database.calendar_write() if followups or card else database.pool.connection()) as db:
        if delay:
            row = db.execute("UPDATE link_outbox SET due=%s, attempts=attempts+1 WHERE id=%s RETURNING request_id",
                             (int(time.time()) + delay, key)).fetchone()
        else:
            row = db.execute("DELETE FROM link_outbox WHERE id=%s RETURNING request_id", (key,)).fetchone()
        if card:
            # A cancellation during send must also retire the just-delivered card.
            remember(db, database.privacy, card, superseded=not row)
        if row:
            for channel in followups:
                enqueue(db, {"id": row[0]}, channel)


async def send_digest(database, bot, consultant, base):
    now = datetime.now(MOSCOW)
    text = await asyncio.to_thread(digest, database, now)
    if not text:
        return
    delay = 0
    try:
        markup = None
        if base:
            markup = InlineKeyboardMarkup(inline_keyboard=[[cabinet_button(base, "/staff", "📋 Перейти к заявкам")]])
        await bot.send_message(consultant, telegram_text(text), parse_mode="HTML",
                               reply_markup=markup, request_timeout=12)
    except (TelegramBadRequest, TelegramForbiddenError):
        log.warning("Consultant digest rejected")
    except Exception as exc:
        delay = max(300, exc.retry_after) if isinstance(exc, TelegramRetryAfter) else 300
        log.warning("Consultant digest delayed (%s)", type(exc).__name__)
    await asyncio.to_thread(finish_digest, database, now, delay)


async def deliver_one(database, bot, mail, consultant=None, base=None):
    row = await asyncio.to_thread(claim, database, bool(consultant))
    if not row:
        return False
    key, channel, attempts, item = row
    if channel in ("watch", "watch:init"):
        await asyncio.to_thread(check_dates, database, key, item["id"],
                                initialise=channel == "watch:init", consultant=consultant)
        return True
    transport = channel.partition(":")[0]
    card = None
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
                markup = keyboard(base, item, channel)
                sent = await bot.send_message(recipient, telegram_text(text), parse_mode="HTML", reply_markup=markup,
                                              link_preview_options=LinkPreviewOptions(is_disabled=True), request_timeout=12)
                card = reference(item, channel, recipient, sent.message_id)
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
    await asyncio.to_thread(finish, database, key, delay, followups, card)
    return True


def enable_notifications(app, store, token, app_url: str | None = None):
    mail = Mail.load()
    store.channels = ("telegram", "email") if mail else ("telegram",)

    async def worker():
        async with Bot(token=token) as bot:
            next_digest = 0
            while True:
                try:
                    if store.consultant and time.monotonic() >= next_digest:
                        next_digest = time.monotonic() + 60
                        await send_digest(store.database, bot, store.consultant, app_url)
                    delivered = await deliver_one(store.database, bot, mail, store.consultant, app_url)
                    retired = await retire_one(store.database, bot, app_url)
                    if delivered or retired:
                        continue
                except EncryptedDataError:
                    log.error("Cannot decrypt notification record")
                except DatabaseError:
                    log.warning("Notification queue unavailable")
                except Exception as exc:
                    log.error("Notification worker error (%s)", type(exc).__name__)
                await asyncio.sleep(3)

    async def lifecycle(_app):
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    app.cleanup_ctx.append(lifecycle)

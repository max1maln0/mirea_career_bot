"""Deliver consultation notices and meeting links. The queue never copies contact data."""
import asyncio
import os
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardMarkup, LinkPreviewOptions

from mirea_career.runtime_logs import emit
from .consultations.delivery import claim, cleanup_counts, current, finish
from .consultations.models import MOSCOW
from .consultations.notice_cards import (
    cabinet_button,
    keyboard,
    reference,
    retire_one,
)
from .consultations.notices import (
    InvalidMeetingLink,
    for_consultant,
    notice,
    telegram_text,
)
from .consultations.reminders import check_dates
from .consultations.review import digest, finish_digest
from .consultations.validation import valid_email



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
        emit("digest.rejected")
    except Exception as exc:  # noqa: BLE001 - retry without logging Telegram response bodies
        delay = max(300, exc.retry_after) if isinstance(exc, TelegramRetryAfter) else 300
        emit("digest.retry", error=exc, retry_after_s=delay)
    await asyncio.to_thread(finish_digest, database, now, delay)


async def deliver_one(database, bot, mail, consultant=None, base=None, *, email=False):
    job = await asyncio.to_thread(claim, database, bool(consultant), email=email)
    if not job:
        return False
    channel = job.channel
    if channel in ("watch", "watch:init"):
        await asyncio.to_thread(check_dates, database, job, consultant=consultant)
        return True
    item = await asyncio.to_thread(current, database, job)
    if not item:
        return True
    attempts = job.attempts
    outcome = "failed"
    transport = channel.partition(":")[0]
    card = None
    delay = 0
    followups = []
    info = {"channel": "email" if transport == "email" else "telegram", "attempt": attempts + 1}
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
                # The meeting may have ended while Telegram was accepting the button.
                linked = bool(markup and any(button.url for row in markup.inline_keyboard for button in row))
                card = reference(item, channel, recipient, sent.message_id, linked=linked)
            outcome = "sent"
        else:
            outcome = "skipped"
    except InvalidMeetingLink:
        emit("notice.invalid_link", **info)
        followups.append("delivery:invalid")
        if transport != "email":
            followups.append("link_pending")
    except (TelegramForbiddenError, TelegramBadRequest, ValueError, KeyError, TypeError,
            smtplib.SMTPRecipientsRefused) as exc:
        emit("notice.rejected", error=exc, **info)
        if sends_link:
            followups.append("delivery:" + transport)
    except Exception as exc:  # noqa: BLE001 - transport failures are retried without logging payloads
        # Allow roughly an hour for a temporary outage. Superseded jobs are removed
        # by notify_change and time-sensitive messages are checked on each attempt.
        if sends_link and attempts == 2:
            followups.append("delivery:" + transport)
        if attempts < 12 or sends_link:
            delay = min(600, 10 * 2 ** min(attempts, 6))
            if isinstance(exc, TelegramRetryAfter):
                delay = max(delay, exc.retry_after)
        emit("notice.retry" if delay else "notice.failed", error=exc, retry_after_s=delay, **info)
    await asyncio.to_thread(finish, database, job, "retry" if delay else outcome, delay, followups, card)
    if outcome == "sent" and attempts:
        emit("notice.recovered", **info)
    return True


def enable_notifications(workers, store, app_url: str | None = None):
    mail = Mail.load()
    store.channels = ("telegram", "email") if mail else ("telegram",)
    next_digest = next_cleanup = 0

    async def telegram(bot):
        return await deliver_one(store.database, bot, None, store.consultant, app_url)

    async def email(bot):
        return await deliver_one(store.database, bot, mail, store.consultant, app_url, email=True)

    async def maintenance(bot):
        nonlocal next_digest, next_cleanup
        now = time.monotonic()
        if now >= next_cleanup:
            await asyncio.to_thread(cleanup_counts, store.database)
            next_cleanup = now + 3600
        if store.consultant and now >= next_digest:
            next_digest = now + 60
            await send_digest(store.database, bot, store.consultant, app_url)
        return await retire_one(store.database, bot, app_url)

    workers.add("telegram", telegram)
    workers.add("notice-cards", maintenance)
    if mail:
        workers.add("smtp", email, max_idle=120)

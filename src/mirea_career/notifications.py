"""Deliver consultation notices and meeting links. The queue never copies contact data."""
import asyncio
import json
import logging
import os
import smtplib
import sqlite3
import ssl
import time
from contextlib import closing
from dataclasses import dataclass, field
from urllib.parse import urljoin
from uuid import UUID
from email.message import EmailMessage

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, WebAppInfo

from .consultations.notices import for_consultant, notice
from .consultations.validation import valid_email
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


def claim(path, staff_enabled=True):
    with closing(sqlite3.connect(path)) as db, db:
        # A student-only pilot must leave pending consultant messages in the queue.
        db.create_function("for_consultant", 1, for_consultant)
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        row = db.execute("""
            SELECT q.id, q.channel, q.attempts, c.payload FROM link_outbox q
            JOIN consultations c ON c.id=q.request_id
            WHERE q.due <= ? AND (? OR NOT for_consultant(q.channel))
            ORDER BY q.due, q.id LIMIT 1
        """, (now, staff_enabled)).fetchone()
        if row:
            db.execute("UPDATE link_outbox SET due=? WHERE id=?", (now + 120, row[0]))
        return row


def finish(path, key, delay):
    with closing(sqlite3.connect(path)) as db, db:
        if delay:
            db.execute("UPDATE link_outbox SET due=?, attempts=attempts+1 WHERE id=?",
                       (int(time.time()) + delay, key))
        else:
            db.execute("DELETE FROM link_outbox WHERE id=?", (key,))


def keyboard(base, key, staff, *, new_dates=False):
    if not base:
        return None
    route = "/staff/requests/" if staff else "/consultations/"
    url = checked_https(urljoin(base, route + str(UUID(key)) + ("?edit=dates" if new_dates else "")))
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Выбрать новые даты" if new_dates else "Открыть заявку", web_app=WebAppInfo(url=url))
    ]])


async def deliver_one(path, bot, mail, consultant=None, base=None):
    row = await asyncio.to_thread(claim, path, bool(consultant))
    if not row:
        return False
    key, channel, attempts, raw = row
    transport = channel.partition(":")[0]
    delay = 0
    try:
        item = json.loads(raw)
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
    except (TelegramForbiddenError, TelegramBadRequest, ValueError, KeyError, TypeError,
            smtplib.SMTPRecipientsRefused) as exc:
        log.warning("Notification rejected (%s, %s)", channel, type(exc).__name__)
    except Exception as exc:
        # Allow roughly an hour for a temporary outage. Superseded jobs are removed
        # by notify_change and time-sensitive messages are checked on each attempt.
        if attempts < 12 or transport in ("telegram", "email"):
            delay = min(600, 10 * 2 ** min(attempts, 6))
            if isinstance(exc, TelegramRetryAfter):
                delay = max(delay, exc.retry_after)
        log.warning("Notification delivery failed (%s, %s)", channel, type(exc).__name__)
    await asyncio.to_thread(finish, path, key, delay)
    return True


def enable_notifications(app, store, token, app_url=None):
    mail = Mail.load()
    store.channels = ("telegram", "email") if mail else ("telegram",)

    async def worker():
        async with Bot(token=token) as bot:
            while True:
                try:
                    base = app_url() if app_url else None
                    # A reconnecting pilot tunnel must not delay time-sensitive messages.
                    # keyboard() omits the Mini App button until a URL is available.
                    if await deliver_one(store.path, bot, mail, store.consultant, base):
                        continue
                except sqlite3.Error:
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

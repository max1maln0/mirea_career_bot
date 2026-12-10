"""Deliver confirmed online meeting links. The queue never copies contact data."""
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
from datetime import datetime
from email.message import EmailMessage

from aiogram import Bot
from aiogram.types import LinkPreviewOptions

from .consultations.models import MOSCOW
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


def claim(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        row = db.execute("""
            SELECT q.id, q.channel, q.attempts, c.payload FROM link_outbox q
            JOIN consultations c ON c.id=q.request_id
            WHERE q.due <= ? ORDER BY q.due, q.id LIMIT 1
        """, (now,)).fetchone()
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


async def deliver_one(path, bot, mail):
    row = await asyncio.to_thread(claim, path)
    if not row:
        return False
    key, channel, attempts, raw = row
    item = json.loads(raw)
    meeting = item.get("meeting") or {}
    delay = 0
    if channel in ("update", "reminder"):
        now = datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")
        text = ""
        if channel == "reminder":
            if meeting and meeting["date"] + meeting["from"] > now:
                text = f"Напоминание о карьерной консультации. Начало в {meeting['from']} МСК."
        else:
            text = {"scheduled": "Консультация назначена.", "needs_reply": "Консультант предложил новое время.",
                    "cancelled": "Консультация отменена."}.get(item["status"], "")
        if text:
            try:
                await bot.send_message(item["_owner"], text + " Подробности в разделе «Консультации» мини-приложения.",
                                       request_timeout=12)
            except Exception as exc:
                if attempts < 5:
                    delay = min(600, 10 * 2 ** attempts)
                log.warning("Status delivery failed (%s).", type(exc).__name__)
    elif (meeting.get("format") == "online" and meeting.get("location")
            and meeting["date"] + meeting["to"] > datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")):
        try:
            link = checked_https(meeting["location"])
            day = datetime.fromisoformat(meeting["date"]).strftime("%d.%m.%Y")
            text = (f"Карьерная консультация РТУ МИРЭА\n{day}, {meeting['from']}–{meeting['to']} (МСК)\n\n"
                    f"Актуальная ссылка для подключения\n{link}")
            if channel == "telegram":
                await bot.send_message(item["_owner"], text, link_preview_options=LinkPreviewOptions(is_disabled=True),
                                       request_timeout=12)
            elif channel == "email" and mail:
                await asyncio.to_thread(mail.send, item["email"], text)
            else:
                raise RuntimeError("Channel unavailable")
        except Exception as exc:
            delay = min(600, 10 * 2 ** min(attempts, 6))
            log.warning("Link delivery failed (%s, %s). Retrying.", channel, type(exc).__name__)
    await asyncio.to_thread(finish, path, key, delay)
    return True


def enable_notifications(app, store, token):
    mail = Mail.load()
    store.channels = ("telegram", "email") if mail else ("telegram",)

    async def worker():
        async with Bot(token=token) as bot:
            while True:
                try:
                    if await deliver_one(store.path, bot, mail):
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

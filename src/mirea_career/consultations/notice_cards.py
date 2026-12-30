"""Telegram actions and best-effort retirement of superseded consultation cards."""
import asyncio
import time
from dataclasses import dataclass
from urllib.parse import urljoin
from uuid import UUID, uuid4

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from mirea_career.runtime_logs import emit
from ..urls import checked_https
from .notices import STAFF_CHOICES, for_consultant, join_url
from .review import Calendar, choices, timestamp


LABELS = {
    "staff:create": "📋 Рассмотреть заявку",
    "staff:times": "📅 Посмотреть варианты",
    "staff:reschedule": "📅 Рассмотреть перенос",
    "update:create": "📋 Открыть заявку",
    "update:offer": "📅 Рассмотреть предложение",
    "update:respond": "📅 Ответить консультанту",
    "update:closed": "📅 Выбрать новые даты",
    "update:elapsed": "📅 Выбрать новые даты",
    "missing_link": "🔗 Добавить ссылку",
    "delivery:invalid": "🔗 Заменить ссылку",
    "outcome": "📝 Указать результат",
}


def cabinet_button(base, path, text):
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=checked_https(urljoin(base, path))))


def request_button(base, key, staff, label="📋 Открыть заявку", *, dates=False):
    route = "/staff/requests/" if staff else "/consultations/"
    key = key if isinstance(key, UUID) else UUID(key)
    return cabinet_button(base, route + str(key) + ("?edit=dates" if dates else ""), label)


def keyboard(base, item, channel):
    rows = []
    link = join_url(item, channel)
    if link:
        rows.append([InlineKeyboardButton(text="💻 Подключиться к встрече", url=link)])
    if base:
        staff = for_consultant(channel)
        if channel in ("update:cancel", "update:withdraw"):
            rows.append([cabinet_button(base, "/request", "📅 Записаться повторно")])
        rows.append([request_button(base, item["id"], staff, LABELS.get(channel, "📋 Открыть заявку"),
                                    dates=channel in ("update:closed", "update:elapsed"))])
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


@dataclass(frozen=True, repr=False)
class Card:
    request_id: str
    kind: str
    channel: str
    data: dict
    original: dict | list | None
    requested: list | None = None


def reference(item, channel, recipient, message_id, *, linked=None) -> Card | None:
    windows = None
    if channel in ("update:offer", "update:respond"):
        kind, until = "proposal", timestamp(item["proposal"], "from")
    elif channel in ("update:closed", "update:elapsed"):
        kind, until = "dates", int(time.time()) + 30 * 86400
    elif (channel in STAFF_CHOICES or channel == "update:reschedule"
          or channel in ("update:expired", "staff:expired") and item.get("rescheduleOptions")):
        kind = "options"
        windows = item.get("_availableWindows", item.get("rescheduleOptions") or item["intervals"])
        now = time.time()
        until = min((end for s in windows if (end := timestamp(s, "to")) > now), default=0)
        if item.get("meeting") and (end := timestamp(item["meeting"], "to")) > now:
            until = min(end, until)
    elif item.get("meeting") and (
        channel.startswith(("telegram", "delivery:"))
        or channel in ("update:confirm", "update:accept", "update:move", "update:kept", "reminder",
                       "staff_reminder", "staff:accept", "staff:move", "staff:kept", "missing_link", "link_pending")
    ):
        kind, until = "meeting", timestamp(item["meeting"], "to")
    else:
        return
    data = {"recipient": recipient, "message": message_id, "until": until,
            "staff": for_consultant(channel), "linked": bool(join_url(item, channel)) if linked is None else linked}
    if kind == "meeting":
        data["editLink"] = channel in ("missing_link", "delivery:invalid")
    if kind == "options":
        data["reschedule"] = bool(item.get("rescheduleOptions"))
    return Card(item["id"], kind, channel, data, windows if kind == "options" else item.get(kind),
                choices(item) if channel in STAFF_CHOICES else None)


def remember(db, privacy, card: Card, superseded: bool):
    """Only store the encrypted reference. The original slot never goes into notice_cards."""
    if not superseded and card.kind == "options" and card.channel in STAFF_CHOICES:
        # Recheck the full request, including windows freed during delivery.
        slots = card.requested or card.original
        calendar = Calendar(db, privacy, slots)
        superseded = list(calendar.windows(card.request_id, slots)) != card.original
    if not superseded and card.kind == "meeting":
        # A link can change while Telegram is accepting the reminder.
        row = db.execute("SELECT id, owner, payload FROM consultations WHERE id=%s", (card.request_id,)).fetchone()
        superseded = not row or privacy.item(*row).get("meeting") != card.original
        # A late confirmation already includes the appointment. Do not send an
        # overdue reminder immediately afterwards when the server comes back.
        if not superseded and (card.channel.startswith("telegram") or card.channel in (
            "update:confirm", "update:accept", "update:move", "update:kept", "staff:accept", "staff:move", "staff:kept",
        )):
            reminder = "staff_reminder" if card.data["staff"] else "reminder"
            db.execute("DELETE FROM link_outbox WHERE request_id=%s AND channel=%s AND due<=%s",
                       (card.request_id, reminder, int(time.time())))
    if not superseded and card.kind == "proposal":
        # Suppress a reminder that was already due when the offer reached Telegram.
        db.execute("""DELETE FROM link_outbox WHERE request_id=%s AND channel='update:respond'
                      AND due<=%s""", (card.request_id, int(time.time())))
    key = uuid4()
    payload = privacy.pack(f"notice:{key}:{card.request_id}:{card.kind}", card.data)
    db.execute("INSERT INTO notice_cards (id, request_id, kind, payload, due) VALUES (%s,%s,%s,%s,%s)",
               (key, card.request_id, card.kind, payload, 0 if superseded else card.data["until"]))


def claim_card(database):
    now = int(time.time())
    with database.pool.connection() as db:
        return db.execute("""
            UPDATE notice_cards SET due=%s, attempts=attempts+1
            WHERE id=(SELECT id FROM notice_cards WHERE due<=%s ORDER BY due, id
                      LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING id, request_id, kind, payload, attempts
        """, (now + 120, now)).fetchone()


def finish_card(database, key, attempt, delay):
    with database.pool.connection() as db:
        if delay:
            db.execute("UPDATE notice_cards SET due=%s WHERE id=%s AND attempts=%s",
                       (int(time.time()) + delay, key, attempt))
        else:
            db.execute("DELETE FROM notice_cards WHERE id=%s AND attempts=%s", (key, attempt))


async def retire_one(database, bot, base):
    job = await asyncio.to_thread(claim_card, database)
    if not job:
        return False
    key, request_id, kind, payload, attempt = job
    delay = 0
    try:
        data = database.privacy.unpack(f"notice:{key}:{request_id}:{kind}", payload)
        expired = data["until"] <= time.time()
        markup = None
        if base:
            markup = InlineKeyboardMarkup(inline_keyboard=[[request_button(base, request_id, data["staff"])]])
        args = {
            "chat_id": data["recipient"], "message_id": data["message"],
            "reply_markup": markup, "request_timeout": 12,
        }
        if expired and kind == "meeting":
            # Older references lack editLink. Their staff buttons may also need retiring.
            if data["linked"] or data.get("editLink", data["staff"]):
                await bot.edit_message_reply_markup(**args)
        elif not (expired and kind == "dates"):
            if kind == "proposal":
                text = "ℹ️ Предложение больше не актуально."
            elif kind == "dates":
                text = "ℹ️ Варианты времени обновлены."
            elif kind == "options":
                text = ("ℹ️ Сообщение о переносе устарело." if data.get("reschedule")
                        else "ℹ️ Список вариантов времени устарел.")
            elif data["linked"]:
                text = "ℹ️ Ссылка больше не актуальна."
            else:
                text = "ℹ️ Данные встречи изменились."
            try:
                await bot.edit_message_text(text + "\nТекущий статус — в заявке.", **args)
            except TelegramBadRequest:
                # The text might no longer be editable. Try removing the obsolete action.
                await bot.edit_message_reply_markup(**args)
    except (TelegramBadRequest, TelegramForbiddenError):
        emit("notice.expired")
    except Exception as exc:  # noqa: BLE001 - retry one card without exposing its contents
        emit("notice.update", error=exc)
        if attempt < 8:
            delay = min(600, 5 * 2 ** attempt)
            if isinstance(exc, TelegramRetryAfter):
                delay = max(delay, exc.retry_after)
    await asyncio.to_thread(finish_card, database, key, attempt, delay)
    return True

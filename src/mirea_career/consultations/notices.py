"""Consultation notifications. Keep names, private notes and attachments in the cabinet."""
from datetime import datetime, timedelta
from html import escape

from ..urls import checked_https
from .models import MOSCOW
from .workflow import current_item

MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня",
          "июля", "августа", "сентября", "октября", "ноября", "декабря")
DAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
FORMATS = {"online": "💻 Онлайн", "in_person": "📍 Очно", "any": "💬 Любой формат"}
STAFF_CHOICES = ("staff:create", "staff:times", "staff:reschedule")


class InvalidMeetingLink(ValueError):
    """The stored meeting URL cannot be included in an outgoing notice."""


def meeting_link(slot):
    value = slot.get("location")
    try:
        if isinstance(value, str):
            return checked_https(value)
    except ValueError:
        pass
    raise InvalidMeetingLink


def telegram_text(text):
    # Only the first line is a trusted heading. Escape all fields, including cancellation reasons.
    heading, _, body = text.partition("\n")
    return f"<b>{escape(heading)}</b>\n\n{escape(body.strip())}"


def day_label(slot):
    day = datetime.fromisoformat(slot["date"])
    return f"{day.day} {MONTHS[day.month - 1]}, {DAYS[day.weekday()]}"


def when(slot):
    return f"📅 {day_label(slot)}\n🕐 {slot['from']}–{slot['to']} · МСК"


def describe(slot):
    place = "💻 Онлайн" if slot["format"] == "online" else "📍 " + slot["location"]
    return when(slot) + "\n" + place


def meeting_details(item, slot):
    topic = item.get("topic")
    return describe(slot) + (f"\n💼 {topic}" if topic else "")


def remaining_windows(item, moment):
    # The booking form requires a start strictly later than the current minute.
    earliest = (moment + timedelta(minutes=1)).strftime("%Y-%m-%d%H:%M")
    slots = item.get("_availableWindows", item.get("rescheduleOptions") or item["intervals"])
    return [{**s, "from": max(earliest, s["date"] + s["from"])[10:]}
            for s in slots if s["date"] + s["to"] > earliest]


def choices(slots):
    dates = [f"• {day_label(s)} · {s['from']}–{s['to']}" for s in slots[:6]]
    if len(slots) > len(dates):
        dates.append("Остальные варианты — в заявке.")
    return "Варианты студента · МСК\n" + "\n".join(dates)


def for_consultant(channel):
    return channel.startswith(("staff:", "delivery:")) or channel in ("staff_reminder", "missing_link", "outcome")


def active_meeting(item, now):
    slot = item.get("meeting")
    return (slot and item["status"] != "cancelled" and not item.get("outcome")
            and slot["date"] + slot["to"] > now)


def join_url(item, channel):
    slot = item.get("meeting")
    if ((channel.startswith("telegram") or channel in ("reminder", "staff_reminder"))
            and active_meeting(item, datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M"))
            and slot["format"] == "online" and slot.get("location")):
        return meeting_link(slot)


def notice(item, channel):
    moment = datetime.now(MOSCOW)
    now = moment.strftime("%Y-%m-%d%H:%M")
    offered = item.get("proposal")
    item = current_item(item, now)
    slot = item.get("meeting")
    proposal = item.get("proposal")
    active = active_meeting(item, now)
    staff = for_consultant(channel)
    transport, _, kind = channel.partition(":")
    waiting = "\n\nДобавьте ссылку для студента." if staff else (
        "\n\nПришлём ссылку отдельным сообщением, как только консультант её добавит."
    )
    previous = "\n\nДо согласования переноса действует прежняя запись\n" + describe(slot) if active else ""
    if transport == "delivery" or channel == "link_pending":
        if not active or slot["format"] != "online" or not slot.get("location"):
            return None
        if kind == "invalid" or channel == "link_pending":
            try:
                meeting_link(slot)
            except InvalidMeetingLink:
                pass
            else:
                return None
            if staff:
                body = "⚠️ Ссылка не прошла проверку\nОткройте заявку и замените ссылку на встречу."
            else:
                body = "📅 Онлайн-консультация назначена\nПришлём ссылку, когда консультант её обновит."
        else:
            destination = "по электронной почте" if kind == "email" else "в Telegram"
            body = (f"⚠️ Не удалось отправить ссылку {destination}\n"
                    "Свяжитесь со студентом и уточните, получил ли он ссылку.")
        return f"{body}\n\n{when(slot)}"
    if transport in ("telegram", "email"):
        if not active or slot["format"] != "online" or not slot.get("location"):
            return None
        link = meeting_link(slot)
        heading = {
            "move": "🔄 Консультация перенесена",
            "link": "🔗 Ссылка на консультацию",
            "replace": "🔗 Ссылка на консультацию обновлена",
        }.get(kind, "✅ Консультация назначена")
        body = f"{heading}\n{meeting_details(item, slot)}"
        if transport == "email":
            return f"{body}\n\nСсылка для подключения\n{link}"
        if item.get("_reminderPending") and kind not in ("link", "replace"):
            body += "\n\nНапомним о встрече за час."
        return body
    if channel == "update":  # Pending jobs from the previous release.
        event = {"scheduled": "confirm", "needs_reply": "offer", "cancelled": "cancel"}.get(item["status"])
    else:
        event = channel.split(":")[-1]
    if item.get("_datesElapsed") and event in ("create", "times", "reschedule", "expired"):
        # After downtime the date check will send the current action instead.
        return None
    if event in ("create", "times", "reschedule"):
        if item.get("needsNewDates") or proposal or item.get("outcome"):
            return None
        if event == "reschedule":
            if item["status"] != "scheduled" or not slot or not item.get("rescheduleOptions"):
                return None
        elif item["status"] != "in_review":
            return None
        if staff:
            windows = remaining_windows(item, moment)
            if not windows:
                return None
    if event in ("reminder", "staff_reminder"):
        if not active or slot["date"] + slot["from"] <= now:
            return None
        body = "⏰ Скоро карьерная консультация\n" + meeting_details(item, slot)
        if slot["format"] == "online" and not slot.get("location"):
            body += waiting
    elif event == "missing_link":
        if not active or slot["format"] != "online" or slot.get("location"):
            return None
        body = "🔗 Добавьте ссылку на встречу\n" + when(slot) + "\n\nСтудент пока не получил ссылку."
    elif event == "outcome":
        if not slot or active or item.get("outcome"):
            return None
        body = "📝 Укажите итог консультации\n" + when(slot)
        if proposal or item.get("rescheduleOptions"):
            body += "\n\nПеренос не согласован. Если встреча состоялась, сохраните итог. Иначе можно согласовать новое время."
        else:
            body += "\n\nОтметьте в заявке, состоялась ли встреча."
    elif event == "expired":
        if not offered or proposal or item.get("outcome"):
            return None
        body = ("⌛ Студент не подтвердил время" if staff else
                "⌛ Время для подтверждения истекло") + "\n" + when(offered)
        if active:
            body += "\n\nПрежняя запись остаётся в силе\n" + describe(slot)
        if item.get("rescheduleOptions"):
            body += ("\nРассмотрите запрос на перенос в карточке." if staff else
                     "\nЗапрос на перенос остаётся у консультанта.")
        elif not slot:
            body += ("\nПредложите другое время в карточке заявки." if staff else
                     "\nЗаявка на рассмотрении. Можно обновить удобные даты.")
        elif not active and staff and offered["date"] + offered["from"] >= slot["date"] + slot["to"]:
            body += "\nУкажите итог первоначальной встречи в карточке."
    elif event in ("closed", "elapsed"):
        if not item.get("needsNewDates") or proposal or item.get("outcome"):
            return None
        if staff:
            body = "📅 Нужны новые даты\nВсе варианты студента прошли или стали недоступны."
        else:
            heading = "📅 Изменился график консультаций" if event == "closed" else "📅 Обнови даты консультации"
            body = (heading + "\nВсе выбранные варианты уже недоступны. Заявка сохранена.\n\n"
                    "Выбери хотя бы два рабочих дня и укажи удобное время.")
        body += previous
    elif event == "create":
        if staff:
            body = "📥 Новая заявка на консультацию"
        else:
            body = "📨 Заявка отправлена"
        body += f"\n💼 {item['topic']}\n{FORMATS[item['format']]}\n\n"
        body += choices(windows) if staff else "Консультант подтвердит встречу или предложит другое время."
    elif event in ("offer", "respond"):
        if not proposal:
            return None
        heading = "🗓 Консультант предложил время" if event == "offer" else "⏳ Подтверди время консультации"
        body = (heading + "\n" + meeting_details(item, proposal) +
                "\n\nПодтверди встречу до её начала или предложи другие даты." + previous)
    elif event == "move_closed":
        if (not slot or not item.get("outcome") or item["status"] != "scheduled"
                or proposal or item.get("rescheduleOptions") or slot["date"] + slot["to"] > now):
            return None
        body = ("📋 Запрос на перенос закрыт\n" + when(slot) +
                "\n\nКонсультант указал итог встречи. Новое время не назначено. Подробности — в заявке.")
    elif event in ("confirm", "accept", "move", "kept"):
        if not active:
            return None
        heading = "Студент подтвердил встречу" if staff else "Консультация назначена"
        if event == "move":
            heading = "Студент подтвердил перенос" if staff else "Консультация перенесена"
        elif event == "kept":
            heading = "Время встречи осталось прежним"
        body = f"✅ {heading}\n" + meeting_details(item, slot)
        if slot["format"] == "online" and not slot.get("location"):
            body += waiting
        if not staff and item.get("_reminderPending"):
            body += "\n\nНапомним о встрече за час."
    elif event in ("times", "reschedule"):
        if event == "reschedule":
            body = "🔄 Студент запросил перенос" if staff else "🔄 Запрос на перенос отправлен"
            body += previous
        else:
            body = "📅 Студент предложил другие даты" if staff else "📅 Новые даты отправлены"
        if staff:
            body += "\n\n" + choices(windows)
        elif not previous:
            body += "\nКонсультант рассмотрит предложенные варианты."
    elif event in ("cancel", "withdraw"):
        body = "❌ Студент отменил заявку" if staff else "❌ Заявка отменена"
        if not staff and event == "cancel" and item.get("_cancelledMeeting"):
            body = "❌ Консультация отменена"
        if item.get("_cancelledMeeting"):
            body += "\n" + when(item["_cancelledMeeting"])
        if item.get("cancellationReason"):
            body += "\n\nПричина отмены\n" + item["cancellationReason"]
        if not staff:
            body += "\n\nМожно подать новую заявку на удобное время."
    else:
        return None
    if staff:
        body += "\n\nЗаявка №" + item["id"][:8].upper()
    return body

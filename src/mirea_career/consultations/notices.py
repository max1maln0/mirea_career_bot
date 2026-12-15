"""Plain text only. Contacts, notes, resumes and proposed links stay in the cabinet."""
from datetime import datetime

from ..urls import checked_https
from .models import MOSCOW
from .workflow import current_item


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


def when(slot):
    day = datetime.fromisoformat(slot["date"]).strftime("%d.%m.%Y")
    return f"📅 {day}, {slot['from']}–{slot['to']} (МСК)"


def describe(slot):
    place = "💻 Онлайн" if slot["format"] == "online" else "📍 Очно · " + slot["location"]
    return when(slot) + "\n" + place


def choices(item, now):
    slots = item.get("rescheduleOptions") or item["intervals"]
    dates = [when(slot) for slot in slots if slot["date"] + slot["from"] > now]
    if not dates:
        return "Предложите новое время в карточке заявки."
    mode = {"online": "Онлайн", "in_person": "Очно", "any": "Любой формат"}[item["format"]]
    return mode + "\n" + "\n".join(dates)


def for_consultant(channel):
    return channel.startswith(("staff:", "delivery:")) or channel in ("staff_reminder", "missing_link", "outcome")


def notice(item, channel):
    now = datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")
    offered = item.get("proposal")
    item = current_item(item, now)
    slot = item.get("meeting")
    proposal = item.get("proposal")
    active = slot and not item.get("outcome") and slot["date"] + slot["to"] > now
    staff = for_consultant(channel)
    title = "Заявка №" + item["id"][:8].upper()
    transport, _, kind = channel.partition(":")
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
                body = ("⚠️ Ссылка не прошла проверку и не отправлена студенту.\n"
                        "Откройте заявку и замените ссылку на встречу.")
            else:
                body = ("📅 Онлайн-консультация назначена.\n"
                        "Ссылку для подключения пришлём отдельно, когда консультант её обновит.")
        else:
            destination = "по электронной почте" if kind == "email" else "в Telegram"
            body = (f"⚠️ Не удалось отправить ссылку студенту {destination}.\n"
                    "Свяжитесь со студентом и уточните, получил ли он ссылку.")
        return f"{body}\n\n{when(slot)}\n{title}"
    if transport in ("telegram", "email"):
        if not active or slot["format"] != "online" or not slot.get("location"):
            return None
        link = meeting_link(slot)
        heading = {"move": "Консультация перенесена", "link": "Ссылка на онлайн-консультацию"}.get(
            kind, "Онлайн-консультация подтверждена")
        return f"✅ {heading}\n{title}\n{when(slot)}\n\nАктуальная ссылка для подключения\n{link}"
    if channel == "update":  # Pending jobs from the previous release.
        event = {"scheduled": "confirm", "needs_reply": "offer", "cancelled": "cancel"}.get(item["status"])
    else:
        event = channel.split(":")[-1]
    if event in ("reminder", "staff_reminder"):
        if not active or slot["date"] + slot["from"] <= now:
            return None
        body = "⏰ Скоро карьерная консультация\n" + describe(slot)
        if slot["format"] == "online":
            if not slot.get("location"):
                body += "\nДобавьте ссылку для студента." if staff else "\nПришлём ссылку, когда её добавит консультант."
            elif not staff:
                body += "\n\nПодключиться к встрече\n" + meeting_link(slot)
    elif event == "missing_link":
        if not active or slot["format"] != "online" or slot.get("location"):
            return None
        body = "🔗 Добавьте ссылку на онлайн-консультацию\n" + when(slot)
    elif event == "outcome":
        if not slot or active or item.get("outcome") or proposal or item.get("rescheduleOptions"):
            return None
        body = "📝 Время консультации закончилось\n" + when(slot) + "\nУкажите итог встречи в карточке."
    elif event == "expired":
        if not offered or proposal or item.get("outcome"):
            return None
        body = ("⌛ Студент не подтвердил предложенное время" if staff else
                "⌛ Время для подтверждения истекло") + "\n" + when(offered)
        if active:
            body += "\n\nПрежняя запись остаётся в силе\n" + describe(slot)
        if item.get("rescheduleOptions"):
            body += ("\nРассмотрите запрос на перенос в карточке." if staff else
                     "\nЗапрос на перенос остаётся у консультанта.")
        elif not slot:
            body += ("\nПредложите другое время в карточке заявки." if staff else
                     "\nЗаявка остаётся на рассмотрении. Можно обновить удобные даты.")
        elif not active and staff and offered["date"] + offered["from"] >= slot["date"] + slot["to"]:
            body += "\nУкажите итог первоначальной встречи в карточке."
    elif event == "closed":
        if not item.get("needsNewDates") or proposal or item.get("outcome"):
            return None
        body = ("📅 Изменился график консультаций\n\n"
                "Все выбранные варианты времени стали недоступны. Заявка сохранена. "
                "Выберите в ней хотя бы два новых рабочих дня.")
        if active:
            body += "\n\nДо согласования переноса действует прежняя запись\n" + describe(slot)
    elif event == "create":
        body = ("📥 Новая заявка на консультацию\n" + item["topic"] + "\n\n" + choices(item, now) if staff else
                "📨 Заявка принята\nКонсультант рассмотрит её и согласует с вами время.")
    elif event == "offer":
        if not proposal or proposal["date"] + proposal["from"] <= now:
            return None
        body = ("🗓 Консультант предложил время\n" + describe(proposal) +
                "\nПодтвердите встречу до её начала или предложите другие даты.")
        if active:
            body += "\n\nДо подтверждения действует прежняя запись\n" + describe(slot)
    elif event in ("confirm", "accept", "move"):
        if not active:
            return None
        heading = "Студент подтвердил встречу" if staff else "Консультация назначена"
        if event == "move":
            heading = "Студент подтвердил перенос" if staff else "Консультация перенесена"
        body = f"✅ {heading}\n" + describe(slot)
        if slot["format"] == "online" and not slot.get("location"):
            body += "\nДобавьте ссылку для студента." if staff else "\nКак только консультант добавит ссылку, бот отправит её вам."
    elif event in ("times", "reschedule"):
        if event == "reschedule":
            body = "🔄 Студент запросил перенос" if staff else "🔄 Запрос на перенос отправлен"
            if active:
                body += "\nДо согласования действует прежняя запись.\n" + describe(slot)
        else:
            body = "📅 Студент предложил другие даты" if staff else "📅 Новые даты отправлены консультанту"
        if staff:
            body += "\n\nНовые варианты студента\n" + choices(item, now)
    elif event in ("cancel", "withdraw"):
        body = "❌ Студент отменил заявку" if staff else "❌ Вы отменили заявку" if event == "withdraw" else "❌ Консультация отменена"
        if item.get("_cancelledMeeting"):
            body += "\n" + when(item["_cancelledMeeting"])
        if item.get("cancellationReason"):
            body += "\nПричина отмены — " + item["cancellationReason"]
    else:
        return None
    return body + "\n\n" + title

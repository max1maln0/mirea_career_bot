from collections.abc import Iterable
from datetime import datetime

from .errors import Problem
from .models import MOSCOW, Appointment, Change


def current_item(item: dict, now: str | None = None) -> dict:
    """Unaccepted proposals expire at the start time. Keep any existing booking."""
    proposal = item.get("proposal")
    if not proposal or proposal["date"] + proposal["from"] > (now or datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")):
        return item
    result = item.copy()
    result.pop("proposal")
    result.pop("_proposal", None)
    result["status"] = "scheduled" if item.get("meeting") else "in_review"
    return result


def same_slot(first: dict | None, second: dict | None) -> bool:
    """A changed connection link alone does not move a consultation."""
    return first is not None and second is not None and all(
        first[key] == second[key] for key in ("date", "from", "to", "format")
    )


def check_availability(others: Iterable[dict], slot: dict) -> None:
    """All administrators manage the same consultant's calendar."""
    for other in others:
        other = current_item(other)
        for key in ("meeting", "proposal"):
            busy = other.get(key)
            if not busy or busy["date"] != slot["date"]:
                continue
            if busy["from"] < slot["to"] and slot["from"] < busy["to"]:
                raise Problem(409, "Это время занято. Выберите другой интервал.")


def transition(item: dict, change: Change, user: int, staff: bool, others: Iterable[dict]) -> dict:
    """Build the next state without mutating the previous snapshot."""
    item = current_item(item).copy()
    action = change.action
    if staff and action not in ("confirm", "offer", "cancel", "link", "result"):
        raise Problem(403, "Это действие доступно только студенту.")
    if not staff and (action in ("confirm", "offer", "link", "result") or change.note is not None or change.reason is not None):
        raise Problem(403, "Недостаточно прав.")
    if item["version"] != change.version or item["status"] == "cancelled":
        raise Problem(409, "Заявка изменилась. Проверьте актуальные данные.")
    meeting = item.get("meeting")
    # A pending move does not cancel the original appointment. Keep both options
    # available to staff until they either reschedule or record the original result.
    ended = meeting and meeting["date"] + meeting["to"] <= datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")
    pending_move = item.get("proposal") or item.get("rescheduleOptions")
    if item.get("outcome") and action != "result":
        raise Problem(409, "Итог консультации уже сохранён.")
    if ended and not pending_move and action != "result" and not (staff and action == "cancel"):
        raise Problem(409, "Время встречи прошло.")
    if change.note is not None and not ended:
        raise Problem(409, "Встреча ещё не завершена.")
    if action == "result":
        if not ended:
            raise Problem(409, "Указать итог можно только после окончания назначенной встречи.")
        for key in ("proposal", "_proposal", "rescheduleOptions"):
            item.pop(key, None)
        item.update(status="scheduled", outcome=change.outcome, _note=change.note or "")
    elif action == "link":
        meeting = item.get("meeting")
        if not meeting or meeting["format"] != "online":
            raise Problem(409, "Сначала назначьте онлайн-консультацию.")
        if meeting["date"] + meeting["to"] <= datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M"):
            raise Problem(409, "Консультация уже закончилась.")
        if meeting.get("location") == change.link:
            return item
        item["meeting"] = {**meeting, "location": change.link}
    elif action == "cancel":
        if staff:
            if not change.reason:
                raise Problem(422, "Укажите причину отмены заявки.")
            item["cancellationReason"] = change.reason
            if change.note:
                item["_note"] = change.note
        if "meeting" in item:
            item["_cancelledMeeting"] = {k: v for k, v in item["meeting"].items() if k != "location"}
        for key in ("meeting", "_meeting", "proposal", "_proposal", "rescheduleOptions"):
            item.pop(key, None)
        item["status"] = "cancelled"
    elif action == "times":
        options = change.model_dump(by_alias=True)["intervals"]
        item.pop("proposal", None)
        item.pop("_proposal", None)
        if "meeting" in item:
            item.update(status="scheduled", rescheduleOptions=options)
        else:
            item.update(status="in_review", intervals=options)
    else:
        if action == "accept":
            if "proposal" not in item:
                raise Problem(409, "Нет предложения для подтверждения.")
            slot = Appointment.model_validate(item["proposal"]).model_dump(by_alias=True)
            consultant = item["_proposal"]
        else:
            slot = change.appointment.model_dump(by_alias=True)
            consultant = user
            if same_slot(meeting, slot):
                if action == "offer":
                    raise Problem(409, "Встреча уже назначена на это время. Измените время или формат.")
                if not slot.get("location"):
                    # A retained link from an older booking must pass today's validation too.
                    retained = {**slot, "location": meeting.get("location", "")}
                    slot = Appointment.model_validate(retained).model_dump(by_alias=True)
            if action == "confirm":
                options = item.get("rescheduleOptions", item["intervals"])
                allowed = any(
                    t["date"] == slot["date"] and t["from"] <= slot["from"] and slot["to"] <= t["to"]
                    for t in options
                )
                if ("meeting" in item and "rescheduleOptions" not in item
                        or not allowed or item["format"] not in ("any", slot["format"])):
                    raise Problem(409, "Запросите согласие студента на новое время или формат.")
        check_availability(others, slot)
        if action == "offer":
            item.update(status="needs_reply", proposal=slot, _proposal=consultant)
        else:
            if item.get("rescheduleOptions"):
                item["_lastRequestedIntervals"] = item["rescheduleOptions"]
            item.update(status="scheduled", meeting=slot, _meeting=consultant)
            for key in ("proposal", "_proposal", "rescheduleOptions"):
                item.pop(key, None)
    if action != "link":
        item.pop("needsNewDates", None)
    item["version"] += 1
    return item

"""Select fields for the student, staff queue and individual staff card."""

from .reporting import submitted
from .workflow import current_item


def cancelled_slot(item):
    slot = item.get("_cancelledMeeting")
    if not slot:
        return {}
    return {"cancelledMeeting": {k: slot[k] for k in ("date", "from", "to", "format")}}


def public(item: dict) -> dict:
    item = current_item(item)
    result = {key: value for key, value in item.items() if not key.startswith("_")}
    if result.get("proposal", {}).get("format") == "online":
        result["proposal"] = {**result["proposal"], "location": ""}
    return result


def summary(item: dict) -> dict:
    item = current_item(item)
    fields = ("id", "version", "status", "topic", "format", "intervals", "fullName", "group",
              "outcome", "rescheduleOptions", "needsNewDates")
    result = {key: item[key] for key in fields if key in item}
    created = submitted(item)
    result["submitted"] = created.isoformat(timespec="minutes") if created else None
    if item.get("meeting", {}).get("format") == "online":
        result["hasMeetingLink"] = bool(item["meeting"].get("location"))
    for key in ("proposal", "meeting"):
        if key in item:
            result[key] = {k: v for k, v in item[key].items() if k != "location"}
    return {**result, **cancelled_slot(item)}

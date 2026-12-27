"""Select fields for the student, staff queue and individual staff card."""

from .notices import InvalidMeetingLink, meeting_link
from .reporting import submitted
from .workflow import current_item


def cancelled_slot(item):
    slot = item.get("_cancelledMeeting")
    if not slot:
        return {}
    return {"cancelledMeeting": {k: slot[k] for k in ("date", "from", "to", "format")}}


def visible_link(meeting):
    if meeting.get("location"):
        try:
            return meeting_link(meeting)
        except InvalidMeetingLink:
            pass  # The consultant can replace a malformed legacy link.
    return ""


def public(item: dict) -> dict:
    item = current_item(item)
    result = {key: value for key, value in item.items() if not key.startswith("_")}
    if result.get("proposal", {}).get("format") == "online":
        result["proposal"] = {**result["proposal"], "location": ""}
    if result.get("meeting", {}).get("format") == "online":
        meeting = result["meeting"]
        result["meeting"] = {**meeting, "location": visible_link(meeting)}
    return result


def summary(item: dict) -> dict:
    item = current_item(item)
    fields = ("id", "version", "status", "topic", "format", "intervals", "fullName", "group",
              "outcome", "rescheduleOptions", "needsNewDates")
    result = {key: item[key] for key in fields if key in item}
    created = submitted(item)
    result["submitted"] = created.isoformat(timespec="minutes") if created else None
    if item.get("meeting", {}).get("format") == "online":
        result["hasMeetingLink"] = bool(visible_link(item["meeting"]))
    for key in ("proposal", "meeting"):
        if key in item:
            result[key] = {k: v for k, v in item[key].items() if k != "location"}
    return {**result, **cancelled_slot(item)}

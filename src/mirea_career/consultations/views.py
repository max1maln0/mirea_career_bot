"""Select fields for the student, staff queue and individual staff card."""

from .reporting import submitted


def public(item: dict) -> dict:
    result = {key: value for key, value in item.items() if not key.startswith("_")}
    if result.get("proposal", {}).get("format") == "online":
        result["proposal"] = {**result["proposal"], "location": ""}
    return result


def summary(item: dict) -> dict:
    fields = ("id", "version", "status", "topic", "format", "intervals", "fullName", "group", "outcome", "rescheduleOptions")
    result = {key: item[key] for key in fields if key in item}
    created = submitted(item)
    result["submitted"] = created.isoformat(timespec="minutes") if created else None
    if item.get("meeting", {}).get("format") == "online":
        result["hasMeetingLink"] = bool(item["meeting"].get("location"))
    for key in ("proposal", "meeting"):
        if key in item:
            result[key] = {k: v for k, v in item[key].items() if k != "location"}
    return result

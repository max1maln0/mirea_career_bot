"""Select fields for the student, staff queue and individual staff card."""

def public(item: dict) -> dict:
    return {key: value for key, value in item.items() if not key.startswith("_")}


def summary(item: dict) -> dict:
    fields = ("id", "version", "status", "topic", "format", "intervals", "fullName", "group", "rescheduleOptions")
    result = {key: item[key] for key in fields if key in item}
    for key in ("proposal", "meeting"):
        if key in item:
            result[key] = {k: v for k, v in item[key].items() if k != "location"}
    return result

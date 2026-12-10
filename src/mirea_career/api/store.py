import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .models import Appointment, Change, Request


class Problem(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def public(item: dict) -> dict:
    return {key: value for key, value in item.items() if not key.startswith("_")}


def summary(item: dict) -> dict:
    fields = ("id", "version", "status", "topic", "format", "intervals", "fullName", "group", "rescheduleOptions")
    result = {key: item[key] for key in fields if key in item}
    for key in ("proposal", "meeting"):
        if key in item:
            result[key] = {k: v for k, v in item[key].items() if k != "location"}
    return result


def available(db, item, slot, staff_id):
    # Called under BEGIN IMMEDIATE, so competing approvals cannot both succeed.
    rows = db.execute("SELECT payload FROM consultations WHERE id != ?", (item["id"],))
    for (payload,) in rows:
        other = json.loads(payload)
        for key in ("meeting", "proposal"):
            busy = other.get(key)
            if not busy or busy["date"] != slot["date"]:
                continue
            if other["_owner"] != item["_owner"] and other["_" + key] != staff_id:
                continue
            if busy["from"] < slot["to"] and slot["from"] < busy["to"]:
                raise Problem(409, "Это время занято. Выберите другой интервал.")


def transition(db, item, change: Change, user: int, staff: bool):
    action = change.action
    if staff and action not in ("confirm", "offer", "cancel"):
        raise Problem(403, "Это действие доступно только студенту.")
    if not staff and action in ("confirm", "offer"):
        raise Problem(403, "Недостаточно прав.")
    if item["version"] != change.version or item["status"] == "cancelled":
        raise Problem(409, "Заявка изменилась. Проверьте актуальные данные.")
    if action == "cancel":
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
            if action == "confirm":
                options = item.get("rescheduleOptions", item["intervals"])
                allowed = any(
                    t["date"] == slot["date"] and t["from"] <= slot["from"] and slot["to"] <= t["to"]
                    for t in options
                )
                if ("meeting" in item and "rescheduleOptions" not in item
                        or not allowed or item["format"] not in ("any", slot["format"])):
                    raise Problem(409, "Запросите согласие студента на новое время или формат.")
        available(db, item, slot, consultant)
        if action == "offer":
            item.update(status="needs_reply", proposal=slot, _proposal=consultant)
        else:
            item.update(status="scheduled", meeting=slot, _meeting=consultant)
            for key in ("proposal", "_proposal", "rescheduleOptions"):
                item.pop(key, None)
    item["version"] += 1


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS consultations (
                    id TEXT PRIMARY KEY, owner INTEGER NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_owner ON consultations(owner);
                CREATE TABLE IF NOT EXISTS recent_requests (
                    owner INTEGER NOT NULL, created INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_created ON recent_requests(created);
                CREATE INDEX IF NOT EXISTS by_sender ON recent_requests(owner);
            """)

    def list(self, user: int, staff: bool):
        with closing(sqlite3.connect(self.path)) as db:
            sql = "SELECT payload FROM consultations"
            if not staff:
                sql += " WHERE owner = ?"
            rows = db.execute(sql + " ORDER BY rowid DESC", () if staff else (user,))
            serialize = summary if staff else public
            return [serialize(json.loads(row[0])) for row in rows]

    def staff_detail(self, key: str):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT payload FROM consultations WHERE id=?", (key,)).fetchone()
            if not row:
                raise Problem(404, "Заявка не найдена.")
            return public(json.loads(row[0]))

    def create(self, user: int, request: Request):
        item = request.model_dump(mode="json", by_alias=True)
        item.update(status="in_review", version=1, _owner=user)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM consultations WHERE id=?", (item["id"],)).fetchone()
            if row:
                previous = json.loads(row[0])
                if previous == item:
                    return public(previous)
                raise Problem(409, "Заявка уже существует. Проверьте список консультаций.")
            now = int(time.time())
            db.execute("DELETE FROM recent_requests WHERE created <= ?", (now - 600,))
            count = db.execute("SELECT count(*) FROM recent_requests WHERE owner=?", (user,)).fetchone()[0]
            if count >= 10:
                raise Problem(429, "Слишком много заявок. Попробуйте через 10 минут.")
            db.execute("INSERT INTO recent_requests VALUES (?, ?)", (user, now))
            db.execute("INSERT INTO consultations VALUES (?, ?, ?)", (item["id"], user, json.dumps(item)))
        return public(item)

    def change(self, user: int, staff: bool, key: str, change: Change):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT owner, payload FROM consultations WHERE id=?", (key,)).fetchone()
            if not row or (not staff and row[0] != user):
                raise Problem(404, "Заявка не найдена.")
            item = json.loads(row[1])
            transition(db, item, change, user, staff)
            db.execute("UPDATE consultations SET payload=? WHERE id=?", (json.dumps(item), key))
        return summary(item) if staff else public(item)

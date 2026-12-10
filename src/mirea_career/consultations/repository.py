import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .errors import Problem
from .models import Change, Request
from .views import public, summary
from .workflow import transition
from .reminders import preferences, schedule


class ConsultationRepository:
    def __init__(self, path: Path):
        self.path = path
        self.channels: tuple[str, ...] = ()
        path.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS consultations (
                    id TEXT PRIMARY KEY, owner INTEGER NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS resumes (
                    request_id TEXT PRIMARY KEY REFERENCES consultations(id) ON DELETE CASCADE,
                    content BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS link_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL,
                    channel TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                    due INTEGER NOT NULL DEFAULT 0, UNIQUE(request_id, channel)
                );
                CREATE INDEX IF NOT EXISTS by_owner ON consultations(owner);
                CREATE TABLE IF NOT EXISTS student_profiles (
                    owner INTEGER PRIMARY KEY, payload TEXT NOT NULL
                );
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
            item = json.loads(row[0])
            return {**public(item), "staffNote": item.get("_note", "")}

    def resume(self, user: int, staff: bool, key: str):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("""SELECT r.content FROM resumes r JOIN consultations c ON c.id=r.request_id
                                WHERE c.id=? AND (c.owner=? OR ?)""", (key, user, staff)).fetchone()
            if not row:
                raise Problem(404, "Резюме не найдено.")
            return row[0]

    def create(self, user: int, request: Request, resume: bytes | None = None):
        item = request.model_dump(mode="json", by_alias=True)
        if resume is not None:
            item.update(hasResume=True, _resumeHash=hashlib.sha256(resume).hexdigest())
        item.pop("consent")  # Request requires an explicit true value.
        item.update(status="in_review", version=1, _owner=user)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM consultations WHERE id=?", (item["id"],)).fetchone()
            if row:
                previous = json.loads(row[0])
                if {k: v for k, v in previous.items() if k not in ("_consent", "_submittedAt")} == item:
                    return public(previous)
                raise Problem(409, "Заявка уже существует. Проверьте список консультаций.")
            now = int(time.time())
            item["_submittedAt"] = now
            item["_consent"] = {"version": "pilot-v2", "acceptedAt": now}
            db.execute("DELETE FROM recent_requests WHERE created <= ?", (now - 600,))
            count = db.execute("SELECT count(*) FROM recent_requests WHERE owner=?", (user,)).fetchone()[0]
            if count >= 10:
                raise Problem(429, "Слишком много заявок. Попробуйте через 10 минут.")
            db.execute("INSERT INTO recent_requests VALUES (?, ?)", (user, now))
            db.execute("INSERT INTO consultations VALUES (?, ?, ?)", (item["id"], user, json.dumps(item)))
            if resume is not None:
                db.execute("INSERT INTO resumes VALUES (?, ?)", (item["id"], resume))
        return public(item)

    def change(self, user: int, staff: bool, key: str, change: Change):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT owner, payload FROM consultations WHERE id=?", (key,)).fetchone()
            if not row or (not staff and row[0] != user):
                raise Problem(404, "Заявка не найдена.")
            item = json.loads(row[1])
            # Read competing appointments and write in the same transaction.
            previous = item.get("meeting")
            item = transition(item, change, user, staff, self._others(db, key))
            meeting = item.get("meeting") or {}
            if previous != item.get("meeting"):
                db.execute("DELETE FROM link_outbox WHERE request_id=? AND channel IN ('telegram','email')", (key,))
                if item["_owner"] > 0 and meeting.get("format") == "online" and meeting.get("location"):
                    db.executemany("INSERT INTO link_outbox(request_id, channel) VALUES (?, ?)",
                                   [(key, channel) for channel in self.channels])
            if item["_owner"] > 0 and "telegram" in self.channels:
                profile = preferences(db, item["_owner"])
                if change.action != "link":
                    db.execute("DELETE FROM link_outbox WHERE request_id=? AND channel='update'", (key,))
                    if staff and profile["updates"] and change.action != "result":
                        db.execute("INSERT INTO link_outbox(request_id, channel) VALUES (?, 'update')", (key,))
                if change.action in ("accept", "confirm", "cancel", "result"):
                    schedule(db, item, profile)
            db.execute("UPDATE consultations SET payload=? WHERE id=?", (json.dumps(item), key))
        return summary(item) if staff else public(item)

    @staticmethod
    def _others(db: sqlite3.Connection, key: str):
        rows = db.execute("SELECT payload FROM consultations WHERE id != ?", (key,))
        for (payload,) in rows:
            yield json.loads(payload)

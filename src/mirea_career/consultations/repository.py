import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .errors import Problem
from .models import Change, Request
from .validation import OPTIONS
from .views import cancelled_slot, public, summary
from .workflow import transition
from .reminders import notify_change, preferences
from .schedule import check_open, upcoming


class ConsultationRepository:
    def __init__(self, path: Path):
        self.path = path
        self.channels: tuple[str, ...] = ()
        self.consultant: int | None = None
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
                CREATE INDEX IF NOT EXISTS by_meeting_day ON consultations(json_extract(payload, '$.meeting.date'));
                CREATE INDEX IF NOT EXISTS by_proposal_day ON consultations(json_extract(payload, '$.proposal.date'));
                CREATE INDEX IF NOT EXISTS outbox_due ON link_outbox(due, id);
                CREATE TABLE IF NOT EXISTS inbox_state (
                    id INTEGER PRIMARY KEY CHECK(id=1), revision TEXT NOT NULL
                );
                INSERT OR IGNORE INTO inbox_state VALUES (1, lower(hex(randomblob(16))));
                CREATE TRIGGER IF NOT EXISTS inbox_insert AFTER INSERT ON consultations BEGIN
                    UPDATE inbox_state SET revision=lower(hex(randomblob(16)));
                END;
                CREATE TRIGGER IF NOT EXISTS inbox_update AFTER UPDATE ON consultations
                WHEN NEW.payload != OLD.payload BEGIN
                    UPDATE inbox_state SET revision=lower(hex(randomblob(16)));
                END;
                CREATE TRIGGER IF NOT EXISTS inbox_delete AFTER DELETE ON consultations BEGIN
                    UPDATE inbox_state SET revision=lower(hex(randomblob(16)));
                END;
                CREATE TABLE IF NOT EXISTS student_profiles (
                    owner INTEGER PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS closures (
                    day TEXT PRIMARY KEY, version TEXT NOT NULL, periods TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recent_requests (
                    owner INTEGER NOT NULL, created INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_created ON recent_requests(created);
                CREATE INDEX IF NOT EXISTS by_sender ON recent_requests(owner);
            """)

    def ready(self) -> bool:
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            return db.execute("SELECT 1 FROM inbox_state WHERE id=1").fetchone() is not None

    def list(self, user: int, staff: bool):
        with closing(sqlite3.connect(self.path)) as db:
            sql = "SELECT payload FROM consultations"
            if not staff:
                sql += " WHERE owner = ?"
            rows = db.execute(sql + " ORDER BY rowid DESC", () if staff else (user,))
            serialize = summary if staff else public
            return [serialize(json.loads(row[0])) for row in rows]

    def student_inbox(self, user: int, known: str | None):
        # A schedule update can change both closures and pending requests.
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            rows = db.execute("SELECT payload FROM consultations WHERE owner=? ORDER BY rowid DESC", (user,)).fetchall()
            profile = preferences(db, user)
            closures = upcoming(db)

        items = [public(json.loads(raw)) for (raw,) in rows]
        # A proposal can expire without a write. Include its effective status.
        state = (user, self.channels, profile["version"],
                 [(day, entry["version"]) for day, entry in closures.items()],
                 [(item["id"], item["version"], item["status"]) for item in items])
        student_revision = hashlib.sha256(json.dumps(state).encode()).hexdigest()
        if student_revision == known:
            return {"unchanged": True}
        return {"items": items, "profile": profile, "closures": closures, "studentRevision": student_revision}

    def staff_inbox(self, known: str | None):
        with closing(sqlite3.connect(self.path)) as db:
            # Read the revision and the matching list from a single snapshot.
            db.execute("BEGIN")
            revision = db.execute("SELECT revision FROM inbox_state WHERE id=1").fetchone()[0]
            if revision == known:
                return {"unchanged": True, "revision": revision}
            # Completed records remain available in the archive and by direct link.
            rows = db.execute("""SELECT payload FROM consultations
                                 WHERE json_extract(payload, '$.outcome') IS NULL
                                 ORDER BY rowid DESC""").fetchall()
            closures = upcoming(db)
        return {"items": [summary(json.loads(raw)) for (raw,) in rows], "revision": revision, "closures": closures}

    def closures(self):
        with closing(sqlite3.connect(self.path)) as db:
            return upcoming(db)

    def staff_detail(self, key: str):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT payload FROM consultations WHERE id=?", (key,)).fetchone()
            if not row:
                raise Problem(404, "Заявка не найдена.")
            item = json.loads(row[0])
            return {**public(item), **cancelled_slot(item), "staffNote": item.get("_note", "")}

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
            check_open(db, item["intervals"])
            now = int(time.time())
            item["_submittedAt"] = now
            item["_consent"] = {"version": OPTIONS["consent"]["version"], "acceptedAt": now}
            db.execute("DELETE FROM recent_requests WHERE created <= ?", (now - 600,))
            count = db.execute("SELECT count(*) FROM recent_requests WHERE owner=?", (user,)).fetchone()[0]
            if count >= 10:
                raise Problem(429, "Слишком много заявок. Попробуйте через 10 минут.")
            db.execute("INSERT INTO recent_requests VALUES (?, ?)", (user, now))
            db.execute("INSERT INTO consultations VALUES (?, ?, ?)", (item["id"], user, json.dumps(item)))
            notify_change(db, {}, item, "create", False, self.channels, self.consultant)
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
            previous = item
            day = change.appointment.date if change.appointment else item.get("proposal", {}).get("date")
            item = transition(item, change, user, staff, self._others(db, key, day))
            if change.action == "times":
                check_open(db, item.get("rescheduleOptions", item["intervals"]))
            elif change.action in ("confirm", "offer", "accept"):
                check_open(db, [item["proposal" if change.action == "offer" else "meeting"]])
            if item["version"] != previous["version"]:
                notify_change(db, previous, item, change.action, staff, self.channels, self.consultant)
            db.execute("UPDATE consultations SET payload=? WHERE id=?", (json.dumps(item), key))
        return summary(item) if staff else public(item)

    @staticmethod
    def _others(db: sqlite3.Connection, key: str, day: str | None):
        rows = db.execute("""
            SELECT payload FROM consultations WHERE id != ? AND
                (json_extract(payload, '$.meeting.date') = ? OR json_extract(payload, '$.proposal.date') = ?)
        """, (key, day, day))
        for (payload,) in rows:
            yield json.loads(payload)

import hashlib
import json
import time

from psycopg import Connection
from psycopg.types.json import Jsonb

from ..database import Database

from .errors import Problem
from .models import Change, Request
from .validation import OPTIONS
from .views import cancelled_slot, public, summary
from .workflow import transition
from .reminders import notify_change, preferences
from .schedule import check_open, upcoming


class ConsultationRepository:
    def __init__(self, database: Database):
        self.database = database
        self.channels: tuple[str, ...] = ()
        self.consultant: int | None = None

    def ready(self) -> bool:
        with self.database.pool.connection(timeout=1) as db:
            return db.execute("SELECT 1 FROM inbox_state WHERE id=1").fetchone() is not None

    def list(self, user: int, staff: bool):
        with self.database.pool.connection() as db:
            sql = "SELECT payload FROM consultations"
            if not staff:
                sql += " WHERE owner = %s"
            rows = db.execute(sql + " ORDER BY seq DESC", () if staff else (user,))
            serialize = summary if staff else public
            return [serialize(row[0]) for row in rows]

    def student_inbox(self, user: int, known: str | None):
        # A schedule update can change both closures and pending requests.
        with self.database.snapshot() as db:
            rows = db.execute("SELECT payload FROM consultations WHERE owner=%s ORDER BY seq DESC", (user,)).fetchall()
            profile = preferences(db, user)
            closures = upcoming(db)

        items = [public(raw) for (raw,) in rows]
        # A proposal can expire without a write. Include its effective status.
        state = (user, self.channels, profile["version"],
                 [(day, entry["version"]) for day, entry in closures.items()],
                 [(item["id"], item["version"], item["status"]) for item in items])
        student_revision = hashlib.sha256(json.dumps(state).encode()).hexdigest()
        if student_revision == known:
            return {"unchanged": True}
        return {"items": items, "profile": profile, "closures": closures, "studentRevision": student_revision}

    def staff_inbox(self, known: str | None):
        with self.database.snapshot() as db:
            revision = db.execute("SELECT revision::text FROM inbox_state WHERE id=1").fetchone()[0]
            if revision == known:
                return {"unchanged": True, "revision": revision}
            # Completed records remain available in the archive and by direct link.
            rows = db.execute("""SELECT payload FROM consultations
                                 WHERE payload ->> 'outcome' IS NULL
                                 ORDER BY seq DESC""").fetchall()
            closures = upcoming(db)
        return {"items": [summary(raw) for (raw,) in rows], "revision": revision, "closures": closures}

    def closures(self):
        with self.database.pool.connection() as db:
            return upcoming(db)

    def staff_detail(self, key: str):
        with self.database.pool.connection() as db:
            row = db.execute("SELECT payload FROM consultations WHERE id=%s", (key,)).fetchone()
            if not row:
                raise Problem(404, "Заявка не найдена.")
            item = row[0]
            return {**public(item), **cancelled_slot(item), "staffNote": item.get("_note", "")}

    def resume(self, user: int, staff: bool, key: str):
        with self.database.pool.connection() as db:
            row = db.execute("""SELECT r.content FROM resumes r JOIN consultations c ON c.id=r.request_id
                                WHERE c.id=%s AND (c.owner=%s OR %s)""", (key, user, staff)).fetchone()
            if not row:
                raise Problem(404, "Резюме не найдено.")
            return row[0]

    def create(self, user: int, request: Request, resume: bytes | None = None):
        item = request.model_dump(mode="json", by_alias=True)
        if resume is not None:
            item.update(hasResume=True, _resumeHash=hashlib.sha256(resume).hexdigest())
        item.pop("consent")  # Request requires an explicit true value.
        item.update(status="in_review", version=1, _owner=user)
        with self.database.calendar_write() as db:
            row = db.execute("SELECT payload FROM consultations WHERE id=%s", (item["id"],)).fetchone()
            if row:
                previous = row[0]
                if {k: v for k, v in previous.items() if k not in ("_consent", "_submittedAt")} == item:
                    return public(previous)
                raise Problem(409, "Заявка уже существует. Проверьте список консультаций.")
            check_open(db, item["intervals"])
            now = int(time.time())
            item["_submittedAt"] = now
            item["_consent"] = {"version": OPTIONS["consent"]["version"], "acceptedAt": now}
            db.execute("DELETE FROM recent_requests WHERE created <= %s", (now - 600,))
            count = db.execute("SELECT count(*) FROM recent_requests WHERE owner=%s", (user,)).fetchone()[0]
            if count >= 10:
                raise Problem(429, "Слишком много заявок. Попробуйте через 10 минут.")
            db.execute("INSERT INTO recent_requests VALUES (%s, %s)", (user, now))
            db.execute("INSERT INTO consultations (id, owner, payload) VALUES (%s, %s, %s)", (item["id"], user, Jsonb(item)))
            notify_change(db, {}, item, "create", False, self.channels, self.consultant)
            if resume is not None:
                db.execute("INSERT INTO resumes VALUES (%s, %s)", (item["id"], resume))
        return public(item)

    def change(self, user: int, staff: bool, key: str, change: Change):
        with self.database.calendar_write() as db:
            row = db.execute("SELECT owner, payload FROM consultations WHERE id=%s", (key,)).fetchone()
            if not row or (not staff and row[0] != user):
                raise Problem(404, "Заявка не найдена.")
            item = row[1]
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
                db.execute("UPDATE consultations SET payload=%s WHERE id=%s", (Jsonb(item), key))
        return summary(item) if staff else public(item)

    @staticmethod
    def _others(db: Connection, key: str, day: str | None):
        rows = db.execute("""
            SELECT payload FROM consultations WHERE id != %s AND
                (payload #>> '{meeting,date}' = %s OR payload #>> '{proposal,date}' = %s)
        """, (key, day, day))
        for (payload,) in rows:
            yield payload

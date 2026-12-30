import hashlib
import json
import time
from collections import OrderedDict
from threading import Lock

from ..database import Database
from .attachment_quota import AttachmentQuota
from .errors import Problem
from .models import Change, Request
from .reminders import notify_change, preferences, refresh_bookings
from .review import Calendar, choices, timestamp
from .schedule import check_open, upcoming
from .validation import OPTIONS
from .views import cancelled_slot, public, summary
from .workflow import transition


def check_choices(db, privacy, item):
    slots = choices(item)
    check_open(db, slots)
    calendar = Calendar(db, privacy, slots)
    if not any(calendar.windows(item["id"], slots, future=True)):
        raise Problem(409, "В выбранное время уже нет свободных интервалов. Предложите другие даты.")
    return calendar


class ConsultationRepository:
    def __init__(self, database: Database):
        self.database = database
        self.privacy = database.privacy
        self.attachment_quota = AttachmentQuota.load()
        self.channels: tuple[str, ...] = ()
        self.consultant: int | None = None
        # Short-lived validation hints only. Never cache decrypted profiles or requests.
        self._revisions: OrderedDict[bytes, tuple[str, int | None]] = OrderedDict()
        self._revision_lock = Lock()

    def ready(self) -> bool:
        with self.database.pool.connection(timeout=1) as db:
            return db.execute("SELECT 1 FROM inbox_state WHERE id=1").fetchone() is not None

    def list(self, user: int, staff: bool):
        with self.database.pool.connection() as db:
            sql = "SELECT id, owner, payload FROM consultations"
            if not staff:
                sql += " WHERE owner = %s"
            rows = db.execute(sql + " ORDER BY seq DESC", () if staff else (self.privacy.owner(user),))
            serialize = summary if staff else public
            return [serialize(self.privacy.item(*row)) for row in rows]

    def student_inbox(self, user: int, known: str | None):
        owner = self.privacy.owner(user)
        with self.database.snapshot() as db:
            # xmin changes on every UPDATE, including background jobs. Read the
            # metadata and any required payloads in the same repeatable-read snapshot.
            versions = db.execute(
                "SELECT id::text, xmin::text FROM consultations WHERE owner=%s ORDER BY seq DESC", (owner,),
            ).fetchall()
            profile_version = db.execute(
                "SELECT xmin::text FROM student_profiles WHERE owner=%s", (owner,),
            ).fetchone()
            closures = upcoming(db)
            state = (self.channels, versions, profile_version, [(d, v["version"]) for d, v in closures.items()])
            fingerprint = hashlib.sha256(owner + json.dumps(state).encode()).digest()
            if known:
                with self._revision_lock:
                    hint = self._revisions.get(fingerprint)
                    if hint and hint[0] == known and (hint[1] is None or time.time() < hint[1]):
                        self._revisions.move_to_end(fingerprint)
                        return {"unchanged": True}
            rows = db.execute(
                "SELECT id, owner, payload FROM consultations WHERE owner=%s ORDER BY seq DESC", (owner,),
            ).fetchall()
            profile = preferences(db, self.privacy, user)

        items = [public(self.privacy.item(*raw)) for raw in rows]
        # An unanswered offer expires without a database write.
        expires = min((timestamp(i["proposal"], "from") for i in items if i.get("proposal")), default=None)
        revision = hashlib.sha256(fingerprint + str(expires).encode()).hexdigest()
        with self._revision_lock:
            self._revisions[fingerprint] = (revision, expires)
            if len(self._revisions) > 4096:
                self._revisions.popitem(last=False)
        if known == revision:
            return {"unchanged": True}
        return {"items": items, "profile": profile, "closures": closures, "studentRevision": revision}

    def staff_inbox(self, known: str | None):
        with self.database.snapshot() as db:
            revision = db.execute("SELECT revision::text FROM inbox_state WHERE id=1").fetchone()[0]
            if revision == known:
                return {"unchanged": True, "revision": revision}
            # Completed records remain available in the archive and by direct link.
            rows = db.execute("""SELECT id, owner, payload FROM consultations
                                 WHERE active
                                 ORDER BY seq DESC""").fetchall()
            closures = upcoming(db)
        return {"items": [summary(self.privacy.item(*raw)) for raw in rows], "revision": revision, "closures": closures}

    def closures(self):
        with self.database.pool.connection() as db:
            return upcoming(db)

    def staff_detail(self, key: str):
        with self.database.pool.connection() as db:
            row = db.execute("SELECT id, owner, payload FROM consultations WHERE id=%s", (key,)).fetchone()
            if not row:
                raise Problem(404, "Заявка не найдена.")
            item = self.privacy.item(*row)
            return {**public(item), **cancelled_slot(item), "staffNote": item.get("_note", ""),
                    "intervals": item.get("_lastRequestedIntervals", item["intervals"])}

    def resume(self, user: int, staff: bool, key: str):
        with self.database.pool.connection() as db:
            row = db.execute("""SELECT c.id, c.owner, r.content FROM resumes r JOIN consultations c ON c.id=r.request_id
                                WHERE c.id=%s AND (c.owner=%s OR %s)""", (key, self.privacy.owner(user), staff)).fetchone()
            if not row:
                raise Problem(404, "Резюме не найдено.")
            return self.privacy.read_attachment(*row)

    def create(self, user: int, request: Request, resume: bytes | None = None):
        item = request.model_dump(mode="json", by_alias=True)
        if not item["birthDate"]:
            item.pop("birthDate")  # Keep retries compatible with requests saved before this field existed.
        if resume is not None:
            item.update(hasResume=True, _resumeHash=hashlib.sha256(resume).hexdigest())
        item.pop("consent")  # Request requires an explicit true value.
        item.update(status="in_review", version=1, _owner=user)
        with self.database.calendar_write() as db:
            row = db.execute("SELECT id, owner, payload FROM consultations WHERE id=%s", (item["id"],)).fetchone()
            if row:
                previous = self.privacy.item(*row)
                if {k: v for k, v in previous.items() if k not in ("_consent", "_submittedAt")} == item:
                    return public(previous)
                raise Problem(409, "Заявка уже существует. Проверьте список консультаций.")
            calendar = check_choices(db, self.privacy, item)
            now = int(time.time())
            item["_submittedAt"] = now
            item["_consent"] = {"version": OPTIONS["consent"]["version"], "acceptedAt": now}
            db.execute("DELETE FROM recent_requests WHERE created <= %s", (now - 600,))
            sender = self.privacy.token("rate", user)
            count = db.execute("SELECT count(*) FROM recent_requests WHERE owner=%s", (sender,)).fetchone()[0]
            if count >= 10:
                raise Problem(429, "Слишком много заявок. Попробуйте через 10 минут.")
            db.execute("INSERT INTO recent_requests VALUES (%s, %s)", (sender, now))
            attachment = None
            if resume is not None:
                owner = self.privacy.owner(user)
                attachment = self.privacy.attachment(item["id"], owner, resume)
                self.attachment_quota.check(db, owner, len(attachment))
            self.privacy.insert(db, item)
            notify_change(db, self.privacy, {}, item, "create", False, self.channels, self.consultant,
                          calendar=calendar)
            if attachment is not None:
                db.execute("INSERT INTO resumes (request_id, content) VALUES (%s, %s)", (item["id"], attachment))
        return public(item)

    def change(self, user: int, staff: bool, key: str, change: Change):
        with self.database.calendar_write() as db:
            row = db.execute("SELECT id, owner, payload FROM consultations WHERE id=%s", (key,)).fetchone()
            if not row or (not staff and row[1] != self.privacy.owner(user)):
                raise Problem(404, "Заявка не найдена.")
            item = self.privacy.item(*row)
            # Read competing appointments and write in the same transaction.
            previous = item
            day = change.appointment.date if change.appointment else item.get("proposal", {}).get("date")
            item = transition(item, change, user, staff, self.privacy.on_day(db, day, exclude=key))
            calendar = None
            if change.action == "times":
                calendar = check_choices(db, self.privacy, item)
            elif change.action in ("confirm", "offer", "accept"):
                check_open(db, [item["proposal" if change.action == "offer" else "meeting"]])
            if item["version"] != previous["version"]:
                notify_change(db, self.privacy, previous, item, change.action, staff, self.channels, self.consultant,
                              calendar=calendar)
                self.privacy.update(db, item)
                refresh_bookings(db, self.privacy, previous, item, telegram="telegram" in self.channels)
        return summary(item) if staff else public(item)

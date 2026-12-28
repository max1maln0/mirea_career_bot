"""Owner-scoped documents, short-lived chat state and cross-process quotas."""

from time import time
from uuid import uuid4

from ..consultations.errors import Problem
from ..consultations.models import MOSCOW
from ..consultations.reminders import preferences
from ..consultations.validation import OPTIONS
from ..resume_builder.storage import Store
from ..runtime_logs import emit
from .cloud import Throttled
from .models import Background, CareerData, Delete, Generate, Profile, Read, Save

DOCUMENT_LIMIT = 20


def _consent():
    return {"acceptedAt": int(time()), "consentVersion": OPTIONS["consent"]["version"]}


def _text(value):
    if isinstance(value, list):
        return ", ".join(filter(None, (_text(x) for x in value)))
    return " ".join(value.split()) if isinstance(value, str) else ""


def _short(text, limit):
    if len(text) <= limit:
        return text
    return (text[:limit - 1].rsplit(" ", 1)[0].rstrip(",. ")) + "…"


def _education(data):
    prefix = "master_" if data.get("master_school") else ""
    fields = [_text(data.get(prefix + key)) for key in ("school", "direction", "course")]
    return _short(", ".join(filter(None, fields)), 300)


def resume_fields(data):
    # No contact details, filenames, account names, photos or links from the CV.
    work = []
    for job in data.get("jobs") or []:
        if isinstance(job, dict):
            role = _text(job.get("position"))
            result = _text(job.get("results")) or _text(job.get("tasks"))
            work.append(" — ".join(filter(None, (role, result))))
    for project in data.get("projects") or []:
        if isinstance(project, dict):
            title = _text(project.get("title"))
            kind = _text(project.get("kind")) or "Проект"
            name = f"{kind} «{title}»" if title else ""
            work.append(" — ".join(filter(None, (name, _text(project.get("result"))))))
    return {"education": _education(data), "skills": _short(_text(data.get("skills")), 500),
            "experience": _short("\n".join(filter(None, work)), 1200)}


class Library:
    def __init__(self, database, user):
        self.database = database
        self.user = user
        self.privacy = database.privacy
        self.owner = self.privacy.token("letter", user)

    def context(self, key, version):
        return f"letter:{self.owner.hex()}:{key}:{version}"

    @staticmethod
    def present(document, key, version, updated):
        return {**document, "id": str(key), "version": version, "updated": updated.astimezone(MOSCOW).strftime("%d.%m.%Y")}

    def unpack(self, row):
        key, version, updated, payload = row
        document = self.privacy.unpack(self.context(key, version), payload)["document"]
        return self.present(document, key, version, updated)

    def profile(self, db):
        row = db.execute("SELECT version, payload FROM letter_profiles WHERE owner=%s", (self.owner,)).fetchone()
        version, payload = row or (0, None)
        context = f"letter-profile:{self.owner.hex()}:{version}"
        details = self.privacy.unpack(context, payload)["details"] if payload else Background().model_dump()
        return {**details, "version": version}

    def save_profile(self, db, action: CareerData):
        if self.profile(db)["version"] != action.version:
            raise Problem(409, "Данные уже изменились. Открой профиль заново.")
        values = action.model_dump(include=set(Background.model_fields))
        version = action.version + 1
        # Clearing the form removes the encrypted data. Keep only the revision to reject stale saves.
        context = f"letter-profile:{self.owner.hex()}:{version}"
        payload = self.privacy.pack(context, {"details": values, **_consent()}) if any(values.values()) else None
        db.execute("""INSERT INTO letter_profiles (owner,version,payload) VALUES (%s,%s,%s)
                      ON CONFLICT(owner) DO UPDATE SET version=excluded.version,payload=excluded.payload""",
                   (self.owner, version, payload))
        return {**values, "version": version}

    def count(self):
        with self.database.snapshot() as db:
            return db.execute("SELECT count(*) FROM letter_documents WHERE owner=%s", (self.owner,)).fetchone()[0]

    def index(self, section="all"):
        with self.database.snapshot() as db:
            result = {}
            if section in ("all", "letters"):
                result["letters"] = self.titles(db)
            if section == "letters":
                return result
            profile = preferences(db, self.privacy, self.user)["data"]
            education = _education({**profile, "school": "РТУ МИРЭА"}) if profile else ""
            details = self.profile(db)
            # Preserve old free-form education as a selectable alternative.
            result.update(education=education or details["education"], profile=details)
            if section in ("all", "resumes"):
                resumes = Store(db, self.user, self.database).library()
                result["resumes"] = [{"id": key, "title": title, "date": date} for key, title, _, date in resumes]
            return result

    def titles(self, db):
        rows = db.execute("""SELECT id, version, updated_at, payload FROM letter_documents
                             WHERE owner=%s ORDER BY updated_at DESC, id LIMIT %s""",
                          (self.owner, DOCUMENT_LIMIT))
        letters = []
        for row in rows:
            document = self.unpack(row)
            letters.append({key: document[key] for key in ("id", "title", "company", "version", "updated")})
        return letters

    def read(self, action: Read):
        with self.database.snapshot() as db:
            if action.action == "resume":
                try:
                    data, _ = Store(db, self.user, self.database).card(str(action.id))
                except ValueError as exc:
                    raise Problem(404, "Резюме не найдено. Обнови список.") from exc
                return resume_fields(data)
            row = db.execute("""SELECT id, version, updated_at, payload FROM letter_documents
                                WHERE owner=%s AND id=%s""", (self.owner, action.id)).fetchone()
            if not row:
                raise Problem(404, "Письмо не найдено. Обнови список.")
            return self.unpack(row)

    def write(self, action: Save | Delete | Profile):
        with self.database.edit_record("letter", self.owner.hex()) as db:
            if isinstance(action, Profile):
                return self.save_profile(db, action)
            if action.id:
                old = db.execute("SELECT version, payload FROM letter_documents WHERE owner=%s AND id=%s FOR UPDATE",
                                 (self.owner, action.id)).fetchone()
                if not old:
                    raise Problem(404, "Письмо не найдено. Обнови список.")
                if old[0] != action.version:
                    raise Problem(409, "Письмо изменилось. Открой его заново, чтобы увидеть последнюю версию.")
            if isinstance(action, Delete):
                db.execute("DELETE FROM letter_documents WHERE owner=%s AND id=%s", (self.owner, action.id))
                return {"ok": True}
            key = action.id or uuid4()
            version = (action.version or 0) + 1
            document = action.model_dump(include={"title", "company", "text", "style"})
            # Editing a saved letter retains the original consent date.
            record = self.privacy.unpack(self.context(key, action.version), old[1]) if action.id else _consent()
            blob = self.privacy.pack(self.context(key, version), {**record, "document": document})
            if action.id:
                updated = db.execute("""UPDATE letter_documents SET version=%s, updated_at=now(), payload=%s
                                        WHERE owner=%s AND id=%s RETURNING updated_at""",
                                     (version, blob, self.owner, key)).fetchone()[0]
            else:
                count = db.execute("SELECT count(*) FROM letter_documents WHERE owner=%s", (self.owner,)).fetchone()[0]
                if count >= DOCUMENT_LIMIT:
                    raise Problem(409, "Можно хранить до 20 писем. Удали ненужное письмо и попробуй снова.")
                updated = db.execute("""INSERT INTO letter_documents (owner, id, version, payload)
                                        VALUES (%s,%s,%s,%s) RETURNING updated_at""",
                                     (self.owner, key, version, blob)).fetchone()[0]
            return self.present(document, key, version, updated)

    def session(self):
        with self.database.pool.connection() as db:
            row = db.execute("SELECT state FROM letter_sessions WHERE owner=%s AND expires_at>now()",
                             (self.owner,)).fetchone()
            if row:
                return self.privacy.unpack("letter-session:" + self.owner.hex(), row[0])

    def consume_confirmation(self, token: str) -> bool:
        """Invalidate the displayed buttons before a billable call, retaining the draft."""
        with self.database.pool.connection() as db:
            row = db.execute("""SELECT state FROM letter_sessions
                                WHERE owner=%s AND expires_at>now() FOR UPDATE""", (self.owner,)).fetchone()
            if not row:
                return False
            context = "letter-session:" + self.owner.hex()
            state = self.privacy.unpack(context, row[0])
            if not token or state.pop("token", None) != token:
                return False
            state.pop("actions", None)
            db.execute("UPDATE letter_sessions SET state=%s WHERE owner=%s",
                       (self.privacy.pack(context, state), self.owner))
            return True

    def set_session(self, state):
        with self.database.pool.connection() as db:
            if state is None:
                db.execute("DELETE FROM letter_sessions WHERE owner=%s", (self.owner,))
                return
            data = self.privacy.pack("letter-session:" + self.owner.hex(), state)
            db.execute("""INSERT INTO letter_sessions (owner,state,expires_at) VALUES (%s,%s,now()+interval '1 hour')
                          ON CONFLICT(owner) DO UPDATE SET state=excluded.state, expires_at=excluded.expires_at""",
                       (self.owner, data))

    def usage_key(self, kind, period, shared=False):
        return self.privacy.token(f"letters:{kind}:{period}", "all" if shared else self.user)

    def reserve(self, db, kind, period, limit, *, shared=False):
        token = self.usage_key(kind, period, shared)
        row = db.execute("""INSERT INTO letter_usage (owner,bucket,hits) VALUES (%s,date_trunc(%s,now(),'Europe/Moscow'),1)
                            ON CONFLICT(owner,bucket) DO UPDATE SET hits=letter_usage.hits+1
                            WHERE letter_usage.hits < %s RETURNING bucket""", (token, period, limit)).fetchone()
        if not row:
            message = "Попробуй через минуту." if period == "minute" else "Попробуй завтра."
            if kind == "cloud":
                reason = "Общий лимит ИИ исчерпан" if shared else "Ты использовал все попытки с ИИ"
                message = reason + " на сегодня. Лимит обновится в 00:00 МСК. Без ИИ можно продолжить сразу."
            scope = ("shared" if shared else "personal") if kind == "cloud" else period
            emit("letter.limit", reason=scope)
            raise Problem(429, message)
        return row[0]

    def failed_generation(self, provider_id, bucket, delay):
        # Refund the original day, even for an attempt spanning midnight. Keep
        # the minute guard and count potentially billable calls against the shared cap.
        with self.database.pool.connection() as db:
            keys = [self.usage_key("generate", "day"), self.usage_key("cloud", "day")]
            if delay:
                keys.append(self.usage_key("cloud", "day", shared=True))
            for token in keys:
                db.execute("UPDATE letter_usage SET hits=hits-1 WHERE owner=%s AND bucket=%s AND hits>0",
                           (token, bucket))
            if delay:
                db.execute("""INSERT INTO letter_provider_backoff (provider_id, retry_at)
                              VALUES (%s, clock_timestamp() + %s * interval '1 second')
                              ON CONFLICT (provider_id) DO UPDATE SET retry_at =
                                  GREATEST(letter_provider_backoff.retry_at, excluded.retry_at)""",
                           (provider_id, delay))

    def prepare(self, action: Generate):
        facts = action.model_dump(include={"title", "company", "description", "education",
                                           "skills", "experience"})
        with self.database.pool.connection() as db:
            if action.vacancyId:
                row = db.execute("SELECT payload FROM vacancies WHERE id=%s AND published_at IS NOT NULL",
                                 (action.vacancyId,)).fetchone()
                item = self.privacy.unpack(f"vacancy:{action.vacancyId}", row[0]) if row else {}
                if item.get("archived") or not item.get("published") or not item.get("url"):
                    raise Problem(404, "Вакансия больше не опубликована. Выбери другую.")
                if action.vacancyVersion is not None and item.get("version") != action.vacancyVersion:
                    raise Problem(410, "Вакансия изменилась. Обнови список и выбери её заново.")
                facts.update({key: item[key] for key in ("title", "company", "description")})
            if action.cloud:
                pause = db.execute("""SELECT ceil(extract(epoch FROM retry_at - now()))::int
                                      FROM letter_provider_backoff WHERE provider_id=%s AND retry_at>now()""",
                                   (action.aiId,)).fetchone()
                if pause:
                    emit("ai.cooldown", retry_after_s=pause[0])
                    raise Throttled(pause[0])
            self.reserve(db, "generate", "minute", 8)
            bucket = self.reserve(db, "generate", "day", 60)
            if action.cloud:
                self.reserve(db, "cloud", "day", 30)
                self.reserve(db, "cloud", "day", 500, shared=True)
        return facts, bucket

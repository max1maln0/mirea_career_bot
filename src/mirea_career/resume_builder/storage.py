"""All personal blobs are authenticated with the owner, record id and field as context."""

import json
from uuid import uuid4

from ..database import Database
from .photos import for_storage
from .templates import TEMPLATES, template_id


class Store:
    def __init__(self, db, owner, database: Database):
        self.db = db
        self.owner = owner
        self.cipher = database.cipher
        self.privacy = database.privacy
        self.tag = self.privacy.token("cv", owner)

    def seal(self, field, value):
        raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
        return self.cipher.seal(self.owner, field, raw)

    def read(self, field, blob):
        return self.cipher.read(self.owner, field, blob)

    def load(self):
        row = self.db.execute("SELECT state FROM cv_sessions WHERE owner=%s", (self.tag,)).fetchone()
        return json.loads(self.read("state", row[0])) if row else {}

    def save(self, state):
        if not state:
            self.db.execute("DELETE FROM cv_sessions WHERE owner=%s", (self.tag,))
            return
        self.db.execute(
            """INSERT INTO cv_sessions(owner, state) VALUES (%s,%s)
            ON CONFLICT(owner) DO UPDATE SET state=excluded.state, updated_at=now()""",
            (self.tag, self.seal("state", state)),
        )

    def photo(self):
        row = self.db.execute("SELECT photo FROM cv_sessions WHERE owner=%s", (self.tag,)).fetchone()
        return self.read("portrait", row[0]) if row and row[0] else None

    def set_photo(self, image):
        self.db.execute(
            "UPDATE cv_sessions SET photo=%s WHERE owner=%s",
            (self.seal("portrait", for_storage(image)) if image else None, self.tag),
        )

    def settings(self, lock=False):
        sql = "SELECT config, started, completed FROM cv_settings WHERE id=1"
        config, started, completed = self.db.execute(sql + (" FOR UPDATE" if lock else "")).fetchone()
        return self.privacy.unpack("cv:config", config), started, completed

    def configure(self, config):
        self.db.execute(
            "UPDATE cv_settings SET config=%s WHERE id=1", (self.privacy.pack("cv:config", config),)
        )

    def started(self):
        self.db.execute("UPDATE cv_settings SET started=started+1 WHERE id=1")

    def park(self, state):
        """Move the active draft and its portrait together inside the owner lock."""
        if draft := state.pop("draft", None):
            key = draft.setdefault("id", str(uuid4()))
            image = for_storage(self.photo())
            if not (draft["data"].keys() - {"_template"}) and not image:
                return
            self.db.execute(
                "INSERT INTO cv_drafts(owner,id,state,photo) VALUES (%s,%s,%s,%s)",
                (
                    self.tag,
                    key,
                    self.seal(f"draft:{key}", draft),
                    self.seal(f"draft:{key}:photo", image) if image else None,
                ),
            )
            self.set_photo(None)

    def overview(self):
        """Only open the latest draft. The home screen needs no document contents."""
        row = self.db.execute(
            """SELECT docs.total, draft.id, draft.state, draft.total
               FROM (SELECT count(*) AS total FROM cv_documents WHERE owner=%s) docs
               LEFT JOIN (
                   SELECT id, state, count(*) OVER () AS total FROM cv_drafts
                   WHERE owner=%s ORDER BY updated_at DESC, id LIMIT 1
               ) draft ON true""", (self.tag, self.tag)
        ).fetchone()
        documents, key, blob, count = row
        if key is None:
            return documents, 0, None
        draft = json.loads(self.read(f"draft:{key}", blob))
        return documents, count, (str(key), draft)

    def drafts(self):
        rows = self.db.execute(
            """SELECT id,state,updated_at AT TIME ZONE 'Europe/Moscow'
               FROM cv_drafts WHERE owner=%s ORDER BY updated_at DESC, id""",
            (self.tag,),
        )
        return [
            (str(key), json.loads(self.read(f"draft:{key}", blob)), date.strftime("%d.%m.%Y %H:%M"))
            for key, blob, date in rows
        ]

    def take_draft(self, key, *, discard=False):
        row = self.db.execute(
            "DELETE FROM cv_drafts WHERE owner=%s AND id=%s RETURNING state,photo", (self.tag, key)
        ).fetchone()
        if not row:
            raise ValueError("Черновик уже изменился. Открой «Черновики» заново.")
        if not discard:
            self.set_photo(self.read(f"draft:{key}:photo", row[1]) if row[1] else None)
            return json.loads(self.read(f"draft:{key}", row[0]))

    def count(self):
        query = "SELECT count(*) FROM cv_documents WHERE owner=%s"
        return self.db.execute(query, (self.tag,)).fetchone()[0]

    def draft_count(self):
        return self.db.execute("SELECT count(*) FROM cv_drafts WHERE owner=%s", (self.tag,)).fetchone()[0]

    def library(self):
        rows = self.db.execute(
            """SELECT id, answers, updated_at AT TIME ZONE 'Europe/Moscow' FROM cv_documents
            WHERE owner=%s ORDER BY updated_at DESC, id""",
            (self.tag,),
        )
        result = []
        for key, blob, date in rows:
            data = json.loads(self.read(f"{key}:data", blob))
            title = data.get("_title") or data["role"]
            result.append((str(key), title, TEMPLATES[template_id(data)].name, date.strftime("%d.%m.%Y")))
        return result

    def card(self, key):
        row = self.db.execute(
            """SELECT answers, updated_at AT TIME ZONE 'Europe/Moscow'
               FROM cv_documents WHERE owner=%s AND id=%s""", (self.tag, key)
        ).fetchone()
        if not row:
            raise ValueError("Резюме не найдено.")
        return json.loads(self.read(f"{key}:data", row[0])), row[1].strftime("%d.%m.%Y")

    def rename(self, key, title):
        """Only change private metadata. Keep any parked edit in sync under the owner lock."""
        data, _ = self.card(key)
        if title:
            data["_title"] = title
        else:
            data.pop("_title", None)
        updated = self.db.execute(
            """UPDATE cv_documents SET answers=%s, updated_at=now() WHERE owner=%s AND id=%s
               RETURNING updated_at AT TIME ZONE 'Europe/Moscow'""",
            (self.seal(f"{key}:data", data), self.tag, key),
        ).fetchone()
        for draft_id, draft, _ in self.drafts():
            if draft.get("original") != key:
                continue
            if title:
                draft["data"]["_title"] = title
            else:
                draft["data"].pop("_title", None)
            self.db.execute(
                "UPDATE cv_drafts SET state=%s WHERE owner=%s AND id=%s",
                (self.seal(f"draft:{draft_id}", draft), self.tag, draft_id),
            )
        return data, updated[0].strftime("%d.%m.%Y")

    def get(self, key):
        row = self.db.execute(
            "SELECT answers,photo FROM cv_documents WHERE owner=%s AND id=%s", (self.tag, key)
        ).fetchone()
        if not row:
            raise ValueError("Резюме не найдено.")
        return (
            json.loads(self.read(f"{key}:data", row[0])),
            self.read(f"{key}:photo", row[1]) if row[1] else None,
        )

    def files(self, key, kind):
        # Never fetch or decrypt the second blob for a single-file download.
        query, fields = {
            "pdf": ("SELECT pdf FROM cv_documents WHERE owner=%s AND id=%s", ("pdf",)),
            "docx": ("SELECT docx FROM cv_documents WHERE owner=%s AND id=%s", ("docx",)),
            "both": ("SELECT pdf,docx FROM cv_documents WHERE owner=%s AND id=%s", ("pdf", "docx")),
        }[kind]
        row = self.db.execute(query, (self.tag, key)).fetchone()
        if not row:
            raise ValueError("Резюме не найдено.")
        return {ext: self.read(f"{key}:{ext}", raw) for ext, raw in zip(fields, row, strict=True)}

    def publish(self, replace, answers, photo, pdf, docx):
        key = replace or str(uuid4())
        if replace:
            self.remove(replace)
        else:
            self.db.execute("UPDATE cv_settings SET completed=completed+1 WHERE id=1")
        self.db.execute(
            """INSERT INTO cv_documents(owner,id,answers,photo,pdf,docx)
            VALUES (%s,%s,%s,%s,%s,%s)""",
            (
                self.tag,
                key,
                self.seal(f"{key}:data", answers),
                self.seal(f"{key}:photo", for_storage(photo)) if photo else None,
                self.seal(f"{key}:pdf", pdf),
                self.seal(f"{key}:docx", docx),
            ),
        )
        return key

    def remove(self, key):
        if not self.db.execute(
            "DELETE FROM cv_documents WHERE owner=%s AND id=%s", (self.tag, key)
        ).rowcount:
            raise ValueError("Резюме не найдено.")

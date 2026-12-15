"""Student-owned profile and staff-only vacancy drafts."""
import time
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, field_validator, model_validator

from .consultations.errors import Problem
from .consultations.models import Model, StudentData, Text
from .consultations.reminders import clear_updates, preferences, schedule
from .consultations.validation import OPTIONS
from .database import Database
from .urls import checked_https


class ProfileEdit(Model):
    version: int = Field(ge=0, strict=True)
    data: StudentData | None = None
    consent: StrictBool = False
    updates: StrictBool | None = None
    reminders: StrictBool | None = None

    @model_validator(mode="after")
    def check_edit(self):
        if self.data is not None:
            if not self.consent or self.updates is not None or self.reminders is not None:
                raise ValueError("profile consent required")
        elif self.consent or self.updates is None or self.reminders is None:
            raise ValueError("missing preferences")
        return self


class Vacancy(Model):
    id: UUID
    version: int = Field(ge=0, strict=True)
    title: Text
    company: Text
    city: str = Field(default="", max_length=100)
    kind: Literal["internship", "job"]
    mode: Literal["office", "remote", "hybrid"]
    salary: str = Field(default="", max_length=80)
    description: str = Field(min_length=3, max_length=4000)
    url: str = Field(default="", max_length=500)
    archived: StrictBool = False

    @field_validator("url")
    @classmethod
    def validate_url(cls, value):
        return checked_https(value) if value else value

    @field_validator("title", "company", "city", "salary", "description")
    @classmethod
    def printable(cls, value, info):
        allowed = "\n\r\t" if info.field_name == "description" else ""
        if any(not c.isprintable() and c not in allowed for c in value):
            raise ValueError("invalid text")
        return value


class Cabinet:
    def __init__(self, database: Database):
        self.database = database
        self.privacy = database.privacy

    def vacancies(self):
        with self.database.pool.connection() as db:
            return [self.privacy.unpack(f"vacancy:{key}", blob)
                    for key, blob in db.execute("SELECT id, payload FROM vacancies ORDER BY seq DESC")]

    def save_vacancy(self, draft):
        item = draft.model_dump(mode="json")
        with self.database.edit_record("vacancy", item["id"]) as db:
            row = db.execute("SELECT payload FROM vacancies WHERE id=%s", (item["id"],)).fetchone()
            context = f"vacancy:{item['id']}"
            if (self.privacy.unpack(context, row[0])["version"] if row else 0) != draft.version:
                raise Problem(409, "Вакансия изменилась. Обновите список и проверьте данные.")
            item["version"] += 1
            db.execute("""INSERT INTO vacancies(id, payload) VALUES (%s, %s)
                          ON CONFLICT (id) DO UPDATE SET payload=EXCLUDED.payload, seq=DEFAULT""",
                       (item["id"], self.privacy.pack(context, item)))
        return item

    def profile(self, user):
        with self.database.pool.connection() as db:
            return preferences(db, self.privacy, user)

    def update(self, user, edit):
        with self.database.calendar_write() as db:
            owner = self.privacy.owner(user)
            profile = preferences(db, self.privacy, user)
            if edit.version != profile["version"]:
                raise Problem(409, "Профиль изменился. Открой его заново и проверь данные.")
            profile["version"] += 1
            if edit.data is not None:
                profile.update(data=edit.data.model_dump(), acceptedAt=int(time.time()), consentVersion=OPTIONS["consent"]["version"])
            else:
                profile.update(updates=edit.updates, reminders=edit.reminders)
                for row in db.execute("SELECT id, owner, payload FROM consultations WHERE owner=%s", (owner,)):
                    item = self.privacy.item(*row)
                    if not edit.updates:
                        clear_updates(db, item["id"])
                    schedule(db, item, profile)
            db.execute("""INSERT INTO student_profiles(owner, payload) VALUES (%s, %s)
                          ON CONFLICT (owner) DO UPDATE SET payload=EXCLUDED.payload""",
                       (owner, self.privacy.pack(f"profile:{owner.hex()}", profile)))
            return profile

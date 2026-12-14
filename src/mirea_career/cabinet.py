"""Student-owned profile and staff-only vacancy drafts."""
import json
import sqlite3
import time
from contextlib import closing
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, field_validator, model_validator

from .consultations.errors import Problem
from .consultations.models import Model, StudentData, Text
from .consultations.reminders import clear_updates, preferences, schedule
from .consultations.validation import OPTIONS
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
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS vacancies (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")

    def vacancies(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM vacancies ORDER BY rowid DESC")]

    def save_vacancy(self, draft):
        item = draft.model_dump(mode="json")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM vacancies WHERE id=?", (item["id"],)).fetchone()
            if (json.loads(row[0])["version"] if row else 0) != draft.version:
                raise Problem(409, "Вакансия изменилась. Обновите список и проверьте данные.")
            item["version"] += 1
            db.execute("INSERT OR REPLACE INTO vacancies VALUES (?, ?)", (item["id"], json.dumps(item)))
        return item

    def profile(self, user):
        with closing(sqlite3.connect(self.path)) as db:
            return preferences(db, user)

    def update(self, user, edit):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            profile = preferences(db, user)
            if edit.version != profile["version"]:
                raise Problem(409, "Профиль изменился. Открой его заново и проверь данные.")
            profile["version"] += 1
            if edit.data is not None:
                profile.update(data=edit.data.model_dump(), acceptedAt=int(time.time()), consentVersion=OPTIONS["consent"]["version"])
            else:
                profile.update(updates=edit.updates, reminders=edit.reminders)
                for (raw,) in db.execute("SELECT payload FROM consultations WHERE owner=?", (user,)):
                    item = json.loads(raw)
                    if not edit.updates:
                        clear_updates(db, item["id"])
                    schedule(db, item, profile)
            db.execute("INSERT OR REPLACE INTO student_profiles VALUES (?, ?)", (user, json.dumps(profile)))
            return profile

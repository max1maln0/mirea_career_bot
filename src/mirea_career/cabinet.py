"""Student profiles and vacancies published by Career Centre staff."""
import re
import time
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, field_validator, model_validator

from .consultations.errors import Problem
from .consultations.models import Model, StudentData, Text
from .consultations.reminders import clear_updates, preferences, schedule
from .consultations.validation import OPTIONS
from .database import Database
from .letters.models import Background, CareerData
from .letters.storage import Library
from .urls import checked_https


class ProfileEdit(Model):
    version: int = Field(ge=0, strict=True)
    data: StudentData | None = None
    career: CareerData | None = None
    consent: StrictBool = False
    updates: StrictBool | None = None
    reminders: StrictBool | None = None

    @model_validator(mode="after")
    def check_edit(self):
        if self.career is not None and not set(Background.model_fields) <= self.career.model_fields_set:
            raise ValueError("incomplete career profile")
        if self.data is not None or self.career is not None:
            if not self.consent or self.updates is not None or self.reminders is not None:
                raise ValueError("profile consent required")
        elif self.consent or self.updates is None or self.reminders is None:
            raise ValueError("missing preferences")
        return self


def salary_in_rubles(value: str) -> str | None:
    if not value:
        return ""
    if value.casefold().replace("ё", "е") == "по договоренности":
        return "По договорённости"
    # Accept both the editor's bare amounts and previously saved ruble labels.
    amount = r"([0-9]+(?: [0-9]{3})*) *(?:₽|руб(?:лей|ля|ль)?\.?|р\.|rub)?"
    match = re.fullmatch(r"(?:(от|до) *)?" + amount + r"(?: *(?:[-–—]|до) *" + amount + r")?",
                         value, re.IGNORECASE)
    if not match:
        return None
    prefix, low, high = match.groups()
    start = int(low.replace(" ", ""))
    if high:
        end = int(high.replace(" ", ""))
        if (prefix or "").lower() == "до" or end < start:
            return None
        text = f"{start:,} – {end:,}"
    else:
        text = (prefix.lower() + " " if prefix else "") + f"{start:,}"
    result = text.replace(",", " ") + " ₽"
    return result if len(result) <= 80 else None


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
    published: StrictBool = False

    @model_validator(mode="after")
    def check_publication(self):
        if self.published and (self.archived or not self.url):
            raise ValueError("publication requires an active vacancy with a reply link")
        return self

    @field_validator("salary")
    @classmethod
    def normalize_spaces(cls, value):
        return value.replace("\u00a0", " ").replace("\u202f", " ")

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

    def vacancies(self, staff=False):
        sql = "SELECT id, payload, published_at FROM vacancies"
        if staff:
            sql += " ORDER BY seq DESC"
        else:
            sql += " WHERE published_at IS NOT NULL ORDER BY published_at DESC, seq DESC"
        with self.database.pool.connection() as db:
            items = []
            for key, blob, published_at in db.execute(sql):
                item = self.privacy.unpack(f"vacancy:{key}", blob)
                # A legacy payload without an explicit publication flag is a draft.
                item["published"] = bool(published_at and item.get("published") and not item.get("archived"))
                salary = item.get("salary", "")
                item["salary"] = salary_in_rubles(salary) or salary
                if staff:
                    items.append(item)
                elif item["published"] and item.get("url"):
                    card = {field: item[field] for field in (
                        "id", "title", "company", "city", "kind", "mode", "salary", "description", "url",
                    )}
                    items.append({**card, "version": item.get("version"), "publishedAt": published_at.isoformat()})
            return items

    def save_vacancy(self, draft):
        item = draft.model_dump(mode="json")
        with self.database.edit_record("vacancy", item["id"]) as db:
            row = db.execute("SELECT payload FROM vacancies WHERE id=%s", (item["id"],)).fetchone()
            context = f"vacancy:{item['id']}"
            previous = self.privacy.unpack(context, row[0]) if row else {}
            if previous.get("version", 0) != draft.version:
                raise Problem(409, "Вакансия изменилась. Обновите список и проверьте данные.")
            salary = salary_in_rubles(draft.salary)
            if salary is not None:
                item["salary"] = salary
            elif draft.salary != previous.get("salary"):
                # Legacy free text can still be archived or edited without changing pay.
                raise Problem(422, "Укажите зарплату в рублях, например 55000, от 55000 или 55000–80000.")
            item["version"] += 1
            db.execute("""
                INSERT INTO vacancies(id, payload, published_at)
                VALUES (%s, %s, CASE WHEN %s THEN now() END)
                ON CONFLICT (id) DO UPDATE SET payload=EXCLUDED.payload, seq=DEFAULT,
                    published_at=CASE WHEN EXCLUDED.published_at IS NOT NULL
                                      THEN COALESCE(vacancies.published_at, EXCLUDED.published_at) END
            """, (item["id"], self.privacy.pack(context, item), draft.published))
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
            # Same transaction and version check as the legacy letter editor.
            # Only StudentData goes into the consultation profile.
            if edit.career is not None:
                library = Library(self.database, user)
                self.database.lock_record(db, "letter", library.owner.hex())
                library.save_profile(db, edit.career)
            if edit.data is not None:
                profile.update(data=edit.data.model_dump(), acceptedAt=int(time.time()), consentVersion=OPTIONS["consent"]["version"])
            elif edit.career is None:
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

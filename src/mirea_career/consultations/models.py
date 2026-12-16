import itertools
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from mirea_career.urls import checked_https

from .validation import OPTIONS, bookable, validate_student_field

MOSCOW = timezone(timedelta(hours=3))
Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Text = Annotated[str, Field(min_length=1, max_length=160)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Interval(Model):
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    start: Clock = Field(alias="from")
    to: Clock

    @model_validator(mode="after")
    def check_time(self) -> Self:
        if not bookable(date.fromisoformat(self.date)):
            raise ValueError("day off")
        now = datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M")
        if self.start >= self.to or f"{self.date} {self.start}" <= now:
            raise ValueError("invalid time")
        return self


class Options(Model):
    intervals: list[Interval] = Field(min_length=2, max_length=3)

    @field_validator("intervals")
    @classmethod
    def ordered(cls, values: list[Interval]) -> list[Interval]:
        if len({slot.date for slot in values}) < 2:
            raise ValueError("two different days required")
        values.sort(key=lambda slot: (slot.date, slot.start))
        for a, b in itertools.pairwise(values):
            if a.date == b.date and a.to > b.start:
                raise ValueError("overlap")
        return values


class StudentData(Model):
    fullName: str = Field(min_length=2, max_length=150)
    birthDate: str = Field(default="", max_length=10)
    phone: str = Field(max_length=24, pattern=r"^\+?[0-9 ()\-\u00a0\u202f\u2010-\u2014\u2212]+$")
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    institute: Text
    course: Text
    group: str = Field(default="", max_length=40, validate_default=True)
    direction: Text
    check_student = field_validator(
        "fullName", "birthDate", "phone", "email", "institute", "group", "course", "direction"
    )(validate_student_field)


class Request(Options, StudentData):
    id: UUID
    consent: bool = Field(strict=True)

    @field_validator("consent")
    @classmethod
    def require_consent(cls, value: bool) -> bool:
        if not value:
            raise ValueError("consent required")
        return value

    topic: Text
    comment: str = Field(default="", max_length=1000, validate_default=True)
    format: Literal["online", "in_person", "any"]

    check_topic = field_validator("topic", "comment")(validate_student_field)


class Appointment(Interval):
    format: Literal["online", "in_person"]
    location: str = Field(default="", max_length=500, validate_default=True)

    @field_validator("location")
    @classmethod
    def check_location(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("format") == "in_person":
            return OPTIONS["office"]
        return checked_https(value) if value else ""


class Change(Model):
    version: int = Field(ge=1, strict=True)
    action: Literal["cancel", "accept", "times", "confirm", "offer", "link", "result"]
    outcome: Literal["conducted", "no_show"] | None = None
    note: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=500)
    link: str | None = Field(default=None, max_length=500, validate_default=True)
    intervals: list[Interval] | None = Field(default=None, min_length=1, max_length=3)
    appointment: Appointment | None = None

    @field_validator("link")
    @classmethod
    def check_link(cls, value: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("action") == "link":
            return checked_https(value or "")
        if value is not None:
            raise ValueError("unexpected link")
        return None

    @model_validator(mode="after")
    def check_action(self) -> Self:
        if (self.action == "result") != (self.outcome is not None):
            raise ValueError("invalid outcome")
        if self.note is not None and (self.action not in ("result", "cancel") or
                any(not c.isprintable() and c not in "\r\n\t" for c in self.note)):
            raise ValueError("invalid note")
        if self.reason is not None and (self.action != "cancel" or not any(c.isalpha() for c in self.reason)
                or any(not c.isprintable() and c not in "\r\n\t" for c in self.reason)):
            raise ValueError("invalid reason")
        if self.action != "times" and self.intervals is not None:
            raise ValueError("unexpected intervals")
        if self.action not in ("offer", "confirm") and self.appointment is not None:
            raise ValueError("unexpected appointment")
        if self.action == "times":
            self.intervals = Options.model_validate({"intervals": self.intervals}).intervals
        if self.action in ("offer", "confirm") and not self.appointment:
            raise ValueError("missing appointment")
        return self

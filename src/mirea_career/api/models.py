import itertools
import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)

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
        date.fromisoformat(self.date)
        now = datetime.now(MOSCOW).strftime("%Y-%m-%d %H:%M")
        if self.start >= self.to or f"{self.date} {self.start}" <= now:
            raise ValueError("invalid time")
        return self


class Options(Model):
    intervals: list[Interval] = Field(min_length=1, max_length=3)

    @field_validator("intervals")
    @classmethod
    def ordered(cls, values: list[Interval]) -> list[Interval]:
        values.sort(key=lambda slot: (slot.date, slot.start))
        for a, b in itertools.pairwise(values):
            if a.date == b.date and a.to > b.start:
                raise ValueError("overlap")
        return values


class Request(Options):
    id: UUID
    fullName: str = Field(min_length=2, max_length=150)
    phone: str = Field(max_length=24, pattern=r"^\+?[0-9 ()-]+$")
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    institute: Text
    group: str = Field(min_length=1, max_length=40)
    course: Text
    direction: Text
    comment: str = Field(default="", max_length=1000)
    topic: Text
    format: Literal["online", "in_person", "any"]

    @field_validator("phone")
    @classmethod
    def phone_digits(cls, value: str) -> str:
        if not re.fullmatch(r"[78]?[0-9]{10}", re.sub(r"\D", "", value)):
            raise ValueError("invalid phone")
        return value


class Appointment(Interval):
    format: Literal["online", "in_person"]
    location: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_location(self) -> Self:
        if self.format == "online":
            raw = self.location
            if (not raw.startswith("https://") or "\\" in raw or "@" in raw[8:].split("/")[0]
                    or any(ch.isspace() or not ch.isprintable() for ch in raw)):
                raise ValueError("invalid meeting URL")
            url = HttpUrl(raw)
            if url.scheme != "https" or not url.host or url.username or url.password:
                raise ValueError("invalid meeting URL")
            self.location = str(url)
        return self


class Change(Model):
    version: int = Field(ge=1, strict=True)
    action: Literal["cancel", "accept", "times", "confirm", "offer"]
    intervals: list[Interval] | None = Field(default=None, min_length=1, max_length=3)
    appointment: Appointment | None = None

    @model_validator(mode="after")
    def check_action(self) -> Self:
        if self.action != "times" and self.intervals is not None:
            raise ValueError("unexpected intervals")
        if self.action not in ("offer", "confirm") and self.appointment is not None:
            raise ValueError("unexpected appointment")
        if self.action == "times":
            self.intervals = Options.model_validate({"intervals": self.intervals}).intervals
        if self.action in ("offer", "confirm") and not self.appointment:
            raise ValueError("missing appointment")
        return self

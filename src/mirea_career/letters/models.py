"""Request contracts for both entry points. Never include request data in validation messages."""
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, StrictBool, TypeAdapter, field_validator, model_validator

from ..consultations.models import Model

Style = Literal["business", "natural", "short"]
Version = Annotated[int, Field(strict=True, gt=0, le=2147483647)]


class Input(Model):
    @field_validator("title", "company", "description", "education", "skills", "experience",
                     "motivation", "text", mode="before", check_fields=False)
    @classmethod
    def clean(cls, value, info):
        if not isinstance(value, str):
            return value
        allowed = "\n" if info.field_name in ("description", "education", "skills", "experience", "motivation", "text") else ""
        value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
        if any(not (c.isprintable() or c in allowed or c in "\u00a0\u202f\u200d") for c in value):
            raise ValueError("invalid text")
        return value.strip()


class Background(Input):
    education: str = Field(default="", max_length=300)
    skills: str = Field(default="", max_length=500)
    experience: str = Field(default="", max_length=1200)
    noExperience: StrictBool = False

    @model_validator(mode="after")
    def check_background(self) -> Self:
        if self.noExperience and self.experience:
            raise ValueError("ambiguous experience")
        if any(len(value) == 1 for value in (self.education, self.skills, self.experience)):
            raise ValueError("incomplete field")
        return self


class CareerData(Background):
    version: int = Field(strict=True, ge=0, le=2147483647)


class Profile(CareerData):
    action: Literal["profile"]
    consent: StrictBool

    @model_validator(mode="after")
    def confirm(self) -> Self:
        if not self.consent:
            raise ValueError("missing consent")
        return self


class Generate(Background):
    action: Literal["generate"]
    consent: StrictBool
    vacancyId: UUID | None = None
    vacancyVersion: Version | None = None
    title: str = Field(default="", max_length=140)
    company: str = Field(default="", max_length=140)
    description: str = Field(default="", max_length=6000)
    # Older Mini App clients may still submit this field. Never use it in a new draft.
    motivation: str = Field(default="", max_length=400, exclude=True)
    style: Style = "natural"
    variant: int = Field(default=0, ge=0, le=3, strict=True)
    cloud: StrictBool = False
    aiId: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    aiContext: Literal["matches-v1"] | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.consent:
            raise ValueError("missing consent")
        if not self.cloud and (self.aiId is not None or self.aiContext is not None):
            raise ValueError("unexpected provider")
        if self.vacancyId is None:
            if self.vacancyVersion is not None or len(self.title) < 2 or len(self.description) < 3:
                raise ValueError("missing vacancy")
        elif self.title or self.company or self.description:
            raise ValueError("ambiguous vacancy")
        if not self.education or not self.skills or not (self.experience or self.noExperience):
            raise ValueError("missing background")
        return self


class Read(Input):
    action: Literal["open", "resume"]
    id: UUID


class Save(Input):
    action: Literal["save"]
    title: str = Field(min_length=1, max_length=160)
    company: str = Field(default="", max_length=160)
    style: Style
    text: str = Field(min_length=10, max_length=1800)
    consent: StrictBool
    id: UUID | None = None
    version: Version | None = None

    @model_validator(mode="after")
    def confirm(self) -> Self:
        if not self.consent or (self.id is None) != (self.version is None):
            raise ValueError("invalid save")
        return self


class Delete(Input):
    action: Literal["delete"]
    id: UUID
    version: Version


command = TypeAdapter(Annotated[Generate | Profile | Save | Read | Delete, Field(discriminator="action")])

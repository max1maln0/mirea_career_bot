"""The stored ID selects a built-in layout only. Old answers have no ID."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Template:
    name: str
    description: str
    sidebar: str
    ink: str
    accent: str
    rule: str
    portrait: int


DEFAULT = "profile"
TEMPLATES = {
    DEFAULT: Template(
        "Профиль",
        "Зелёная колонка",
        "264B53",
        "142E35",
        "FFFFFF",
        "56767D",
        114,
    ),
    "atlantic": Template(
        "Атлантика",
        "Синяя шапка",
        "EAF2F6",
        "132B48",
        "086B78",
        "B7CFD7",
        126,
    ),
    "north": Template(
        "Север",
        "Синий и золото",
        "182D42",
        "182D42",
        "ECD2A2",
        "52606B",
        142,
    ),
}


def template_id(data):
    key = data.get("_template")
    return key if key in TEMPLATES else DEFAULT

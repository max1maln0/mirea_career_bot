"""Content, typography and text measurements shared by both export formats."""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from mirea_career.urls import checked_https

from .photos import as_png
from .symbols import symbol
from .templates import DEFAULT, TEMPLATES, template_id

FONTS = Path(__file__).parent / "fonts"
for face in ("DejaVuSans", "DejaVuSans-Bold", "DejaVuSerif-Bold"):
    pdfmetrics.registerFont(TTFont(face, str(FONTS / (face + ".ttf"))))
DEFAULT_COLOR = TEMPLATES[DEFAULT].sidebar
HEADINGS = (
    "Контакты",
    "Условия работы",
    "Навыки",
    "Языки",
    "О себе",
    "Опыт и стажировки",
    "Проекты и достижения",
    "Образование",
    "Курсы и сертификаты",
)
STYLES = {
    # size, bold, space before, colour on paper, colour on dark
    "name": (26, True, 0, "172F36", "FFFFFF"),
    "role": (10.4, True, 8, "172F36", "D6E7EB"),
    "section": (17.8, True, 34, "142E35", "FFFFFF"),
    "title": (10.6, True, 11, "142E35", "FFFFFF"),
    "meta": (9, False, 4, "445D63", "DCEAEC"),
    "text": (10.3, False, 9, "152D34", "F4FAFB"),
    "bullet": (10.2, False, 6, "152D34", "F4FAFB"),
    "link": (10, False, 4, "166376", "F4FAFB"),
}


@dataclass(frozen=True)
class Line:
    style: str
    text: str
    href: str = ""
    icon: str = ""


def period(start, end):
    months = (
        "январь",
        "февраль",
        "март",
        "апрель",
        "май",
        "июнь",
        "июль",
        "август",
        "сентябрь",
        "октябрь",
        "ноябрь",
        "декабрь",
    )

    def label(value):
        if value == "По настоящее время":
            return value.lower()
        month, year = value.split(".")
        return months[int(month) - 1] + " " + year

    first = label(start).capitalize()
    if start[-4:] == end[-4:]:
        first = first.split()[0]
    return first + " — " + label(end)


def columns(data, headings, template=DEFAULT):
    identity = []
    sections = {}

    def add(target, style, value, href="", icon=""):
        if value:
            target.append(Line(style, value, href, icon))

    def section(label, rows):
        if rows:
            icon = label if label in HEADINGS[4:] and template == "atlantic" else ""
            sections[label] = [Line("section", headings.get(label, label), icon=icon), *rows]

    def bullets(rows, value):
        for part in value.splitlines():
            if part.strip(" -•"):
                add(rows, "bullet", part.strip(" -•"))

    add(identity, "name", data["name"] if template == "atlantic" else data["name"].replace(" ", "\n", 1))
    add(identity, "role", data["role"])
    if birthday := data.get("birthDate"):
        add(identity, "text", "Дата рождения · " + birthday)
    rows = []
    add(rows, "text", data.get("city"), icon="city" if template != DEFAULT else "")
    for key, prefix in (("phone", "tel:"), ("email", "mailto:"), ("telegram", "https://t.me/")):
        if val := data.get(key):
            target = val.removeprefix("@") if key == "telegram" else val
            if key == "phone":
                target = "".join(c for c in val if c in "+0123456789")
            add(rows, "link", val, prefix + quote(target, safe="@+"), key if template != DEFAULT else "")
    section("Контакты", rows)
    rows = []
    for key, prefix in (
        ("salary", ""),
        ("employment", ""),
        ("mode", ""),
        ("schedule", ""),
        ("relocation", "Переезд · "),
        ("travel", "Командировки · "),
    ):
        if val := data.get(key):
            for entry in val if isinstance(val, list) else [val]:
                add(rows, "text", prefix + ("Гибридный формат" if entry == "Гибрид" else entry))
    section("Условия работы", rows)
    skills = data.get("skills", [])
    group = 1 if template == "north" and len(skills) <= 8 else 2
    section("Навыки", [Line("text", " · ".join(skills[i : i + group])) for i in range(0, len(skills), group)])
    section(
        "Языки",
        [Line("text", x["language"] + " — " + x["fluency"]) for x in data.get("languages", [])],
    )
    if data.get("about"):
        section("О себе", [Line("text", data["about"])])
    rows = []
    for job in data.get("jobs", []):
        add(rows, "title", job["position"] + " · " + job["company"])
        add(rows, "meta", period(job["since"], job["until"]))
        bullets(rows, job.get("tasks", ""))
        bullets(rows, job.get("results", ""))
    section("Опыт и стажировки", rows)
    projects, courses = [], []
    for item in data.get("projects", []):
        rows = courses if item["kind"] in ("Курс", "Сертификат") else projects
        compact = rows is courses and not item.get("org")
        add(rows, "title", item["title"] + (" · " + item["year"] if compact and item.get("year") else ""))
        if not compact:
            add(rows, "meta", " · ".join(filter(None, (item["kind"], item.get("org"), item.get("year")))))
        bullets(rows, item.get("result", ""))
        if val := item.get("link"):
            add(rows, "link", val, checked_https(val))
    section("Проекты и достижения", projects)
    rows = []
    for prefix in ("master_", ""):
        if prefix and not data.get("master_school"):
            continue
        level = "Магистратура" if prefix else data.get("level")
        add(rows, "title", data.get(prefix + "school"))
        year = data.get(prefix + "graduation")
        info = [level, data.get(prefix + "course"), "Выпуск " + year if year else None]
        add(rows, "meta", " · ".join(filter(None, info)))
        add(
            rows,
            "text",
            " · ".join(data[prefix + k] for k in ("faculty", "direction") if data.get(prefix + k)),
        )
    section("Образование", rows)
    section("Курсы и сертификаты", courses)
    order = HEADINGS[:4] if template == DEFAULT else ("Контакты", "Навыки", "Языки", "Условия работы")
    left = [line for key in order for line in sections.get(key, [])]
    right = [line for key in HEADINGS[4:] for line in sections.get(key, [])]
    if template == DEFAULT:
        left = identity + left
    elif template == "north":
        right = identity + right
    return left, right, identity if template == "atlantic" else []


def wrap(text, font, size, width):
    for paragraph in text.splitlines():
        rest = paragraph.strip()
        while rest:
            length, end = 0, 0
            for char in rest:
                length += pdfmetrics.stringWidth(char, font, size)
                if length > width:
                    break
                end += 1
            if end < len(rest):
                boundary = rest.rfind(" ", 0, end + 1)
                end = boundary if boundary > 0 else max(1, end)
            yield rest[:end]
            rest = rest[end:].lstrip()


@dataclass(frozen=True)
class Layout:
    template: str
    sidebar: str
    photo: bytes | None
    side: list[Line]
    body: list[Line]
    header: list[Line]

    @property
    def theme(self):
        return TEMPLATES[self.template]

    @property
    def atlantic(self):
        return self.template == "atlantic"

    @property
    def portrait(self):
        return self.theme.portrait if self.photo else 0


def layout(data, photo, color, headings):
    key = template_id(data)
    if photo:
        frame = {"north": "#ECD2A2", "atlantic": "#FFFFFF"}.get(key)
        photo = as_png(photo, framed=True, frame_color=frame or (255, 255, 255, 68))
    return Layout(
        key, color if key == DEFAULT else TEMPLATES[key].sidebar, photo, *columns(data, headings or {}, key)
    )


def typography(line, zone, design):
    kind = line.style
    size, bold, gap, ink, light = STYLES[kind]
    serif = kind in ("name", "section")
    if zone == "side":
        size = {"section": 13.8, "text": 9.5, "link": 9.5}.get(kind, size)
        if kind in ("text", "link"):
            gap = 4 if line.icon else 2
        ink = light
        if design.atlantic:
            ink = design.theme.ink
            if kind == "section":
                size = 13
        elif design.template == "north" and kind == "section":
            ink = design.theme.accent
    elif zone == "header":
        size = {"name": 32, "role": 15, "text": 10}[kind]
        ink = "A6E5E0" if kind == "role" else "FFFFFF"
    elif design.template != DEFAULT:
        if kind in ("section", "title", "name"):
            ink = design.theme.ink
        if kind == "section":
            size, gap = (15, 30) if design.atlantic else (15.8, 24)
        if kind == "name":
            size = 34
        if kind == "role":
            size, ink = 13, "40607A"
        if kind == "meta" and design.atlantic:
            ink = design.theme.accent
        if kind in ("text", "bullet"):
            size = 10.1
    font = (
        "DejaVuSerif-Bold" if serif and not design.atlantic else "DejaVuSans-Bold" if bold else "DejaVuSans"
    )
    return size, font, gap, ink


def icon_size(line):
    return 23 if line.style == "section" else 11


def icon_png(line, design):
    if line.style == "section":
        return symbol(line.icon, "FFFFFF", design.theme.ink)
    return symbol(line.icon, design.theme.accent)


def fit(line, zone, design, width):
    size, font, gap, color = typography(line, zone, design)
    if line.style in ("role", "name"):
        parts = line.text.split() if line.style == "name" and not design.atlantic else [line.text]
        longest = max(pdfmetrics.stringWidth(s, font, size) for s in parts)
        floor = 17 if line.style == "name" else 9.2 if zone == "side" else 12
        size = max(floor, min(size, size * width / max(1, longest)))
    return size, font, gap, color


@dataclass(frozen=True)
class Row:
    line: Line
    text: str
    face: str
    size: float
    ink: str
    gap: float
    indent: float
    leading: float
    first: bool
    keep: bool


def rows(lines, zone, design, width):
    for index, line in enumerate(lines):
        size, font, gap, color = fit(line, zone, design, width)
        if zone == "side" and index and lines[index - 1].style == "section":
            gap = 8
        indent = icon_size(line) + 6 if line.icon else 12 if line.style == "bullet" else 0
        pieces = list(wrap(line.text, font, size, width - indent))
        for i, piece in enumerate(pieces):
            keep = line.style in ("section", "title", "name") or (i == 0 and len(pieces) > 1)
            leading = size * (1.13 if line.style == "name" else 1.33)
            if line.icon and not i:
                leading = max(leading, icon_size(line))
            yield Row(line, piece, font, size, color, 0 if i else gap, indent, leading, not i, keep)


def banner_height(design):
    if not design.header:
        return 0
    content = rows(design.header, "header", design, A4[0] * 0.64 - 65)
    return max(132, 58 + sum(row.gap + row.leading for row in content))

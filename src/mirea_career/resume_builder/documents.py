"""PDF and editable Word output from the same ordered set of paragraphs."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from threading import Lock
from urllib.parse import quote

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from mirea_career.urls import checked_https

from .photos import as_png

FONTS = Path(__file__).parent / "fonts"
for face in ("DejaVuSans", "DejaVuSans-Bold", "DejaVuSerif-Bold"):
    pdfmetrics.registerFont(TTFont(face, str(FONTS / (face + ".ttf"))))
RENDER = Lock()
DEFAULT_COLOR = "264B53"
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


def columns(data, headings):
    left, right = [], []

    def add(target, style, value, href=""):
        if value:
            target.append(Line(style, value, href))

    def section(target, label, rows):
        if rows:
            add(target, "section", headings.get(label, label))
            target.extend(rows)

    def bullets(rows, value):
        for part in value.splitlines():
            if part.strip(" -•"):
                add(rows, "bullet", part.strip(" -•"))

    add(left, "name", data["name"].replace(" ", "\n", 1))
    add(left, "role", data["role"])
    if birthday := data.get("birthDate"):
        add(left, "text", "Дата рождения · " + birthday)
    rows = []
    add(rows, "text", data.get("city"))
    for key, prefix in (("phone", "tel:"), ("email", "mailto:"), ("telegram", "https://t.me/")):
        if val := data.get(key):
            target = val.removeprefix("@") if key == "telegram" else val
            if key == "phone":
                target = "".join(c for c in val if c in "+0123456789")
            add(rows, "link", val, prefix + quote(target, safe="@+"))
    section(left, "Контакты", rows)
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
    section(left, "Условия работы", rows)
    skills = data.get("skills", [])
    section(left, "Навыки", [Line("text", " · ".join(skills[i : i + 2])) for i in range(0, len(skills), 2)])
    section(
        left,
        "Языки",
        [Line("text", x["language"] + " — " + x["fluency"]) for x in data.get("languages", [])],
    )
    if data.get("about"):
        section(right, "О себе", [Line("text", data["about"])])
    rows = []
    for job in data.get("jobs", []):
        add(rows, "title", job["position"] + " · " + job["company"])
        add(rows, "meta", period(job["since"], job["until"]))
        bullets(rows, job.get("tasks", ""))
        bullets(rows, job.get("results", ""))
    section(right, "Опыт и стажировки", rows)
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
    section(right, "Проекты и достижения", projects)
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
    section(right, "Образование", rows)
    section(right, "Курсы и сертификаты", courses)
    return left, right


def style(line, dark):
    size, bold, gap, ink, light = STYLES[line.style]
    if dark:
        size = {"section": 13.8, "text": 9.5, "link": 9.5}.get(line.style, size)
        if line.style in ("text", "link"):
            gap = 2
    return size, bold, gap, light if dark else ink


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


def pages(lines, dark, width, height, photo):
    items = []
    for line in lines:
        size, bold, gap, color = style(line, dark)
        font = (
            "DejaVuSerif-Bold"
            if line.style in ("name", "section")
            else "DejaVuSans-Bold"
            if bold
            else "DejaVuSans"
        )
        if dark and line.style == "role":
            size = max(9.2, min(size, size * width / pdfmetrics.stringWidth(line.text, font, size)))
        if dark and line.style == "name":
            longest = max(pdfmetrics.stringWidth(word, font, size) for word in line.text.split())
            size = max(17, min(size, size * width / longest))
        if dark and items and items[-1][-1] == "section":
            gap = 8
        indent = 12 if line.style == "bullet" else 0
        pieces = list(wrap(line.text, font, size, width - indent))
        for i, piece in enumerate(pieces):
            keep = line.style in ("section", "title", "name") or (i == 0 and len(pieces) > 1)
            kind = "continuation" if indent and i else line.style
            leading = size * (1.13 if kind == "name" else 1.33)
            items.append((piece, font, size, color, 0 if i else gap, line.href, keep, leading, kind))
    pages_ = [[]]
    y = 136 if dark and photo else 0
    for i, (text, font, size, color, gap, href, keep, leading, kind) in enumerate(items):
        needed = leading + gap
        if keep:
            for following in items[i + 1 : i + 9]:
                needed += following[7] + following[4]
                if not following[6]:
                    break
        if y and y + needed > height:
            pages_.append([])
            y = 0
        rule = kind == "section" and gap and y > 0
        y += gap if y else 0
        pages_[-1].append((text, font, size, color, y + size, href, kind, rule))
        y += leading
    return pages_


def pdf(cols, photo, color):
    out = BytesIO()
    canvas = Canvas(out, pagesize=A4, pageCompression=1)
    canvas.setTitle("Резюме")
    w, h = A4
    split = w * 0.36
    left = pages(cols[0], True, split - 60, h - 85, photo)
    right = pages(cols[1], False, w - split - 65, h - 85, None)
    count = max(len(left), len(right))
    for n in range(count):
        canvas.setFillColor(HexColor("#" + color))
        canvas.rect(0, 0, split, h, fill=1, stroke=0)
        if not n and photo:
            canvas.drawImage(ImageReader(BytesIO(photo)), (split - 114) / 2, h - 159, 114, 114, mask="auto")
        for group, x in ((left, 30), (right, split + 32)):
            if n >= len(group):
                continue
            for text, face, size, ink, y, href, kind, rule in group[n]:
                baseline = h - 45 - y
                if rule:
                    line_y = baseline + size + 15
                    canvas.setStrokeColor(HexColor("#56767D" if group is left else "#CFDADD"))
                    canvas.setLineWidth(0.55)
                    canvas.line(x, line_y, split - 30 if group is left else w - 33, line_y)
                canvas.setFillColor(HexColor("#" + ink))
                canvas.setFont(face, size)
                if kind == "bullet":
                    canvas.setFillColor(HexColor("#41636B"))
                    canvas.circle(x + 2, baseline + 3, 1.45, fill=1, stroke=0)
                    canvas.setFillColor(HexColor("#" + ink))
                canvas.drawString(x + (12 if kind in ("bullet", "continuation") else 0), baseline, text)
                if href:
                    canvas.linkURL(
                        href,
                        (x, baseline - 2, x + pdfmetrics.stringWidth(text, face, size), baseline + size),
                    )
        if count > 1:
            canvas.setFont("DejaVuSans", 8)
            canvas.setFillColor(HexColor("#506676"))
            canvas.drawRightString(w - 26, 16, f"{n + 1} / {count}")
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def word(cols, photo, color):
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Mm(210), Mm(297)
    page.top_margin = page.bottom_margin = Mm(0)
    page.left_margin = page.right_margin = Mm(0)
    page.header_distance = page.footer_distance = Mm(0)
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    # Word adds both 44 pt cell margins to the minimum content height.
    table.rows[0].height = Mm(265.4)
    for i, lines in enumerate(cols):
        dark = i == 0
        cell = table.cell(0, i)
        table.columns[i].width = cell.width = Mm(75.6 if dark else 134.4)
        props = cell._tc.get_or_add_tcPr()
        shade = OxmlElement("w:shd")
        shade.set(qn("w:fill"), color if dark else "FFFFFF")
        props.append(shade)
        margins = OxmlElement("w:tcMar")
        for side in ("top", "bottom", "left", "right"):
            margin = OxmlElement("w:" + side)
            margin.set(qn("w:w"), "880" if side in ("top", "bottom") else "600" if dark else "640")
            margin.set(qn("w:type"), "dxa")
            margins.append(margin)
        props.append(margins)
        first = cell.paragraphs[0]
        if dark and photo:
            first.alignment = WD_ALIGN_PARAGRAPH.CENTER
            first.add_run().add_picture(BytesIO(photo), width=Mm(40))
            first.paragraph_format.keep_with_next = True
            first.paragraph_format.space_after = Pt(19)
            first = None
        for index, line in enumerate(lines):
            p = first if first is not None else cell.add_paragraph()
            first = None
            size, bold, gap, ink = style(line, dark)
            if line.style == "name":
                longest = max(
                    pdfmetrics.stringWidth(word, "DejaVuSerif-Bold", size) for word in line.text.split()
                )
                size = max(17, min(size, size * 154 / longest))
            elif line.style != "section":
                size += 0.6
            fmt = p.paragraph_format
            if index == 0:
                gap = 0
            elif line.style == "section":
                borders = OxmlElement("w:pBdr")
                border = OxmlElement("w:top")
                for key, val in (
                    ("val", "single"),
                    ("sz", "4"),
                    ("space", "12"),
                    ("color", "56767D" if dark else "CFDADD"),
                ):
                    border.set(qn("w:" + key), val)
                borders.append(border)
                p._p.get_or_add_pPr().append(borders)
                gap = 23
            elif dark and lines[index - 1].style == "section":
                gap = 8
            if line.style == "bullet":
                fmt.left_indent, fmt.first_line_indent = Pt(12), Pt(-12)
                bullet = p.add_run("•  ")
                bullet.font.size = Pt(size)
                bullet.font.color.rgb = RGBColor.from_string("41636B")
            fmt.space_before, fmt.space_after = Pt(gap), Pt(0)
            fmt.line_spacing = 1.0 if line.style == "name" else 1.12
            fmt.keep_with_next = line.style in ("name", "section", "title")
            fmt.widow_control = True
            run = p.add_run(line.text)
            run.bold = bold
            run.font.name, run.font.size = (
                ("Georgia" if line.style in ("name", "section") else "Arial"),
                Pt(size),
            )
            run.font.color.rgb = RGBColor.from_string(ink)
            if line.href:
                rel = p.part.relate_to(line.href, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
                link = OxmlElement("w:hyperlink")
                link.set(qn("r:id"), rel)
                link.append(run._r)
                p._p.append(link)
    out = BytesIO()
    # Word reserves an end paragraph after the table, even on a full-page design.
    tail = doc.add_paragraph()
    tail.paragraph_format.space_before = tail.paragraph_format.space_after = Pt(0)
    tail.paragraph_format.line_spacing = Pt(1)
    doc.save(out)
    return out.getvalue()


def render(data, photo, color=DEFAULT_COLOR, headings=None):
    cols = columns(data, headings or {})
    if photo:
        photo = as_png(photo, framed=True)
    with RENDER:
        return pdf(cols, photo, color), word(cols, photo, color)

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
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from mirea_career.urls import checked_https

FONTS = Path(__file__).parent / "fonts"
for face in ("DejaVuSans", "DejaVuSans-Bold"):
    pdfmetrics.registerFont(TTFont(face, str(FONTS / (face + ".ttf"))))
RENDER = Lock()
DEFAULT_COLOR = "19434B"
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
    "name": (18, True, 0, "14343C", "FFFFFF"),
    "role": (11, False, 6, "14343C", "C4F2E8"),
    "section": (15, True, 17, "133B43", "FFFFFF"),
    "title": (11, True, 9, "172C38", "FFFFFF"),
    "meta": (9, False, 3, "506676", "CEEBEF"),
    "text": (10, False, 4, "243B49", "F2F9FA"),
    "link": (10, False, 4, "006C74", "B0F0E7"),
}


def portrait(raw: bytes) -> bytes:
    try:
        if len(raw) > 5_000_000:
            raise ValueError
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 12_000_000 or min(im.size) < 80 or im.is_animated:
                raise ValueError
            crop = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (400, 400))
            mask = Image.new("L", crop.size)
            ImageDraw.Draw(mask).ellipse((0, 0, 399, 399), fill=255)
            crop.putalpha(mask)
            crop.info.clear()
            out = BytesIO()
            crop.save(out, "PNG")
            return out.getvalue()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
        raise ValueError("Отправь обычное фото от 80 × 80 пикселей, до 5 МБ и 12 Мп.") from None


@dataclass(frozen=True)
class Line:
    style: str
    text: str
    href: str = ""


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
                add(rows, "text", "•  " + part.strip(" -•"))

    add(left, "name", data["name"])
    add(left, "role", data["role"])
    rows = []
    add(rows, "text", data.get("city"))
    for key, prefix in (("phone", "tel:"), ("email", "mailto:"), ("telegram", "https://t.me/")):
        if val := data.get(key):
            target = val.removeprefix("@") if key == "telegram" else val
            if key == "phone":
                target = "".join(c for c in val if c in "+0123456789")
            add(rows, "link", val, prefix + quote(target, safe="@+"))
    if val := data.get("preferred"):
        add(rows, "meta", "Лучше связаться через " + val)
    if val := data.get("portfolio"):
        add(rows, "link", val, checked_https(val))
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
            add(rows, "text", prefix + (", ".join(val) if isinstance(val, list) else val))
    section(left, "Условия работы", rows)
    section(left, "Навыки", [Line("text", " · ".join(data["skills"]))] if data.get("skills") else [])
    section(
        left, "Языки", [Line("text", x["language"] + " — " + x["fluency"]) for x in data.get("languages", [])]
    )
    if data.get("about"):
        section(right, "О себе", [Line("text", data["about"])])
    rows = []
    for job in data.get("jobs", []):
        add(rows, "title", job["position"] + " · " + job["company"])
        add(rows, "meta", job["since"] + " — " + job["until"])
        bullets(rows, job.get("tasks", ""))
        bullets(rows, job.get("results", ""))
        if job.get("tools"):
            add(rows, "meta", "Инструменты · " + job["tools"])
    section(right, "Опыт и стажировки", rows)
    projects, courses = [], []
    for item in data.get("projects", []):
        rows = courses if item["kind"] in ("Курс", "Сертификат") else projects
        add(rows, "title", item["title"])
        add(rows, "meta", " · ".join(filter(None, (item["kind"], item.get("org"), item.get("year")))))
        bullets(rows, item.get("result", ""))
        if val := item.get("link"):
            add(rows, "link", val, checked_https(val))
    section(right, "Проекты и достижения", projects)
    rows = []
    add(rows, "title", data.get("school"))
    add(rows, "text", " · ".join(data[k] for k in ("faculty", "direction") if data.get(k)))
    add(rows, "meta", " · ".join(data[k] for k in ("level", "course", "graduation") if data.get(k)))
    section(right, "Образование", rows)
    section(right, "Курсы и сертификаты", courses)
    return left, right


def style(line, dark):
    size, bold, gap, ink, light = STYLES[line.style]
    if dark:
        size = {"section": 12, "text": 9.5, "link": 9.5}.get(line.style, size)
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
        font = "DejaVuSans-Bold" if bold else "DejaVuSans"
        pieces = list(wrap(line.text, font, size, width))
        for i, piece in enumerate(pieces):
            keep = line.style in ("section", "title", "name") or (i == 0 and len(pieces) > 1)
            items.append((piece, font, size, color, 0 if i else gap, line.href, keep))
    pages_ = [[]]
    y = 116 if dark and photo else 0
    for i, (text, font, size, color, gap, href, keep) in enumerate(items):
        needed = size * 1.35 + gap
        if keep:
            for following in items[i + 1 : i + 9]:
                needed += following[2] * 1.35 + following[4]
                if not following[-1]:
                    break
        if y and y + needed > height:
            pages_.append([])
            y = 0
        y += gap if y else 0
        pages_[-1].append((text, font, size, color, y + size, href))
        y += size * 1.35
    return pages_


def pdf(cols, photo, color):
    out = BytesIO()
    canvas = Canvas(out, pagesize=A4, pageCompression=1)
    canvas.setTitle("Резюме")
    w, h = A4
    split = w * 0.36
    left = pages(cols[0], True, split - 46, h - 68, photo)
    right = pages(cols[1], False, w - split - 54, h - 68, None)
    count = max(len(left), len(right))
    for n in range(count):
        canvas.setFillColor(HexColor("#" + color))
        canvas.rect(0, 0, split, h, fill=1, stroke=0)
        if not n and photo:
            canvas.drawImage(ImageReader(BytesIO(photo)), (split - 104) / 2, h - 136, 104, 104, mask="auto")
        for group, x in ((left, 23), (right, split + 27)):
            if n >= len(group):
                continue
            for text, face, size, ink, y, href in group[n]:
                baseline = h - 32 - y
                canvas.setFillColor(HexColor("#" + ink))
                canvas.setFont(face, size)
                canvas.drawString(x, baseline, text)
                if href:
                    canvas.linkURL(
                        href, (x, baseline - 2, x + pdfmetrics.stringWidth(text, face, size), baseline + size)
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
    page.top_margin = page.bottom_margin = Mm(10)
    page.left_margin = page.right_margin = Mm(8)
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for i, lines in enumerate(cols):
        dark = i == 0
        cell = table.cell(0, i)
        table.columns[i].width = cell.width = Mm(70 if dark else 124)
        props = cell._tc.get_or_add_tcPr()
        shade = OxmlElement("w:shd")
        shade.set(qn("w:fill"), color if dark else "FFFFFF")
        props.append(shade)
        margins = OxmlElement("w:tcMar")
        for side in ("top", "bottom", "left", "right"):
            margin = OxmlElement("w:" + side)
            margin.set(qn("w:w"), "280")
            margin.set(qn("w:type"), "dxa")
            margins.append(margin)
        props.append(margins)
        first = cell.paragraphs[0]
        if dark and photo:
            first.alignment = WD_ALIGN_PARAGRAPH.CENTER
            first.add_run().add_picture(BytesIO(photo), width=Mm(36))
            first.paragraph_format.keep_with_next = True
            first = None
        for line in lines:
            p = first if first is not None else cell.add_paragraph()
            first = None
            size, bold, gap, ink = style(line, dark)
            fmt = p.paragraph_format
            fmt.space_before, fmt.space_after = Pt(gap), Pt(0)
            fmt.line_spacing = 1.12
            fmt.keep_with_next = line.style in ("name", "section", "title")
            fmt.widow_control = True
            run = p.add_run(line.text)
            run.bold = bold
            run.font.name, run.font.size = "Arial", Pt(size)
            run.font.color.rgb = RGBColor.from_string(ink)
            if line.href:
                rel = p.part.relate_to(line.href, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
                link = OxmlElement("w:hyperlink")
                link.set(qn("r:id"), rel)
                link.append(run._r)
                p._p.append(link)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def render(data, photo, color=DEFAULT_COLOR, headings=None):
    cols = columns(data, headings or {})
    with RENDER:
        return pdf(cols, photo, color), word(cols, photo, color)

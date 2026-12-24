"""Editable, native Word tables, paragraphs, pictures and hyperlinks."""

from io import BytesIO

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from reportlab.lib.pagesizes import A4

from .layout import banner_height, fit, icon_png, icon_size, keep_with_next, rows
from .templates import DEFAULT


def cell_style(cell, fill, vertical, horizontal):
    props = cell._tc.get_or_add_tcPr()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:fill"), fill)
    props.append(shade)
    margins = OxmlElement("w:tcMar")
    for side in ("top", "bottom", "left", "right"):
        margin = OxmlElement("w:" + side)
        margin.set(qn("w:w"), str(round(20 * (vertical if side in ("top", "bottom") else horizontal))))
        margin.set(qn("w:type"), "dxa")
        margins.append(margin)
    props.append(margins)


def word_portrait(p, design, size, gap):
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(BytesIO(design.photo), width=Pt(size))
    p.paragraph_format.keep_with_next = bool(gap)
    p.paragraph_format.space_after = Pt(gap)
    p.paragraph_format.line_spacing = 1.0


def banner_portrait(cell, design, banner):
    """Anchor a Word picture across the banner edge without stretching the table."""
    p = cell.paragraphs[0]
    size = design.portrait
    shape = p.add_run().add_picture(BytesIO(design.photo), width=Pt(size))
    anchor = shape._inline
    anchor.tag = qn("wp:anchor")
    for key, value in {
        "simplePos": 0,
        "relativeHeight": 1,
        "behindDoc": 0,
        "locked": 0,
        "layoutInCell": 0,
        "allowOverlap": 1,
        "distT": 0,
        "distL": 0,
        "distR": 0,
        "distB": 0,
    }.items():
        anchor.set(key, str(value))
    origin = OxmlElement("wp:simplePos")
    origin.set("x", "0")
    origin.set("y", "0")
    anchor.insert(0, origin)
    for i, (axis, pos) in enumerate((("H", A4[0] * 0.82 - size / 2), ("V", banner - size + 36)), 1):
        elem = OxmlElement("wp:position" + axis)
        elem.set("relativeFrom", "page")
        offset = OxmlElement("wp:posOffset")
        offset.text = str(int(Pt(pos)))
        elem.append(offset)
        anchor.insert(i, elem)
    anchor.insert(4, OxmlElement("wp:wrapNone"))


def word_column(cell, lines, zone, design, width, compact=False):
    first = cell.paragraphs[0]
    if zone == "side" and design.photo and not design.atlantic:
        word_portrait(first, design, design.portrait, 19)
        first = None
    for index, line in enumerate(lines):
        p = first if first is not None else cell.add_paragraph()
        first = None
        size, face, gap, ink = fit(line, zone, design, width)
        if line.style not in ("name", "section"):
            size += 0.6
        fmt = p.paragraph_format
        if index == 0:
            gap = 25 if design.atlantic and zone == "side" and design.photo else 0
        elif line.style == "section":
            borders = OxmlElement("w:pBdr")
            border = OxmlElement("w:top")
            for key, val in (
                ("val", "single"),
                ("sz", "4"),
                ("space", "12" if design.template == DEFAULT else "8"),
                ("color", design.theme.rule if zone == "side" else "CFDADD"),
            ):
                border.set(qn("w:" + key), val)
            borders.append(border)
            p._p.get_or_add_pPr().append(borders)
            gap = 13 if compact else 23 if design.template == DEFAULT else 17
        elif zone == "side" and lines[index - 1].style == "section":
            gap = 8
        if line.style == "bullet":
            fmt.left_indent, fmt.first_line_indent = Pt(12), Pt(-12)
            bullet = p.add_run("•  ")
            bullet.font.size = Pt(size)
            bullet.font.color.rgb = RGBColor.from_string("87652E" if design.template == "north" else "41636B")
        if line.icon:
            icon = icon_size(line)
            fmt.left_indent, fmt.first_line_indent = Pt(icon + 6), Pt(-icon - 6)
            p.add_run().add_picture(BytesIO(icon_png(line, design)), width=Pt(icon))
            p.add_run("  ").font.size = Pt(10)
        if compact and gap > 4 and line.style != "section":
            gap -= 2
        fmt.space_before, fmt.space_after = Pt(gap), Pt(0)
        fmt.line_spacing = 1.0 if line.style == "name" else 1.06 if compact else 1.12
        fmt.keep_with_next = keep_with_next(lines, index)
        fmt.keep_together = line.style in ("title", "name", "section", "meta")
        fmt.widow_control = True
        run = p.add_run(line.text)
        run.bold = face.endswith("-Bold")
        run.font.name = "Georgia" if "Serif" in face else "Arial"
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor.from_string(ink)
        if line.href:
            rel = p.part.relate_to(line.href, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), rel)
            link.append(run._r)
            p._p.append(link)


def word(design):
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Mm(210), Mm(297)
    page.top_margin = page.bottom_margin = Mm(0)
    page.left_margin = page.right_margin = Mm(0)
    page.header_distance = page.footer_distance = Mm(0)
    table = doc.add_table(rows=2 if design.atlantic else 1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    side = int(design.atlantic)
    body = 1 - side
    for i, width in ((side, 75.6), (body, 134.4)):
        table.columns[i].width = Mm(width)
        for cell in table.columns[i].cells:
            cell.width = Mm(width)
    # Word includes cell margins above and below the minimum row height.
    banner = banner_height(design)
    if design.atlantic:
        head, portrait = table.cell(0, body), table.cell(0, side)
        cell_style(head, design.theme.ink, 18, 32)
        cell_style(portrait, design.theme.ink, 18, 30)
        head.vertical_alignment = portrait.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        word_column(head, design.header, "header", design, 316)
        if design.photo:
            banner_portrait(portrait, design, banner)
        table.rows[0].height = Pt(banner - 36)
    table.rows[-1].height = Pt(Mm(265.4).pt - banner)
    for i, zone, lines, margin in ((side, "side", design.side, 30), (body, "body", design.body, 32)):
        cell = table.rows[-1].cells[i]
        cell_style(cell, design.sidebar if i == side else "FFFFFF", 44, margin)
        width = cell.width.pt - margin * 2
        # The table's vertical padding and inline portrait also consume page height.
        height = sum(r.leading + r.gap for r in rows(lines, zone, design, width))
        if zone == "side" and design.photo:
            height += 25 if design.atlantic else design.portrait + 19
        word_column(cell, lines, zone, design, width, compact=height + banner + 88 > A4[1])
    tail = doc.add_paragraph()
    tail.paragraph_format.space_before = tail.paragraph_format.space_after = Pt(0)
    tail.paragraph_format.line_spacing = Pt(1)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()

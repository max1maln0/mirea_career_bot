"""PDF drawing, private on-demand previews and paired exports."""

from dataclasses import replace
from io import BytesIO
from threading import Lock

import pypdfium2 as pdfium
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

from ..runtime_logs import emit
from .layout import DEFAULT_COLOR, banner_height, icon_png, icon_size, layout, rows
from .word import word

RENDER = Lock()


def paginate(items, first_top, photo_space=0, *, compact=True):
    pages = [[]]
    y = first_top + photo_space
    for i, row in enumerate(items):
        gap = row.gap if pages[-1] else 0
        needed = row.leading + gap
        if row.keep:
            for following in items[i + 1 : i + 9]:
                needed += following.leading + following.gap
                if not following.keep:
                    break
        if y + needed > A4[1] - 40 and (pages[-1] or y > 45):
            pages.append([])
            y, gap = 45, 0
        y += gap
        pages[-1].append((row, y))
        y += row.leading
    # Avoid an almost empty final page when tightening whitespace is sufficient.
    if compact and len(pages) > 1 and pages[-1] and y < A4[1] / 2:
        tighter = [
            replace(row, gap=row.gap * 0.63, leading=row.leading if row.line.icon else row.leading * 0.94)
            for row in items
        ]
        candidate = paginate(tighter, first_top, photo_space, compact=False)
        if len(candidate) < len(pages):
            return candidate
    return pages


def draw_column(canvas, page, zone, design, x, width):
    for index, (row, top) in enumerate(page):
        line = row.line
        y = A4[1] - top
        base = y - row.size
        if index and line.style == "section" and row.first:
            rule_y = y + min(15, row.gap / 2)
            canvas.setStrokeColor(HexColor("#" + (design.theme.rule if zone == "side" else "CFDADD")))
            canvas.setLineWidth(0.55)
            canvas.line(x, rule_y, x + width, rule_y)
        if line.icon and row.first:
            size = icon_size(line)
            base -= max(0, (size - row.size) / 2 - 1)
            canvas.drawImage(
                ImageReader(BytesIO(icon_png(line, design))), x, y - size, size, size, mask="auto"
            )
        if line.style == "bullet" and row.first:
            canvas.setFillColor(HexColor("#87652E" if design.template == "north" else "#41636B"))
            canvas.circle(x + 2, base + 3, 1.45, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#" + row.ink))
        canvas.setFont(row.face, row.size)
        start = x + row.indent
        canvas.drawString(start, base, row.text)
        if line.href:
            end = start + pdfmetrics.stringWidth(row.text, row.face, row.size)
            canvas.linkURL(line.href, (start, base - 2, end, base + row.size))


def pdf(design, *, page_index=None):
    out = BytesIO()
    canvas = Canvas(out, pagesize=A4, pageCompression=1)
    canvas.setTitle("Резюме")
    w, h = A4
    panel = w * 0.36
    side_x = w - panel if design.atlantic else 0
    body_x = 0 if design.atlantic else panel
    side_width, body_width = panel - 60, w - panel - 65
    header = []
    banner = banner_height(design)
    if design.header:
        header = paginate(list(rows(design.header, "header", design, body_width)), 31)[0]
    side = paginate(
        list(rows(design.side, "side", design, side_width)),
        banner + 45,
        (25 if design.atlantic else design.portrait + 22) if design.photo else 0,
    )
    body = paginate(list(rows(design.body, "body", design, body_width)), banner + 45)
    count = max(len(side), len(body))
    # Lay out the whole document for pagination, but draw only the requested page.
    if page_index is not None and not 0 <= page_index < count:
        raise IndexError("Страница не найдена.")
    for n in range(count) if page_index is None else (page_index,):
        canvas.setFillColor(HexColor("#" + design.sidebar))
        canvas.rect(side_x, 0, panel, h, fill=1, stroke=0)
        if not n and header:
            canvas.setFillColor(HexColor("#" + design.theme.ink))
            canvas.rect(0, h - banner, w, banner, fill=1, stroke=0)
            draw_column(canvas, header, "header", design, 32, body_width)
        if not n and design.photo:
            size = design.portrait
            bottom = h - banner - 36 if design.atlantic else h - 45 - size
            canvas.drawImage(
                ImageReader(BytesIO(design.photo)),
                side_x + (panel - size) / 2,
                bottom,
                size,
                size,
                mask="auto",
            )
        if n < len(side):
            draw_column(canvas, side[n], "side", design, side_x + 30, side_width)
        if n < len(body):
            draw_column(canvas, body[n], "body", design, body_x + 32, body_width)
        if count > 1:
            canvas.setFont("DejaVuSans", 8)
            canvas.setFillColor(HexColor("#506676"))
            canvas.drawRightString(body_x + w - panel - 26, 16, f"{n + 1} / {count}")
        canvas.showPage()
    canvas.save()
    return out.getvalue(), count


def render(data, photo, color=DEFAULT_COLOR, headings=None):
    stage = "layout"
    try:
        design = layout(data, photo, color, headings)
        with RENDER:
            stage = "pdf"
            document, _ = pdf(design)
            stage = "docx"
            return document, word(design)
    except Exception as exc:
        emit("resume.render", stage=stage, error=exc)
        raise


def preview(data, photo, color=DEFAULT_COLOR, headings=None, *, page_index=0):
    """Draw a single page of a candidate template without building a Word file."""
    design = layout(data, photo, color, headings)
    with RENDER:
        content, count = pdf(design, page_index=page_index)
    return pdf_page(content)[0], count


def pdf_page(content, page_index=0):
    """Only for PDFs generated by this builder, including earlier saved versions."""
    with RENDER, pdfium.PdfDocument(content) as document:
        count = len(document)
        if not 0 <= page_index < count:
            raise IndexError("Страница не найдена.")
        page = document[page_index]
        try:
            bitmap = page.render(scale=1.9)
            try:
                image = bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            page.close()
    out = BytesIO()
    image.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue(), count

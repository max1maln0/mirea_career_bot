"""Print-ready staff report. Export a snapshot, never executable spreadsheet content."""
from collections import defaultdict
from datetime import datetime, time
from io import BytesIO
from textwrap import wrap

from xlsxwriter import Workbook

from .reporting import CHOICES, FORMATS, STATES, Report, counts

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NAVY, BLUE, INK, PALE = "#15345B", "#22588F", "#183654", "#EDF4FB"
DETAILS = [
    ("Дата подачи (МСК)", 21), ("Статус", 24), ("ФИО студента", 35), ("Институт", 15), ("Группа", 18),
    ("Курс", 21), ("Направление подготовки", 40), ("Тема обращения", 33), ("Телефон", 20),
    ("Электронная почта", 34), ("Желаемый формат", 17), ("Предложенные интервалы (МСК)", 35),
    ("Комментарий студента", 44), ("Дата встречи", 17), ("Начало (МСК)", 15), ("Окончание (МСК)", 16),
    ("Формат встречи", 17), ("Причина отмены", 38), ("Номер заявки", 40),
]
METRICS = [("total", "Всего заявок"), ("waiting", "Ожидают решения"), ("scheduled", "Назначено"),
           ("pending", "Без итога"), ("conducted", "Проведено"), ("no_show", "Неявки"), ("cancelled", "Отменено")]


def height(text, width):
    lines = sum(max(1, len(wrap(line, width=max(5, int(width * .84))))) for line in str(text).splitlines())
    return min(405, max(28, 16 * lines + 8))


class Layout:
    def __init__(self, book, report):
        self.book, self.report = book, report
        self.title = self.style(NAVY, "white", 15, True)
        self.brand = self.style(PALE, BLUE, 10, True)
        self.heading = self.style(BLUE, "white", 10, True)
        self.caption = self.style("white", INK, 10)
        self.total = self.style(NAVY, "white", 11, True, align="center")
        self.cells = [{key: self.style(bg, INK, 10, align=align, num_format=fmt)
                       for key, align, fmt in [("text", "left", "General"), ("count", "center", "#,##0"),
                                               ("date", "center", "dd.mm.yyyy"), ("time", "center", "hh:mm"),
                                               ("stamp", "center", "dd.mm.yyyy hh:mm")]}
                      for bg in ("#F2F6FB", "white")]

    def style(self, bg, fg, size, bold=False, **props):
        return self.book.add_format(dict(font_name="Calibri", font_size=size, bold=bold, bg_color=bg,
                                         font_color=fg, valign="vcenter", text_wrap=True, **props))

    def sheet(self, name, title, widths):
        sheet = self.book.add_worksheet(name)
        sheet.hide_gridlines(2)
        sheet.set_tab_color(NAVY if name == "Сводка" else BLUE)
        sheet.set_paper(8 if name == "Заявки" else 9)
        if name != "Сводка":
            sheet.set_landscape()
        sheet.set_margins(.35, .35, .45, .55)
        sheet.fit_to_pages(1, 1 if name == "Сводка" else 0)
        sheet.set_footer("&LРТУ МИРЭА   /   Центр карьеры&C&A&RСтр. &P из &N")
        for col, width in enumerate(widths):
            sheet.set_column(col, col, width)
        last = min(len(widths) - 1, 5)
        stamp = self.report.now.strftime("%d.%m.%Y, %H:%M МСК")
        for i, (value, style, h) in enumerate([
            ("РТУ МИРЭА    /    ЦЕНТР КАРЬЕРЫ", self.brand, 24),
            (title, self.title, 38),
            (self.report.filters.period + "     •     " + stamp, self.caption, 26),
        ]):
            sheet.merge_range(i, 0, i, last, value, style)
            sheet.set_row(i, h)
        return sheet

    def summary(self):
        sheet = self.sheet("Сводка", "Отчёт о карьерных консультациях", [20, 17, 14, 16, 15, 16])
        filters = self.report.filters
        values = counts(self.report.rows)
        sheet.merge_range("A4:F4", "Распределение заявок по статусам", self.heading)
        sheet.set_row(3, 26)
        for i, (key, label) in enumerate([("total", "Всего заявок"), *STATES.items()], 4):
            style = self.cells[i % 2]
            sheet.merge_range(i, 0, i, 3, label, self.brand if i == 4 else style["text"])
            sheet.merge_range(i, 4, i, 5, values[key], self.total if i == 4 else style["count"])
            sheet.set_row(i, 26)
        sheet.merge_range("A14:F14", "Параметры отбора", self.heading)
        sheet.set_row(13, 26)
        selected = [(label, ", ".join(self.report.options[key].get(v, v) for v in getattr(filters, key)))
                    for key, label in CHOICES.items() if getattr(filters, key)]
        if filters.search:
            selected.append(("Поиск", filters.search))
        row = 14
        for label, value in selected or [("Выборка", "Все заявки за указанный период")]:
            sheet.write_string(row, 0, label, self.brand)
            sheet.merge_range(row, 1, row, 5, value, self.caption)
            sheet.set_row(row, height(value, 75))
            row += 1
        for note in [
            "В число проведённых входят только встречи, которые консультант отметил как проведённые.",
            "В графе «Ожидают решения» учтены заявки на рассмотрении, запросы переноса и ожидание ответа студента.",
            "Источник данных — реестр заявок Центра карьеры РТУ МИРЭА. Лист «Заявки» содержит персональные данные.",
        ]:
            sheet.merge_range(row, 0, row, 5, note, self.caption)
            sheet.set_row(row, height(note, 90))
            row += 1
        sheet.print_area(0, 0, row - 1, 5)

    def table(self, name, title, columns, rows, totals=None):
        sheet = self.sheet(name, title, [width for _, width in columns])
        sheet.freeze_panes(4, 2 if name == "Заявки" else 1)
        sheet.repeat_rows(0, 3)
        sheet.set_row(3, 44)
        for col, (label, _) in enumerate(columns):
            sheet.write_string(3, col, label, self.heading)
        index = 3
        for index, values in enumerate(rows, 4):
            style = self.cells[index % 2]
            h = 28
            for col, value in enumerate(values):
                if isinstance(value, (datetime, time)):
                    kind = "time" if isinstance(value, time) else "stamp" if col == 0 else "date"
                    sheet.write_datetime(index, col, value, style[kind])
                elif isinstance(value, int):
                    sheet.write_number(index, col, value, style["count"])
                else:
                    sheet.write_string(index, col, value, style["text"])
                    h = max(h, height(value, columns[col][1]))
            sheet.set_row(index, h)
        if index > 3:
            sheet.autofilter(3, 0, index, len(columns) - 1)
        if totals is not None:
            index += 1
            sheet.write_row(index, 0, ["Итого", *totals], self.total)
            sheet.set_row(index, 30)
        sheet.print_area(0, 0, index, len(columns) - 1)

    def breakdown(self, name, label, field):
        groups = defaultdict(list)
        for row in self.report.rows:
            key = (row.day[:7] if row.day else "Без даты") if field == "month" else row.field(field)
            groups[key].append(row)

        # Keep quiet months visible in a year or semester report.
        filters = self.report.filters
        if field == "month" and filters.start:
            start, end = (datetime.fromisoformat(day) for day in (filters.start, filters.end))
            span = (end.year - start.year) * 12 + end.month - start.month
            if span < 24:
                for offset in range(span + 1):
                    year, month = divmod(start.month - 1 + offset, 12)
                    groups.setdefault(f"{start.year + year:04d}-{month + 1:02d}", [])

        def metrics(rows):
            values = counts(rows)
            return [values[key] for key, _ in METRICS]

        def lines():
            for key in sorted(groups):
                display = key
                if field == "month" and key != "Без даты":
                    display = key[5:] + "." + key[:4]
                yield [display, *metrics(groups[key])]

        self.table(name, "Карьерные консультации " + name.lower(),
                   [(label, 37)] + [(text, 16) for _, text in METRICS], lines(), metrics(self.report.rows))


def details(rows):
    for row in rows:
        item, meeting = row.item, row.meeting
        times = "\n".join(f"{s['date']}   {s['from']}–{s['to']}" for s in item["intervals"])
        yield [row.created or "Без даты", STATES[row.status], item["fullName"], item["institute"],
               item["group"], item["course"], item["direction"], item["topic"], item["phone"], item["email"],
               FORMATS[item["format"]], times, item.get("comment", ""),
               datetime.fromisoformat(meeting["date"]) if meeting else "",
               time.fromisoformat(meeting["from"]) if meeting else "",
               time.fromisoformat(meeting["to"]) if meeting else "", FORMATS.get(meeting.get("format"), ""),
               item.get("cancellationReason", ""), item["id"]]


def registry(report: Report):
    buffer = BytesIO()
    with Workbook(buffer, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as book:
        book.set_properties({"title": "Отчёт о карьерных консультациях", "author": "Центр карьеры РТУ МИРЭА"})
        layout = Layout(book, report)
        layout.summary()
        layout.table("Заявки", "Реестр заявок студентов", DETAILS, details(report.rows))
        layout.breakdown("По институтам", "Институт", "institute")
        layout.breakdown("По темам", "Тема обращения", "topic")
        layout.breakdown("По месяцам", "Месяц подачи" if report.filters.basis == "submitted" else "Месяц встречи", "month")
    return buffer.getvalue()

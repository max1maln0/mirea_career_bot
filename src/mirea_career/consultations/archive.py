"""Print-ready staff report. Export a snapshot, never executable spreadsheet content."""
import errno
from collections import Counter
from datetime import date, datetime, time
from io import BytesIO
from tempfile import TemporaryDirectory
from textwrap import wrap

from xlsxwriter import Workbook
from xlsxwriter.exceptions import FileCreateError

from .errors import Problem
from .reporting import CHOICES, FORMATS, STATES, Report, counts

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MONTHS = ("Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
          "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")

DETAILS = [
    ("ФИО", 37), ("Дата рождения", 18), ("Телефон", 21), ("Электронная почта", 35),
    ("Институт", 16), ("Курс или статус", 21), ("Группа", 18), ("Направление подготовки", 40),
    ("Вид консультации", 37), ("Статус заявки", 26), ("Желаемый формат", 19),
    ("Дата подачи (МСК)", 23), ("Предложенные интервалы (МСК)", 33), ("Комментарий заявителя", 76),
    ("Дата встречи", 18), ("Начало (МСК)", 16), ("Окончание (МСК)", 18), ("Формат встречи", 19),
    ("Причина отказа или отмены", 52), ("Номер заявки", 43),
]
PANELS = [(2, 7, "Контакты и сведения об обучении"), (8, 13, "Заявка на консультацию"),
          (14, 19, "Сведения о встрече")]
METRICS = [("total", "Всего заявок"), ("waiting", "Ожидают решения"),
           ("needs_dates", STATES["needs_dates"]), ("scheduled", "Назначено"),
           ("pending", "Итог не указан"), ("conducted", "Проведено"), ("no_show", "Неявки"),
           ("declined", "Отказы"), ("cancelled", "Отменено")]


def lines_needed(text, width):
    return sum(max(1, len(wrap(line, width=max(5, int(width * .77))))) for line in str(text).splitlines())


def height(text, width):
    return min(405, max(22, 15 * lines_needed(text, width) + 6))


def narrative(value, width):
    # Reflow only text that would exceed Excel's row height. Keep the original in the application.
    if lines_needed(value, width - 3) <= 23:
        return value
    return " ".join(value.split())


class Layout:
    def __init__(self, book, report, include_registry):
        self.book, self.report, self.include_registry = book, report, include_registry
        self.title = self.style(font_size=14, bold=True, align="center")
        self.unit = self.style(bold=True, align="center")
        self.caption = self.style()
        self.period = self.style(align="center")
        self.heading = self.style(border=1, bold=True, align="center")
        self.label = self.style(border=1, indent=1)
        self.total_label = self.style(border=1, bold=True, indent=1)
        self.total = self.style(border=1, bold=True, align="center", num_format="#,##0")
        self.number = self.style(border=1, align="center", num_format="#,##0")
        self.temporal = {key: self.style(border=1, align="center", num_format=fmt) for key, fmt in
                         [("date", "dd.mm.yyyy"), ("time", "hh:mm"), ("stamp", "dd.mm.yyyy hh:mm")]}

    def style(self, **props):
        return self.book.add_format({"font_name": "Arial", "font_size": 10, "font_color": "#000000",
                                     "valign": "vcenter", "text_wrap": True, **props})

    def sheet(self, name, title, widths):
        sheet = self.book.add_worksheet(name)
        sheet.hide_gridlines(2)
        sheet.print_black_and_white()
        sheet.center_horizontally()
        sheet.set_paper(8 if name == "Заявки" else 9)
        if name != "Сводка":
            sheet.set_landscape()
        sheet.set_margins(.42, .42, .55, .6)
        if name == "Заявки":
            sheet.repeat_columns(0, 1)
            sheet.set_v_pagebreaks([start for start, _, _ in PANELS[1:]])
            sheet.set_print_scale(73)
            sheet.print_across()
        else:
            sheet.fit_to_pages(1, 1 if name == "Сводка" else 0)
        sheet.set_footer("&LЦентр карьеры РТУ МИРЭА&C&A&RСтр. &P из &N")
        for col, width in enumerate(widths):
            sheet.set_column(col, col, width)
        stamp = self.report.now.strftime("%d.%m.%Y в %H:%M МСК")
        # constant_memory flushes a row on the first write to the next row.
        period = self.report.filters.period
        if name != "Заявки":
            period += "\nСформировано " + stamp
        headers = [("Центр карьеры РТУ МИРЭА", self.unit, 21), (title, self.title, 26), (period, self.period, 36)]
        for row, (text, style, height_) in enumerate(headers):
            sheet.set_row(row, height_)
            sheet.merge_range(row, 0, row, 1 if name == "Заявки" else len(widths) - 1, text, style)
            if name == "Заявки":
                for start, end, label in PANELS:
                    value = ["Для служебного использования", label, "Сформировано " + stamp][row]
                    sheet.merge_range(row, start, row, end, value, self.unit if row == 1 else self.period)
        return sheet

    def summary(self):
        sheet = self.sheet("Сводка", "Отчёт о карьерных консультациях", [21, 17, 15, 15, 14, 14])
        filters = self.report.filters
        values = self.report.totals
        sheet.merge_range("A4:D4", "Статус заявки", self.heading)
        sheet.merge_range("E4:F4", "Количество заявок", self.heading)
        sheet.set_row(3, 26)
        row = 4
        for key, label in STATES.items():
            sheet.merge_range(row, 0, row, 3, label, self.label)
            sheet.merge_range(row, 4, row, 5, values[key], self.number)
            sheet.set_row(row, 23)
            row += 1
        sheet.merge_range(row, 0, row, 3, "Всего заявок", self.total_label)
        sheet.merge_range(row, 4, row, 5, values["total"], self.total)
        sheet.set_row(row, 25)
        row += 2
        selected = [(label, ", ".join(self.report.options[key].get(v, v) for v in getattr(filters, key)))
                    for key, label in CHOICES.items() if getattr(filters, key)]
        if filters.search:
            selected.append(("Поиск", filters.search if self.include_registry else "Применён поисковый фильтр"))
        if selected:
            sheet.merge_range(row, 0, row, 5, "Параметры отбора", self.heading)
            sheet.set_row(row, 24)
            row += 1
            for label, value in selected:
                sheet.write_string(row, 0, label, self.label)
                sheet.merge_range(row, 1, row, 5, value, self.label)
                sheet.set_row(row, height(value, 69))
                row += 1
            row += 1
        for note in [
            "К проведённым относятся встречи, результат которых подтвердил консультант.",
            "Решения ожидают заявки на рассмотрении, запросы на перенос и предложения без ответа.",
            "Отказ — заявка, отклонённая консультантом до назначения встречи.",
            "Источник данных — реестр заявок Центра карьеры РТУ МИРЭА.",
        ]:
            sheet.merge_range(row, 0, row, 5, note, self.caption)
            sheet.set_row(row, height(note, 90))
            row += 1
        sheet.print_area(0, 0, row - 1, 5)

    def table(self, name, title, columns, rows, totals=None):
        sheet = self.sheet(name, title, [width for _, width in columns])
        sheet.freeze_panes(4, 2 if name == "Заявки" else 1)
        sheet.repeat_rows(0, 3)
        sheet.set_row(3, 45)
        for col, (label, _) in enumerate(columns):
            sheet.write_string(3, col, label, self.heading)
        index = 3
        for index, values in enumerate(rows, 4):
            h = 22
            for col, value in enumerate(values):
                if isinstance(value, (date, time)):
                    kind = "stamp" if isinstance(value, datetime) else "time" if isinstance(value, time) else "date"
                    sheet.write_datetime(index, col, value, self.temporal[kind])
                elif isinstance(value, int):
                    sheet.write_number(index, col, value, self.number)
                else:
                    width = columns[col][1] - 3
                    sheet.write_string(index, col, value, self.label)
                    h = max(h, height(value, width))
            sheet.set_row(index, h)
        if index > 3:
            sheet.autofilter(3, 0, index, len(columns) - 1)
        if totals is not None:
            index += 1
            sheet.write_string(index, 0, "Итого", self.total_label)
            sheet.write_row(index, 1, totals, self.total)
            sheet.set_row(index, 25)
        sheet.print_area(0, 0, index, len(columns) - 1)

    def breakdown(self, name, label, field):
        groups = self.report.groups[field]

        # Keep quiet months visible in a year or semester report.
        filters = self.report.filters
        if field == "month" and filters.start:
            start, end = (datetime.fromisoformat(day) for day in (filters.start, filters.end))
            span = (end.year - start.year) * 12 + end.month - start.month
            if span < 24:
                for offset in range(span + 1):
                    year, month = divmod(start.month - 1 + offset, 12)
                    groups.setdefault(f"{start.year + year:04d}-{month + 1:02d}", Counter())

        def metrics(values):
            return [values[key] for key, _ in METRICS]

        def lines():
            for key in sorted(groups):
                display = key
                if field == "month" and key != "Без даты":
                    # Keep ISO sort order but make the label readable even without Excel formatting.
                    year, month = key.split("-")
                    display = f"{MONTHS[int(month) - 1]} {year}"
                yield [display, *metrics(counts(groups[key]))]

        self.table(name, "Карьерные консультации " + name.lower(),
                   [(label, 35)] + [(text, 15) for _, text in METRICS], lines(), metrics(self.report.totals))


def details(rows):
    for row in rows:
        item, meeting = row.item, row.meeting
        requested = item.get("rescheduleOptions") or item.get("_lastRequestedIntervals") or item["intervals"]
        times = "\n".join(f"{datetime.fromisoformat(s['date']):%d.%m.%Y}   {s['from']}–{s['to']}"
                          for s in requested)
        status = STATES[row.status]
        birthday = datetime.strptime(item["birthDate"], "%d.%m.%Y").date() if item.get("birthDate") else ""
        yield [item["fullName"], birthday, item["phone"], item["email"], item["institute"],
               item["course"], item["group"], item["direction"], item["topic"], status,
               FORMATS[item["format"]], row.created or "Без даты", times, narrative(item.get("comment", ""), DETAILS[13][1]),
               date.fromisoformat(meeting["date"]) if meeting else "",
               time.fromisoformat(meeting["from"]) if meeting else "",
               time.fromisoformat(meeting["to"]) if meeting else "", FORMATS.get(meeting.get("format"), ""),
               narrative(item.get("cancellationReason", ""), DETAILS[18][1]), item["id"]]


def filename(export):
    f = export.filters
    period = f"{f.start}_{f.end}" if f.start else "unknown" if f.undated else "all"
    scope = "registry" if export.includeRegistry else "statistics"
    return f"consultations-{scope}-{period}.xlsx"


class WorkbookBuffer(BytesIO):
    def write(self, data):
        if self.tell() + len(data) > 15 * 1024 * 1024:
            raise Problem(413, "Файл превышает 15 МБ. Сократите период или выгрузите только статистику.")
        return super().write(data)


def registry(database, export):
    try:
        return _build(database, export)
    except (OSError, FileCreateError) as exc:
        cause = exc.args[0] if isinstance(exc, FileCreateError) and exc.args else exc
        if getattr(cause, "errno", None) == errno.ENOSPC:
            raise Problem(413, "Недостаточно места для реестра. Сократите период или скачайте статистику.") from None
        raise


def _build(database, export):
    # Compose mounts /tmp as tmpfs. Even an interrupted export leaves no workbook in persistent storage.
    buffer = WorkbookBuffer()
    with database.snapshot() as db, TemporaryDirectory(prefix="career-") as directory:
        report = Report(database, db, export)
        options = {"constant_memory": True, "tmpdir": directory, "strings_to_formulas": False,
                   "strings_to_urls": False}
        with Workbook(buffer, options) as book:
            book.set_properties({"title": "Отчёт о карьерных консультациях", "author": "Центр карьеры РТУ МИРЭА"})
            layout = Layout(book, report, export.includeRegistry)
            layout.summary()
            if export.includeRegistry:
                layout.table("Заявки", "Реестр заявок", DETAILS, details(report.rows()))
            layout.breakdown("По институтам", "Институт", "institute")
            layout.breakdown("По темам", "Тема обращения", "topic")
            label = "Месяц подачи" if export.filters.basis == "submitted" else "Месяц встречи"
            layout.breakdown("По месяцам", label, "month")
    return buffer.getvalue()

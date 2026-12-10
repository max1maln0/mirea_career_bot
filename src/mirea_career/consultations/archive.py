"""Staff-only annual registry. Never export session data, Telegram IDs or meeting URLs."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from io import BytesIO

from xlsxwriter import Workbook

from .models import MOSCOW

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORMATS = {"online": "Онлайн", "in_person": "Очно", "any": "Любой"}
STATUSES = {"in_review": "На рассмотрении", "needs_reply": "Ждём ответа",
            "scheduled": "Назначена", "cancelled": "Отменена"}
COLUMNS = [
    ("Дата подачи (МСК)", 22), ("Статус", 23), ("ФИО", 34), ("Телефон", 19), ("Электронная почта", 33),
    ("Институт", 14), ("Группа", 17), ("Курс", 12), ("Направление", 40), ("Тема", 32),
    ("Желаемый формат", 20), ("Предложенные интервалы (МСК)", 44), ("Комментарий", 42),
    ("Дата встречи", 18), ("Начало (МСК)", 16), ("Окончание (МСК)", 19), ("Формат встречи", 19),
    ("Причина отмены", 40), ("Номер заявки", 40),
]


def submitted(item):
    timestamp = item.get("_submittedAt") or item.get("_consent", {}).get("acceptedAt")
    return datetime.fromtimestamp(timestamp, MOSCOW).replace(tzinfo=None) if timestamp else None


def registry(path, period):
    buffer = BytesIO()
    with Workbook(buffer, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as book:
        sheet = book.add_worksheet("Заявки")
        header = book.add_format({"bold": True, "font_color": "white", "bg_color": "#254C78", "valign": "vcenter"})
        stamp = book.add_format({"num_format": "dd.mm.yyyy hh:mm"})
        day = book.add_format({"num_format": "dd.mm.yyyy"})
        sheet.freeze_panes(1, 2)
        sheet.set_row(0, 28)
        for col, (label, width) in enumerate(COLUMNS):
            sheet.write_string(0, col, label, header)
            sheet.set_column(col, col, width)
        index = 0
        now = datetime.now(MOSCOW).strftime("%Y-%m-%d%H:%M")
        with closing(sqlite3.connect(path)) as db:
            for (raw,) in db.execute("SELECT payload FROM consultations ORDER BY rowid"):
                item = json.loads(raw)
                created = submitted(item)
                if period not in ("all", str(created.year) if created else "unknown"):
                    continue
                index += 1
                meeting = item.get("meeting") or item.get("_cancelledMeeting") or {}
                status = STATUSES[item["status"]]
                if item.get("rescheduleOptions"):
                    status = "Запрошен перенос"
                elif item["status"] == "scheduled" and meeting["date"] + meeting["to"] <= now:
                    status = "Время прошло"
                times = "; ".join(f"{s['date']} {s['from']}–{s['to']}" for s in item["intervals"])
                row = [created or "Без даты", status, item["fullName"], item["phone"], item["email"],
                       item["institute"], item["group"], item["course"], item["direction"], item["topic"],
                       FORMATS[item["format"]], times, item.get("comment", ""),
                       datetime.fromisoformat(meeting["date"]) if meeting else "",
                       meeting.get("from", ""), meeting.get("to", ""), FORMATS.get(meeting.get("format"), ""),
                       item.get("cancellationReason", ""), item["id"]]
                for col, value in enumerate(row):
                    if isinstance(value, datetime):
                        sheet.write_datetime(index, col, value, stamp if col == 0 else day)
                    else:
                        sheet.write_string(index, col, value)
        sheet.autofilter(0, 0, max(1, index), len(COLUMNS) - 1)
    return buffer.getvalue()

"""Short Telegram menus for the constructor, drafts and finished documents."""

import re

from .questions import SECTIONS
from .survey import Screen
from .templates import DEFAULT, TEMPLATES, template_id

LIMIT = 5
TITLE_LIMIT = 40


def title_of(data):
    return data.get("_title") or data.get("role")


def valid_title(text):
    if not text or not text.isprintable():
        return None
    title = " ".join(text.split())
    if len(title) > TITLE_LIMIT or not any(c.isalnum() for c in title):
        return None
    return title


def copy_title(data, existing):
    base = re.sub(r"^Копия(?: \d+)? · ", "", title_of(data))
    for number in range(1, len(existing) + 2):
        prefix = "Копия" if number == 1 else f"Копия {number}"
        title = short_title(f"{prefix} · {base}", TITLE_LIMIT)
        if title not in existing:
            return title


def draft_stage(entry):
    section = entry["section"]
    return f"Этап {section + 1} из {len(SECTIONS)} · {SECTIONS[section]}"


def short_title(title, limit):
    return title if len(title) <= limit else title[:limit - 1].rstrip() + "…"


def menu_line(value):
    """Keep labels within their paragraph and let Telegram wrap them to fit."""
    return " ".join(value.split())


def home_screen(documents, drafts, latest):
    can_create = max(documents, drafts) < LIMIT
    if latest:
        key, entry = latest
        role = title_of(entry["data"])
        title = f"Черновик «{menu_line(role)}»" if role else "Последний черновик"
        body = f"{title} · {draft_stage(entry)}"
    elif documents:
        body = "Открой готовое резюме, чтобы изменить его или скачать в PDF и Word."
    else:
        body = "Ответы сохраняются автоматически. Резюме можно скачать в PDF и Word."
    counts = f"Резюме — {documents} из {LIMIT}  ·  Черновики — {drafts} из {LIMIT}"
    ui = Screen(f"📄 Конструктор резюме\n\n{body}\n{counts}", mode="menu")
    if not can_create:
        section = "черновик" if drafts >= LIMIT else "резюме"
        ui.text += f"\nЧтобы освободить место, удали {section}."

    if latest:
        ui.button("▶️ Продолжить заполнение", "continue", key)
    elif can_create:
        ui.button("➕ Создать резюме", "new")
    else:
        ui.button("📂 Мои резюме", "library")
    if latest and can_create:
        ui.options([("➕ Создать", ("new",)), ("🎨 Шаблоны", ("samples", DEFAULT))])
    else:
        ui.button("🎨 Посмотреть шаблоны", "samples", DEFAULT)
    if latest or can_create:
        ui.options([("📂 Мои резюме", ("library",)), ("📝 Черновики", ("drafts",))])
    else:
        ui.button("📝 Черновики", "drafts")
    ui.button("⬅️ В главное меню", "exit")
    return ui


def full_section(documents, drafts):
    if drafts >= LIMIT:
        return "drafts"
    if documents >= LIMIT:
        return "library"


def capacity_button(ui, section):
    if section == "drafts":
        ui.button(f"📝 Черновики · {LIMIT} из {LIMIT}", "drafts")
    else:
        ui.button(f"📂 Мои резюме · {LIMIT} из {LIMIT}", "library")


def list_screen(entries, *, drafts=False, other_count=0):
    title = "📝 Черновики" if drafts else "📂 Мои резюме"
    ui = Screen(f"{title} · {len(entries)} из {LIMIT}", mode="menu")
    if entries:
        ui.text += (
            "\n\nВыбери черновик, чтобы продолжить заполнение с сохранённого шага."
            if drafts else "\n\nОткрой резюме, чтобы посмотреть его, внести изменения или скачать файл."
        )
    if drafts:
        for key, entry, date in entries:
            role = title_of(entry["data"]) or f"Этап {entry['section'] + 1}"
            ui.button(f"📝 {short_title(role, 21)} · {date[:5]}", "draft", key)
    else:
        for key, role, name, date in entries:
            ui.button(f"📄 {short_title(role, 18)} · {name} · {date[:5]}", "show", key)
    if not entries:
        ui.text += (
            "\n\nЗдесь появятся начатые анкеты. Ответы сохраняются автоматически."
            if drafts else "\n\nЗдесь появятся готовые резюме. Их можно будет скачать в PDF и Word."
        )
    if len(entries) < LIMIT:
        if other_count < LIMIT:
            ui.button("➕ Создать резюме", "new")
        else:
            capacity_button(ui, "library" if drafts else "drafts")
    ui.button("⬅️ К конструктору", "home")
    return ui


def draft_screen(key, entry, date):
    data = entry["data"]
    title = title_of(data) or "Черновик резюме"
    ui = Screen(
        f"📝 {menu_line(title)}\n\n{draft_stage(entry)}\n"
        f"🎨 Шаблон «{TEMPLATES[template_id(data)].name}» · Сохранено {date} мск",
        mode="menu",
    )
    ui.button("▶️ Продолжить заполнение", "continue", key)
    ui.button("🗑 Удалить черновик", "discard", key)
    ui.button("⬅️ Черновики", "drafts")
    return ui


def saved_screen(data, updated):
    role = f"{menu_line(data['role'])}\n" if data.get("_title") else ""
    ui = Screen(
        f"📄 {menu_line(title_of(data))}\n\n{role}{menu_line(data['name'])}\n"
        f"Шаблон «{TEMPLATES[template_id(data)].name}» · Обновлено {updated}\n"
        "Можно скачать резюме в PDF, Word или сразу в обоих форматах.",
        mode="menu",
    )
    ui.button("📥 Скачать резюме", "files")
    ui.options([("👁 Просмотр", ("saved_preview",)), ("🎨 Шаблон", ("templates",))])
    ui.options([("✏️ Изменить", ("edit",)), ("⚙️ Управление", ("manage",))])
    ui.button("⬅️ Мои резюме", "library")
    return ui


def manage_screen(key, data, full=None):
    ui = Screen(
        f"⚙️ Управление резюме\n\n{menu_line(title_of(data))}\n"
        + ("Для копии нужно свободное место в резюме и черновиках." if full else
           "Создай копию, чтобы изменить резюме и сохранить исходную версию."),
        mode="menu",
    )
    ui.button("🏷 Переименовать", "rename")
    if full:
        capacity_button(ui, full)
    else:
        ui.button("📑 Создать копию", "duplicate")
    ui.options([("🗑 Удалить", ("delete",)), ("📋 Анкета", ("details",))])
    ui.button("⬅️ К резюме", "show", key)
    return ui


def confirm_removal(title, *, draft_key=None):
    # Keep the final destructive action off the row that opened the confirmation.
    if draft_key:
        body = "Черновик и его фото будут удалены. Готовые резюме сохранятся."
        remove, cancel = ("discard_confirm", draft_key), ("draft", draft_key)
    else:
        body = (
            "Анкета, черновик правок, фото и оба файла будут удалены из конструктора. "
            "Уже отправленные файлы останутся в чате."
        )
        remove, cancel = ("remove",), ("manage",)
    kind = "черновик" if draft_key else "резюме"
    ui = Screen(f"Удалить {kind} «{title}»?\n\n{body}", mode="confirm")
    ui.options([("🗑 Да, удалить", remove), ("↩️ Отмена", cancel)])
    return ui


def rename_screen(data, *, invalid=False):
    prompt = (
        f"Введи одну строку до {TITLE_LIMIT} символов. Добавь хотя бы одну букву или цифру."
        if invalid else f"Пришли новое название до {TITLE_LIMIT} символов. Например, «Стажировка в Яндексе»."
    )
    ui = Screen(
        f"🏷 Переименовать резюме\n\nСейчас — «{title_of(data)}»\n{prompt}\n\n"
        "Название видно только тебе в боте. В файлах останется название должности.", mode="menu",
    )
    if data.get("_title"):
        ui.button("↩️ Вернуть название по должности", "reset_title")
    ui.button("⬅️ Отмена", "manage")
    return ui


def download_screen(key, data, *, created=False):
    heading = "✅ Резюме готово" if created else "📥 Скачать резюме"
    ui = Screen(
        f"{heading}\n\n{menu_line(title_of(data) + ' · ' + TEMPLATES[template_id(data)].name)}\n"
        "PDF удобно отправлять работодателю. В Word можно отредактировать резюме.",
        mode="ready" if created else "menu",
    )
    ui.button("📕 Скачать PDF", "download", "pdf")
    ui.button("📘 Скачать Word", "download", "docx")
    ui.button("📦 Оба формата", "download", "both")
    ui.button("⬅️ К резюме", "show", key)
    return ui


def filename(name):
    # Only used for Telegram downloads. Leave room for the extension in UTF-8.
    safe = re.sub(r"[^\w’'-]+", "_", name).strip("_-'’")
    stem = safe.encode()[:180].decode(errors="ignore").rstrip("_-'’")
    return f"Резюме_{stem}" if stem else "Резюме"

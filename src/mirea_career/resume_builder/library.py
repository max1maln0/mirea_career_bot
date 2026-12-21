"""Short Telegram menus for the constructor, drafts and finished documents."""

import re

from .questions import SECTIONS
from .survey import Screen
from .templates import DEFAULT, TEMPLATES, template_id

LIMIT = 5


def draft_stage(entry):
    section = entry["section"]
    return f"Этап {section + 1} из {len(SECTIONS)} · {SECTIONS[section]}"


def short_title(title, limit):
    return title if len(title) <= limit else title[:limit - 1].rstrip() + "…"


def home_screen(documents, drafts, latest):
    can_create = max(documents, drafts) < LIMIT
    if latest:
        key, entry = latest
        role = entry["data"].get("role")
        title = short_title(role, 32) if role else "Последний черновик"
        body = f"{title}\n{draft_stage(entry)}"
    elif documents:
        body = "Готовое резюме можно изменить\nили скачать в форматах PDF и Word."
    else:
        body = "Ответы сохраняются автоматически.\nРезюме получишь в PDF и Word."
    counts = f"Готовых резюме · {documents}   |   Черновиков · {drafts}"
    ui = Screen(f"📄 Конструктор резюме\n\n{body}\n\n{counts}", mode="menu")
    if not can_create:
        section = "черновиков" if drafts >= LIMIT else "готовых резюме"
        ui.text += f"\nДля нового резюме освободи место в списке {section}."

    if latest:
        ui.button("▶️ Продолжить заполнение", "continue", key)
    elif can_create:
        ui.button("➕ Создать резюме", "new")
    if latest and can_create:
        ui.options([("➕ Создать", ("new",)), ("🎨 Шаблоны", ("samples", DEFAULT))])
    else:
        ui.button("🎨 Посмотреть шаблоны", "samples", DEFAULT)
    ui.options([("📂 Мои резюме", ("library",)), ("📝 Черновики", ("drafts",))])
    ui.button("⬅️ В главное меню", "exit")
    return ui


def list_screen(entries, *, drafts=False):
    title = "📝 Черновики" if drafts else "📂 Мои резюме"
    ui = Screen(f"{title} · {len(entries)} из {LIMIT}", mode="menu")
    if entries:
        ui.text += (
            "\n\nВыбери черновик, чтобы продолжить\nзаполнение с сохранённого шага."
            if drafts else "\n\nВыбери резюме, чтобы посмотреть,\nизменить или скачать его."
        )
    if drafts:
        for key, entry, date in entries:
            role = entry["data"].get("role") or f"Этап {entry['section'] + 1}"
            ui.button(f"📝 {short_title(role, 21)} · {date[:5]}", "draft", key)
    else:
        for key, role, name, date in entries:
            ui.button(f"📄 {short_title(role, 18)} · {name} · {date[:5]}", "show", key)
    if not entries:
        ui.text += (
            "\n\nЗдесь появятся начатые анкеты.\nОтветы сохраняются автоматически."
            if drafts else "\n\nЗдесь появятся готовые резюме.\nИх можно будет скачать в PDF и Word."
        )
    if len(entries) < LIMIT:
        ui.button("➕ Создать резюме", "new")
    ui.button("⬅️ К конструктору", "home")
    return ui


def draft_screen(key, entry, date):
    data = entry["data"]
    title = data.get("role") or "Черновик резюме"
    ui = Screen(
        f"📝 {title}\n\n{draft_stage(entry)}\n🎨 Шаблон «{TEMPLATES[template_id(data)].name}»"
        f"\n\nСохранено {date} мск",
        mode="menu",
    )
    ui.button("▶️ Продолжить заполнение", "continue", key)
    ui.button("🗑 Удалить черновик", "discard", key)
    ui.button("⬅️ Черновики", "drafts")
    return ui


def saved_screen(data, updated):
    ui = Screen(
        f"📄 {data['role']}\n\n{data['name']}\n"
        f"Шаблон «{TEMPLATES[template_id(data)].name}» · Обновлено {updated}",
        mode="menu",
    )
    ui.button("📥 Скачать PDF и Word", "files")
    ui.options([("👁 Просмотр", ("saved_preview",)), ("🎨 Шаблон", ("templates",))])
    ui.options([("✏️ Изменить", ("edit",)), ("📋 Анкета", ("details",))])
    ui.button("⬅️ Мои резюме", "library")
    return ui


def filename(name):
    # Only used for Telegram downloads. Leave room for the extension in UTF-8.
    safe = re.sub(r"[^\w’'-]+", "_", name).strip("_-'’")
    stem = safe.encode()[:180].decode(errors="ignore").rstrip("_-'’")
    return f"Резюме_{stem}" if stem else "Резюме"

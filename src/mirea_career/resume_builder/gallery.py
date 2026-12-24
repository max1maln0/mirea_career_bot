"""Telegram gallery. Only the public, fictional examples may be cached."""

import logging
from functools import lru_cache
from pathlib import Path

from .documents import preview
from .layout import DEFAULT_COLOR
from .library import capacity_button
from .survey import Screen
from .templates import TEMPLATES, template_id


@lru_cache(maxsize=len(TEMPLATES))
def example(key):
    if key not in TEMPLATES:
        raise ValueError("Шаблон не найден.")
    return Path(__file__).with_name("samples").joinpath(key + ".jpg").read_bytes()


def gallery(key, selected, *, saved, personal=None, notice="", page_index=0, full=None):
    keys = list(TEMPLATES)
    index = keys.index(key)
    theme = TEMPLATES[key]
    current = key == selected
    title = f"🎨 {theme.name} · {index + 1} из {len(keys)}"
    # Keep a short, fixed set of lines and rows so the arrows stay in place.
    if personal:
        image, pages = personal
        caption = "Твоё резюме" + (f" · стр. {page_index + 1}/{pages}" if pages > 1 else "")
    else:
        image = example(key)
        caption = "Образец · " + theme.description
    if saved:
        caption += "\nОригинал сохранится."
    caption += "\nНажми, чтобы увеличить."
    if notice:
        caption += "\n\n" + notice
    ui = Screen(f"{title}\n{caption}", preview=image, sample_key=None if personal else key)
    before, after = keys[index - 1], keys[(index + 1) % len(keys)]
    browse = "samples" if selected is None else "browse"
    ui.rows.append(
        [
            ("‹ " + TEMPLATES[before].name, (browse, before)),
            (TEMPLATES[after].name + " ›", (browse, after)),
        ]
    )
    if selected is None:
        if full:
            capacity_button(ui, full)
        else:
            ui.button("➕ Начать с этим шаблоном", "new", key)
        ui.button("⬅️ К конструктору", "home")
        return ui
    if personal:
        ui.pages(page_index, pages, "template_page", key)
        ui.button("🖼 К образцу", "browse", key)
    else:
        ui.button("👁 С моими данными", "preview", key)
    if current:
        ui.button("✅ Уже выбран", "current")
    elif saved and full:
        capacity_button(ui, full)
    else:
        ui.button("📄 Создать копию" if saved else "🎨 Выбрать шаблон", "choose", key)
    ui.button("⬅️ К резюме" if saved else "⬅️ К проверке", "leave_gallery")
    return ui


def personal_preview(key, data, photo, config, saved, page_index=0, full=None):
    try:
        result = preview(
            {**data, "_template": key}, photo, config.get("color", DEFAULT_COLOR), config.get("headings"),
            page_index=page_index,
        )
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
        logging.getLogger(__name__).error("Resume preview failed (%s)", type(exc).__name__)
        return gallery(
            key, template_id(data), saved=saved, full=full, notice="Не удалось показать твоё резюме. Попробуй ещё раз."
        )
    return gallery(key, template_id(data), saved=saved, full=full, personal=result, page_index=page_index)

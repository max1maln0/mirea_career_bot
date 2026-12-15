"""Staff-only configuration. No template code or uploaded files are executed."""

import re

from .documents import DEFAULT_COLOR, HEADINGS
from .questions import FIELDS, GUIDE, OPTIONAL, SKILLS, clean
from .survey import Screen


def settings_screen(store, state, action, arg):
    config, started, completed = store.settings(lock=True)
    state["view"] = "admin"
    target = state.pop("target", None)
    if action == "text" and target:
        category, key = target
        if category in ("prompts", "headings"):
            value = clean(arg, 140 if category == "prompts" else 36)
            if "\n" in value:
                raise ValueError("Введи текст одной строкой.")
            config.setdefault(category, {})[key] = value
        elif category == "color":
            value = arg.strip().lstrip("#").upper()
            if not re.fullmatch("[0-9A-F]{6}", value) or any(
                int(value[i : i + 2], 16) > 85 for i in (0, 2, 4)
            ):
                raise ValueError("Нужен тёмный цвет. Каждая пара цифр должна быть от 00 до 55.")
            config["color"] = value
        else:
            if category == "skills":
                catalog = config.setdefault(category, SKILLS.copy())
                if not key:
                    key, sep, arg = arg.partition(":")
                    if not sep or len(catalog) >= 20:
                        raise ValueError("Формат «Направление: SQL, Excel». Максимум 20 направлений.")
                    key = clean(key, 36)
                items = [clean(item, 40) for item in arg.split(",") if item.strip()]
            else:
                catalog = config.setdefault(category, {})
                items = [clean(item, 150) for item in arg.splitlines() if item.strip()]
            if not 1 <= len(items) <= (24 if category == "skills" else 60):
                raise ValueError("Проверь список. Лимит — 24 навыка или 60 программ.")
            catalog[key] = list(dict.fromkeys(items))
        store.configure(config)
    elif action == "reset":
        if arg == "color":
            config.pop(arg, None)
        elif target:
            category, key = target
            if category == "skills" and key in SKILLS:
                config.setdefault("skills", SKILLS.copy())[key] = SKILLS[key]
            else:
                config.get(category, {}).pop(key, None)
        store.configure(config)
    elif action == "toggle":
        hidden = set(config.get("hidden", []))
        hidden.symmetric_difference_update([arg])
        config["hidden"] = sorted(hidden)
        store.configure(config)
        action = "branches"

    if action == "branches":
        ui = Screen(
            "Новые анкеты · отключённые вопросы будут пропущены. Активные черновики сохраняют свой порядок."
        )
        for key in sorted(OPTIONAL):
            prefix = "⚪ " if key in config.get("hidden", []) else "✅ "
            ui.button(prefix + FIELDS[key][0], "toggle", key)
    elif action == "headings":
        ui = Screen("Выбери заголовок. Новый текст будет одинаковым в PDF и DOCX.")
        for key in HEADINGS:
            ui.button(config.get("headings", {}).get(key, key), "configure", ["headings", key])
    elif action == "questions":
        ui = Screen("Выбери вопрос для изменения формулировки.")
        ui.options([(v[0], ("configure", ["prompts", k])) for k, v in FIELDS.items()])
    elif action == "skills":
        ui = Screen("Подборки навыков по направлениям")
        for key in config.get("skills", SKILLS):
            ui.button(key, "configure", ["skills", key])
        ui.button("➕ Добавить направление", "configure", ["skills", ""])
    elif action == "directions":
        ui = Screen("Справочник конструктора · выбери уровень и институт.")
        for level, faculties in GUIDE.items():
            for faculty in faculties:
                label = {
                    "undergraduate": "Бакалавриат и специалитет",
                    "masters": "Магистратура",
                    "postgraduate": "Аспирантура",
                }[level]
                ui.button(label + " · " + faculty, "configure", ["directions", level + "/" + faculty])
    elif action == "configure":
        state["target"] = arg
        category, key = arg
        if category == "headings":
            ui = Screen("Введи название раздела до 36 символов.\n\n" + config.get(category, {}).get(key, key))
        elif category == "prompts":
            ui = Screen(
                "Введи новую формулировку вопроса до 140 символов.\n\n"
                + config.get(category, {}).get(key, FIELDS[key][0])
            )
        elif category == "color":
            ui = Screen(
                "Активный шаблон PDF и DOCX · цвет левой колонки #"
                + config.get("color", DEFAULT_COLOR)
                + "\nВведи тёмный цвет в HEX, например #203451. Изменения применятся при следующей генерации."
            )
        elif category == "skills":
            ui = Screen(
                key
                + "\nВведи обновлённый список через запятую.\n\n"
                + ", ".join(config.get("skills", SKILLS)[key])
                if key
                else "Введи направление и навыки. Пример\nАналитика данных: SQL, R"
            )
        else:
            level, faculty = key.split("/")
            ui = Screen(
                "Введи обновлённый список, по одной программе на строку.\n\n"
                + "\n".join(config.get(category, {}).get(key, GUIDE[level][faculty]))
            )
        if key or category == "color":
            ui.button(
                "🗑 Удалить подборку" if category == "skills" and key not in SKILLS else "↩️ Вернуть исходное",
                "reset",
                category,
            )
    else:
        ui = Screen(f"Конструктор резюме · настройки\nНачато анкет · {started}\nЗавершено · {completed}")
        ui.button("🎨 Оформление PDF и DOCX", "configure", ["color", ""])
        ui.button("🔤 Заголовки PDF и DOCX", "headings")
        for label, key in (
            ("💬 Вопросы", "questions"),
            ("⏭ Пропуск вопросов", "branches"),
            ("🛠 Навыки", "skills"),
            ("🎓 Программы МИРЭА", "directions"),
        ):
            ui.button(label, key)
        ui.button("🏠 В главное меню", "exit")
        return ui
    ui.button("⬅️ К настройкам", "admin")
    return ui

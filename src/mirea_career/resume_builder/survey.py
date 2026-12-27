"""Pure survey navigation. The cursor and unfinished repeatable entry survive a restart."""

from dataclasses import dataclass, field

from .questions import (
    EDUCATION,
    FIELDS,
    GROUPS,
    MULTI,
    REQUIRED,
    SECTIONS,
    STEPS,
    choices,
    clean,
    validate,
)


@dataclass
class Screen:
    text: str
    rows: list = field(default_factory=list)
    photo: bytes | None = None
    preview: bytes | None = None
    sample_key: str | None = None
    close_preview: bool = False
    replace_menu: bool = False
    files: dict[str, bytes] | None = None
    filename: str = ""
    mode: str = "send"
    token: str = ""
    refresh: bool = False
    remove_keyboard: bool = False
    keyboard_notice: str = "Клавиатура для отправки номера скрыта."

    def button(self, label, *action):
        self.rows.append([(label, action)])

    def options(self, items, columns=2):
        for i in range(0, len(items), columns):
            self.rows.append(items[i : i + columns])

    def pages(self, index, count, action, template=None):
        if count <= 1:
            return

        def target(offset):
            page = (index + offset) % count
            return (action, [template, page] if template else page)

        self.rows.append([
            ("‹", target(-1)), (f"{index + 1} / {count}", ("current",)), ("›", target(1)),
        ])


def show(value):
    return ", ".join(value) if isinstance(value, list) else str(value)


def describe(record):
    return "\n".join(
        f"{FIELDS[k][0]} — {show(v)}"
        for k, v in record.items()
        if k in FIELDS and v and k not in ("photo", "masters")
    )


def summary(data):
    lines = []
    for i, steps in enumerate(STEPS):
        lines.append(f"{i + 1}. {SECTIONS[i]}")
        if steps[0] in GROUPS:
            entries = data.get(steps[0], [])
            body = "\n\n".join(describe(entry) for entry in entries)
        else:
            body = describe({k: data.get(k) for k in steps})
        if not i and data.get("photo"):
            body += "\nФото добавлено"
        lines.extend([body or "Пропущено", ""])
    return "\n".join(lines)


def normalize(data):
    # Resuming a legacy survey must not shift the user to an unrelated question.
    if data.get("level") == "Магистратура":
        data.pop("level")
        data["masters"] = "Да, добавить"
        for key in EDUCATION:
            if key in data:
                data["master_" + key] = data.pop(key)
        if course := data.get("master_course"):
            data["master_course"] = course.removeprefix("Магистратура, ")
    for key in ("preferred", "portfolio", "track"):
        data.pop(key, None)
    for job in data.get("jobs", []):
        job.pop("tools", None)
    return data


def upgrade(d):
    normalize(d["data"])
    d["hidden"] = [key for key in d.get("hidden", []) if key not in REQUIRED]
    if d.get("group") == "jobs":
        d["record"].pop("tools", None)
        d["pos"] = min(5, d["pos"])
    elif d["section"] == 0:
        d["pos"] = min(5, d["pos"])
    elif d["section"] == 4 and d["data"].get("masters"):
        jump(d, 4)
    elif d["section"] == 5:
        if d.get("pending"):
            d["data"]["skills"] = d["pending"]
        jump(d, 5)


def valid_education(data):
    if data.get("masters") == "Да, добавить":
        if data.get("level") not in ("Бакалавриат", "Специалитет") or not data.get("master_school"):
            return False
        if data.get("graduation") and data.get("master_graduation", "9999") < data["graduation"]:
            return False
    return all(
        not data.get(key) or data[key] in choices(key, data, {}, None)
        for key in ("course", "master_course")
    )


def complete(data):
    return bool(
        data.get("name")
        and data.get("role")
        and data.get("phone")
        and data.get("email")
        and valid_education(data)
    )


def start(config, values=None, original=None):
    return {
        "data": normalize(values or {}),
        "section": 9 if original else 0,
        "pos": 0,
        "original": original,
        "hidden": [k for k in config.get("hidden", []) if k not in REQUIRED],
    }


def cursor(d):
    return d["section"], d["pos"]


def current(d):
    i, j = cursor(d)
    if i == 9:
        return "review"
    return GROUPS[d["group"]][j] if "group" in d else STEPS[i][j]


def fields(d):
    return d["record"] if "group" in d else d["data"]


def jump(d, section, pos=0):
    d.update(section=section, pos=pos, page=0)
    d.pop("pending", None)


def advance(d, delta=1):
    i, j = cursor(d)
    if "group" in d:
        group = d["group"]
        index = d["index"]
        j += delta
        while 0 <= j < len(GROUPS[group]):
            key = GROUPS[group][j]
            if key not in d["hidden"] or d["record"].get(key):
                jump(d, i, j)
                return
            j += delta
        if delta > 0:
            rows = d["data"].setdefault(group, [])
            rows[index : index + 1] = [d["record"]]
        for k in ("group", "record", "index"):
            d.pop(k)
        jump(d, i)
        return
    while True:
        j += delta
        if not 0 <= j < len(STEPS[i]):
            if d.get("editing"):
                d.pop("editing")
                jump(d, 9)
                return
            i += delta
            if i == 9:
                jump(d, 9)
                return
            if i < 0:
                jump(d, 0)
                return
            j = 0 if delta > 0 else len(STEPS[i]) - 1
        key = STEPS[i][j]
        data = d["data"]
        if key == "masters" and data.get("level") not in ("Бакалавриат", "Специалитет"):
            continue
        if key.startswith("master_") and data.get("masters") != "Да, добавить":
            continue
        if key == "course" and not data.get("level"):
            continue
        if key in d["hidden"] and not d["data"].get(key):
            continue
        jump(d, i, j)
        return


def question(d, config, username):
    key = current(d)
    i = d["section"]
    data = d["data"]
    value = fields(d).get(key)
    _, prompt, example = FIELDS[key]
    hint = {
        "photo": "Можно пропустить. Подойдёт фотография до 5 МБ.",
        "jobs": "Можно добавить несколько мест работы. Если опыта пока нет, переходи к образованию.",
        "projects": "Подойдут учебный проект, хакатон, сертификат или другое достижение.",
        "languages": "Добавь каждый язык отдельно и укажи уровень владения.",
        "employment": "Можно выбрать несколько вариантов.",
        "mode": "Можно выбрать несколько вариантов.",
        "schedule": "Можно выбрать несколько вариантов.",
    }.get(key, "")
    if key == "kind" and d.get("custom_kind"):
        prompt, example = "Как назвать этот вид достижения?", "Научная конференция"
    else:
        prompt = config.get("prompts", {}).get(key, prompt)
    if key == "title":
        example = {
            "Проект": "Карта свободных аудиторий РТУ МИРЭА",
            "Хакатон": "Кубок ИРИП",
            "Курс": "Основы анализа данных в Яндекс Практикуме",
        }.get(fields(d).get("kind"), "Студенческая весна")
    parts = [f"Этап {i + 1} из {len(SECTIONS)} · {SECTIONS[i]}", prompt]
    if hint:
        parts.append(hint)
    if example:
        parts.append("Например: " + example)
    screen = Screen("\n\n".join(parts), mode="question")
    if key == "phone":
        screen.button("📱 Отправить мой номер", "share")
    if key in GROUPS:
        for index, row in enumerate(value or []):
            screen.button(
                "✏️ " + row[{"jobs": "company", "languages": "language", "projects": "title"}[key]][:45],
                "entry",
                index,
            )
        if len(value or []) < 10:
            screen.button(
                "➕ " + {"jobs": "Место работы", "languages": "Язык", "projects": "Добавить запись"}[key],
                "entry",
                len(value or []),
            )
        screen.button("➡️ Дальше" if value else "⏭ Нет опыта" if key == "jobs" else "⏭ Пропустить", "next")
    else:
        if value and key not in MULTI and not d.get("custom_kind"):
            screen.text += "\n\nСохранено · " + ("фото" if key == "photo" else show(value))
            screen.button("✅ Оставить как есть", "keep")
        opts = [] if d.get("custom_kind") else choices(key, data, config, username)
        if key in MULTI:
            picked = d.get("pending", value or [])
            if picked:
                screen.text += "\n\nВыбрано · " + show(picked)
            opts = list(dict.fromkeys(opts + picked))
        page = min(d.get("page", 0), max(0, (len(opts) - 1) // 8))
        buttons = []
        for option in opts[page * 8 : page * 8 + 8]:
            prefix = "✅ " if key in MULTI and option in picked else ""
            short = {
                "Полная занятость": "Полная",
                "Частичная занятость": "Частичная",
                "Проектная работа": "Проектная",
            }
            label = short.get(option, option) if key in MULTI else option
            buttons.append((prefix + label[:60], ("option", option)))
        screen.options(buttons, 1 if any(len(x[0]) > 17 for x in buttons) else 2)
        nav = []
        if page:
            nav.append(("⬅️ Назад по списку", ("page", page - 1)))
        if len(opts) > (page + 1) * 8:
            nav.append(("Ещё ➡️", ("page", page + 1)))
        if nav:
            screen.rows.append(nav)
        actions = []
        if key in MULTI and picked:
            actions.append(("✅ Готово", ("done",)))
        if key not in REQUIRED and key != "masters":
            actions.append(("🧹 Очистить" if value else "⏭ Пропустить", ("skip",)))
        if actions:
            screen.rows.append(actions)
        if "group" in d and not d["pos"] and d["index"] < len(data.get(d["group"], [])):
            screen.button("🗑 Удалить запись", "remove_entry")
    if d.get("editing") and "group" not in d and complete(data):
        screen.button("🔎 К проверке", "review")
    exit_label = "💾 Сохранить и выйти" if data.keys() - {"_template"} else "🏠 В главное меню"
    screen.button("⬅️ Назад", "back")
    screen.button(exit_label, "exit")
    return screen


def answer(d, action, arg, store):
    key = current(d)
    record = fields(d)
    if action == "back":
        if d.pop("custom_kind", False):
            return
        advance(d, -1)
        return
    if action == "page":
        d["page"] = arg
        return
    if key in GROUPS:
        if action == "entry":
            rows = record.get(key, [])
            d.update(group=key, index=arg, record=rows[arg].copy() if arg < len(rows) else {})
            jump(d, d["section"])
        elif action == "next":
            advance(d)
        else:
            raise ValueError("Выбери действие под вопросом.")
        return
    if action == "remove_entry":
        d["data"][d["group"]].pop(d["index"])
        advance(d, -1)
        return
    if key == "kind" and action == "option" and arg == "Другое":
        d["custom_kind"] = True
        return
    if key == "skills" and action == "text":
        items = list(dict.fromkeys(clean(x, 60) for x in arg.replace("\n", ",").split(",") if x.strip()))
        if not 1 <= len(items) <= 24:
            raise ValueError("Укажи от 1 до 24 навыков через запятую.")
        record[key] = items
        advance(d)
        return
    if key == "skills" and action == "keep":
        advance(d)
        return
    if key in MULTI and action not in ("skip", "done"):
        selected = d.get("pending", record.get(key, [])).copy()
        if action == "option":
            if arg in selected:
                selected.remove(arg)
            else:
                selected.append(arg)
        else:
            raise ValueError("Отметь пункты кнопками и нажми «Готово».")
        d["pending"] = selected
        return
    previous = record.get(key)
    if action == "skip":
        if key in REQUIRED or key == "masters":
            raise ValueError("Это обязательное поле.")
        record.pop(key, None)
        if key == "photo":
            store.set_photo(None)
    elif key == "photo":
        if action == "photo":
            store.set_photo(arg)
            record[key] = True
        elif action != "keep":
            raise ValueError("Нужно отправить фотографию или пропустить шаг.")
    elif action == "done":
        record[key] = d.get("pending", record.get(key, []))
    else:
        if action == "keep":
            arg = record[key]
        elif action not in ("text", "option"):
            raise ValueError("Выбери один из вариантов под вопросом.")
        record[key] = validate(key, arg, record)
        d.pop("custom_kind", None)
    if previous != record.get(key):
        if key in ("school", "master_school", "level", "faculty", "master_faculty"):
            prefix = "master_" if key.startswith("master_") else ""
            record.pop(prefix + "direction", None)
            if not key.endswith("faculty"):
                record.pop(prefix + "faculty", None)
                record.pop(prefix + "course", None)
        if key == "level" and record.get(key) not in ("Бакалавриат", "Специалитет"):
            record.pop("masters", None)
        if key in ("level", "masters") and record.get("masters") != "Да, добавить":
            for field_name in EDUCATION:
                record.pop("master_" + field_name, None)
    advance(d)

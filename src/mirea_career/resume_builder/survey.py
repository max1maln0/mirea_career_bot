"""Pure survey navigation. The cursor and unfinished repeatable entry survive a restart."""

from dataclasses import dataclass, field

from .questions import (
    CONTACTS,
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
    files: tuple | None = None
    filename: str = ""
    mode: str = "send"
    token: str = ""
    refresh: bool = False

    def button(self, label, *action):
        self.rows.append([(label, action)])

    def options(self, items, columns=2):
        for i in range(0, len(items), columns):
            self.rows.append(items[i : i + columns])


def show(value):
    return ", ".join(value) if isinstance(value, list) else str(value)


def describe(record):
    return "\n".join(
        f"{FIELDS[k][0]} — {show(v)}"
        for k, v in record.items()
        if k in FIELDS and v and k not in ("photo", "track")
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


def complete(data):
    return bool(data.get("name") and data.get("role") and any(data.get(k) for k in CONTACTS))


def start(config, values=None, original=None):
    return {
        "data": values or {},
        "section": 9 if original else 0,
        "pos": 0,
        "original": original,
        "hidden": config.get("hidden", []),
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
        if key == "preferred" and sum(bool(d["data"].get(k)) for k in CONTACTS) < 2:
            d["data"].pop("preferred", None)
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
    prompt, hint = FIELDS[key]
    prompt = config.get("prompts", {}).get(key, prompt)
    title = f"Этап {i + 1} из 10 · {SECTIONS[i]}"
    if key == "name":
        hint += (
            "\n\nОтветы сохраняются в черновике. Для PDF и Word нужны имя, должность и один контакт. "
            "Управлять данными можно в разделе «Мои резюме» и в меню черновика. "
            "При удалении файлов из конструктора копии в чате сохраняются."
        )
    if key == "projects" and not data.get("jobs"):
        hint += " Пока нет опыта? Опиши свою роль в учебном проекте и что получилось."
    example = (
        ""
        if key in GROUPS or key in ("preferred", "photo", "travel", "relocation", "kind", "track")
        else "Пример · "
    )
    screen = Screen(f"{title}\n\n{prompt}\n{example}{hint}")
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
        if value and key not in MULTI:
            screen.text += "\n\nСохранено · " + ("фото" if key == "photo" else show(value))
            screen.button("✅ Оставить как есть", "keep")
        opts = choices(key, data, config, username)
        if key in MULTI:
            screen.text += "\nМожно выбрать несколько вариантов."
            picked = d.get("pending", value or [])
            if picked:
                screen.text += "\n\nВыбрано · " + show(picked)
            opts = list(dict.fromkeys(opts + picked))
        page = min(d.get("page", 0), max(0, (len(opts) - 1) // 8))
        buttons = []
        for option in opts[page * 8 : page * 8 + 8]:
            prefix = "✅ " if key in MULTI and option in picked else ""
            buttons.append((prefix + option[:60], ("option", option)))
        screen.options(buttons, 1 if any(len(x[0]) > 17 for x in buttons) else 2)
        nav = []
        if page:
            nav.append(("⬅️ Назад по списку", ("page", page - 1)))
        if len(opts) > (page + 1) * 8:
            nav.append(("Ещё ➡️", ("page", page + 1)))
        if nav:
            screen.rows.append(nav)
        if key in MULTI and picked:
            screen.button("✅ Готово", "done")
        if key not in REQUIRED and (key != "telegram" or data.get("phone") or data.get("email")):
            screen.button("🧹 Очистить" if value else "⏭ Пропустить", "skip")
        if key == "telegram" and not (data.get("phone") or data.get("email")):
            screen.text += "\nНужен хотя бы один контакт. Можно вернуться и указать телефон или почту."
        if "group" in d and not d["pos"] and d["index"] < len(data.get(d["group"], [])):
            screen.button("🗑 Удалить запись", "remove_entry")
    if d.get("editing") and "group" not in d and complete(data):
        screen.button("🔎 К проверке", "review")
    screen.rows.append([("⬅️ Назад", ("back",)), ("🏠 В главное меню", ("exit",))])
    return screen


def answer(d, action, arg, store):
    key = current(d)
    record = fields(d)
    if action == "back":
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
    if key in MULTI and action not in ("skip", "done"):
        selected = d.get("pending", record.get(key, [])).copy()
        if action == "option":
            if arg in selected:
                selected.remove(arg)
            else:
                selected.append(arg)
        elif action == "text" and key == "skills":
            items = [clean(x, 40) for x in arg.split(",") if x.strip()]
            if not items:
                raise ValueError("Введи навыки через запятую.")
            selected = list(dict.fromkeys(selected + items))
        else:
            raise ValueError("Отметь пункты кнопками и нажми «Готово».")
        if len(selected) > 24:
            raise ValueError("Можно выбрать до 24 навыков.")
        d["pending"] = selected
        return
    if action == "skip":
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
        elif action not in ("text", "option") or (
            action == "text" and key in ("preferred", "track", "kind", "travel", "relocation")
        ):
            raise ValueError("Выбери один из вариантов под вопросом.")
        record[key] = validate(key, arg, record)
    if key in CONTACTS and record.get("preferred") not in [v for k, v in CONTACTS.items() if record.get(k)]:
        record.pop("preferred", None)
    advance(d)

"""Per-user state transitions in PostgreSQL. Callback ids only address the current screen."""

import logging
import secrets

from .admin import settings_screen
from .documents import DEFAULT_COLOR, render
from .questions import MULTI, SECTIONS
from .storage import Store
from .survey import Screen, answer, complete, current, jump, question, start, summary

LIMIT = 5


class Builder:
    def __init__(self, database, staff):
        self.database = database
        self.staff = staff

    def wants_photo(self, owner):
        with self.database.snapshot() as db:
            state = Store(db, owner, self.database).load()
            return state.get("view") == "ask" and current(state["draft"]) == "photo"

    def handle(self, owner, event, payload=None, username=None):
        with self.database.edit_record("cv", self.database.privacy.token("cv", owner).hex()) as db:
            store = Store(db, owner, self.database)
            state = store.load()
            view = state.get("view")
            if event == "pause":
                if state:
                    store.save({"draft": state["draft"]} if state.get("draft") else {})
                return
            if event == "callback":
                try:
                    token, index = payload.split(":")
                    if state.get("token") != token or not index.isdecimal():
                        raise ValueError
                    event, *args = state["actions"][int(index)]
                    payload = args[0] if args else None
                except (KeyError, ValueError, IndexError):
                    return Screen("Эта кнопка устарела. Используй последнее сообщение или команду /resume.")
            elif event in ("contact", "photo", "text", "invalid"):
                if view != "ask" and not (view == "admin" and state.get("target")):
                    return
            elif event not in ("open", "admin"):
                return
            if event == "share":
                return Screen("Нажми «Отправить номер» на клавиатуре или введи его вручную.", mode="share")
            if event == "exit":
                store.save({"draft": state["draft"]} if state.get("draft") else {})
                return Screen("", mode="exit")
            old_key = current(state["draft"]) if view == "ask" else None
            try:
                if event == "admin" or (view == "admin" and event != "open"):
                    if owner not in self.staff:
                        return
                    screen = settings_screen(store, state, event, payload)
                else:
                    screen = self.transition(store, state, event, payload, username)
            except ValueError as exc:
                # A failed answer must not advance the cursor or override the last keyboard.
                if view != "ask":
                    return Screen(str(exc))
                state = store.load()
                screen = question(state["draft"], store.settings()[0], username)
                screen.text = str(exc) + "\n\n" + screen.text
            screen.refresh = event == "page" or (
                event == "option"
                and view == "ask"
                and state.get("view") == "ask"
                and current(state["draft"]) in MULTI
                and old_key in MULTI
            )
            state["token"] = secrets.token_hex(8)
            state["actions"] = [action for row in screen.rows for _, action in row]
            screen.token = state["token"]
            store.save(state)
            return screen

    def transition(self, store, state, action, arg, username):
        draft = state.get("draft")
        state.pop("target", None)
        config = store.settings()[0]
        if action in ("open", "home"):
            documents = store.library()
            if draft or documents or action == "home":
                state["view"] = "home"
                ui = Screen(
                    "Конструктор резюме\n\nЧерновик сохраняется после каждого ответа. "
                    "После проверки пришлю PDF и редактируемый Word."
                )
                if draft:
                    ui.button("▶️ Продолжить заполнение", "continue")
                ui.button("➕ Новое резюме", "new")
                ui.button("📂 Мои резюме", "library")
                if draft:
                    ui.button("🗑 Удалить черновик", "discard")
                if store.owner in self.staff:
                    ui.button("⚙️ Настройки конструктора", "admin")
                ui.button("🏠 В главное меню", "exit")
                return ui
            action = "new"

        if action in ("new", "edit", "discard"):
            if action == "new" and len(store.library()) >= LIMIT:
                ui = Screen(f"Сохранено {LIMIT} резюме. Удали одно, чтобы создать новое.")
                ui.button("📂 Мои резюме", "library")
                ui.button("⬅️ Назад", "home")
                return ui
            if draft:
                state["view"] = "confirm"
                ui = Screen("Удалить текущий черновик и его фото? Готовые резюме сохранятся.")
                ui.button("🗑 Да, удалить черновик", "confirmed", action)
                ui.button("↩️ Отмена", "home")
                return ui
        if action == "confirmed":
            action = arg
            if action == "discard":
                state.pop("draft", None)
                store.set_photo(None)
                return self.transition(store, state, "home", None, username)
        if action == "new":
            store.started()
            store.set_photo(None)
            draft = state["draft"] = start(config)
        elif action == "edit":
            data, photo = store.get(state["selected"])
            store.set_photo(photo)
            draft = state["draft"] = start(config, data, state["selected"])
        elif action == "library":
            state["view"] = "library"
            docs = store.library()
            ui = Screen("📂 Мои резюме" if docs else "Готовых резюме пока нет.")
            for key, role, date in docs:
                ui.button("📄 " + role[:36] + " · " + date, "show", key)
            ui.button("⬅️ К конструктору", "home")
            return ui
        elif action in ("show", "files", "delete", "remove"):
            if action == "show":
                state["selected"] = arg
            key = state["selected"]
            data, photo = store.get(key)
            state["view"] = "saved"
            if action == "remove":
                store.remove(key)
                if draft and draft["original"] == key:
                    store.set_photo(None)
                    state.pop("draft")
                state.pop("selected")
                ui = self.transition(store, state, "library", None, username)
                ui.text = "Резюме удалено из конструктора.\n\n" + ui.text
                return ui
            if action == "delete":
                ui = Screen(
                    "Удалить анкету, её черновик правок, фото и оба файла? "
                    "Сообщения и файлы, уже полученные в Telegram, останутся в чате."
                )
                ui.button("🗑 Удалить", "remove")
                ui.button("↩️ Отмена", "show", key)
                return ui
            if action == "files":
                return ready(data, store.files(key))
            ui = Screen(summary(data), photo=photo)
            ui.button("📥 Получить PDF и DOCX", "files")
            ui.button("✏️ Редактировать резюме", "edit")
            ui.button("🗑 Удалить резюме", "delete")
            ui.button("⬅️ Мои резюме", "library")
            return ui
        elif action == "sections":
            state["view"] = "sections"
            ui = Screen("Какой раздел исправить?")
            for index, name in enumerate(SECTIONS[:-1]):
                ui.button(f"{index + 1}. {name}", "section", index)
            ui.button("⬅️ К проверке", "review")
            return ui
        elif action == "section":
            jump(draft, arg)
            draft["editing"] = True
        elif action == "review":
            draft.pop("editing", None)
            jump(draft, 9)
        elif action == "generate" and state["view"] == "review" and complete(draft["data"]):
            data = draft["data"]
            photo = store.photo()
            try:
                files = render(data, photo, config.get("color", DEFAULT_COLOR), config.get("headings"))
            except Exception as exc:
                logging.getLogger(__name__).error("Resume generation failed (%s)", type(exc).__name__)
                ui = Screen("Не удалось собрать файлы. Ответы сохранены.")
                ui.button("🔄 Повторить попытку", "generate")
                ui.button("⬅️ Вернуться к проверке", "review")
                return ui
            key = store.publish(draft["original"], data, photo, *files)
            store.set_photo(None)
            state.clear()
            state.update(view="saved", selected=key)
            return ready(data, files)
        elif action != "continue":
            if action == "back" and draft["section"] == 0 and not draft["pos"] and not draft.get("editing"):
                return self.transition(store, state, "home", None, username)
            if action == "invalid":
                raise ValueError(arg)
            if action == "contact":
                if current(draft) != "phone":
                    raise ValueError("Контакт можно отправить на шаге с номером телефона.")
                action = "text"
            answer(draft, action, arg, store)

        if current(draft) == "review":
            state["view"] = "review"
            ui = Screen("Этап 10 из 10 · Проверка\n\n" + summary(draft["data"]), photo=store.photo())
            if complete(draft["data"]):
                ui.button("📄 Сформировать резюме", "generate")
            else:
                ui.text += "\nУкажи фамилию и имя, должность и хотя бы один контакт."
            ui.button("✏️ Редактировать раздел", "sections")
            ui.button("🏠 В главное меню", "exit")
            return ui
        state["view"] = "ask"
        return question(draft, config, username)


def ready(data, files):
    ui = Screen(
        "Резюме готово. Отправляй работодателю PDF, а для правок используй Word.",
        files=files,
        filename="Резюме_" + data["name"].split()[0][:45],
        mode="ready",
    )
    ui.button("✏️ Редактировать резюме", "edit")
    ui.button("📂 Мои резюме", "library")
    ui.button("🏠 В главное меню", "exit")
    return ui

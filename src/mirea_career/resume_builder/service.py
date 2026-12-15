"""Per-user state transitions in PostgreSQL. Callback ids only address the current screen."""

import logging
import secrets
import time

from ..consultations.validation import OPTIONS
from ..limits import RequestLimit
from .admin import settings_screen
from .documents import DEFAULT_COLOR, render
from .questions import MULTI, SECTIONS
from .storage import Store
from .survey import (
    Screen,
    answer,
    complete,
    current,
    jump,
    question,
    start,
    summary,
    upgrade,
    valid_education,
)

LIMIT = 5
POLICY = OPTIONS["consent"]


def accepted(record):
    return record.get("version") == POLICY["version"] and bool(record.get("acceptedAt"))


def consent_screen(state, target):
    state["view"] = "consent"
    ui = Screen(
        "🔐 Обработка персональных данных\n\n"
        "Бот сохранит твои ответы и фото, если ты его добавишь. "
        "По ним он подготовит резюме в PDF и Word. Черновик и готовое резюме "
        "можно удалить в разделе «Мои резюме».\n\n"
        "Даёшь согласие на обработку персональных данных для создания и хранения резюме?",
        mode="consent",
    )
    ui.button("✅ Даю согласие", "consent", [target, POLICY["version"]])
    ui.button("⬅️ Не даю согласия", "home" if target == "new" else "library")
    return ui


class Builder:
    def __init__(self, database, staff):
        self.database = database
        self.staff = staff
        self.generations = RequestLimit(3)

    def wants_photo(self, owner):
        with self.database.snapshot() as db:
            state = Store(db, owner, self.database).load()
            if state.get("draft") and not state.get("schema"):
                upgrade(state["draft"])
            if state.get("view") != "ask" or current(state["draft"]) != "photo":
                return False
            if not accepted(state["draft"].get("consent", {})):
                return None  # Ask for consent before downloading a legacy session's first photo.
            return True

    def handle(self, owner, event, payload=None, username=None):
        tag = self.database.privacy.token("cv", owner)
        with self.database.pool.connection() as db:
            if event == "pause":
                # A cold menu needs one indexed lookup and no advisory lock. Re-read
                # the session after locking if another handler was already editing it.
                locked = db.execute(
                    """SELECT pg_advisory_xact_lock(hashtext('cv'), hashtext(%s))
                       WHERE EXISTS (SELECT 1 FROM cv_sessions WHERE owner=%s)""",
                    (tag.hex(), tag),
                ).fetchone()
                if not locked:
                    return False
            else:
                db.execute("SELECT pg_advisory_xact_lock(hashtext('cv'), hashtext(%s))", (tag.hex(),))
            store = Store(db, owner, self.database)
            state = store.load()
            if state and not state.get("schema"):
                if state.get("draft"):
                    upgrade(state["draft"])
                state.pop("token", None)
                if event == "callback":
                    event = "open"
            view = state.get("view")
            if event == "pause":
                if state:
                    store.park(state)
                    store.save({})
                return state.get("sharing", False)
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
            # Reopen old sessions without consuming a contact, answer or stale
            # generation callback before the current policy has been accepted.
            if (view in ("ask", "review", "sections") and state.get("draft")
                    and not accepted(state["draft"].get("consent", {}))
                    and event not in ("open", "exit", "home", "library", "admin")):
                event, payload = "resume", None
            if event == "share":
                state.update(sharing=True, schema=2)
                store.save(state)
                return Screen("Нажми «Отправить номер» на клавиатуре или введи его вручную.", mode="share")
            if event == "exit":
                store.park(state)
                store.save({})
                return Screen("", mode="exit", remove_keyboard=bool(state.get("sharing")))
            sharing = state.pop("sharing", False)
            old_key = current(state["draft"]) if view == "ask" else None
            try:
                if event == "admin" or (view == "admin" and event != "open"):
                    if owner not in self.staff:
                        return
                    store.park(state)
                    screen = settings_screen(store, state, event, payload)
                else:
                    screen = self.transition(store, state, event, payload, username)
            except ValueError as exc:
                # A failed answer must not advance the cursor or override the last keyboard.
                if view != "ask":
                    return Screen(str(exc))
                state = store.load()
                if not state.get("schema"):
                    upgrade(state["draft"])
                state.pop("sharing", None)
                screen = question(state["draft"], store.settings()[0], username)
                screen.text = str(exc) + "\n\n" + screen.text
            screen.remove_keyboard = sharing or event == "contact"
            if (
                screen.remove_keyboard
                and old_key == "phone"
                and state.get("view") == "ask"
                and current(state["draft"]) == "email"
            ):
                screen.keyboard_notice = "Номер сохранён."
            state["schema"] = 2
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
        consent = None
        if action == "consent":
            action, version = arg
            if version != POLICY["version"]:
                return consent_screen(state, action)
            consent = {"version": version, "acceptedAt": int(time.time())}
        if action in ("open", "home", "library", "new", "edit"):
            store.park(state)
        if action in ("open", "home"):
            state["view"] = "home"
            ui = Screen(
                "📝 Конструктор резюме\n\n"
                "Отвечай на вопросы в удобном темпе. После проверки пришлю PDF и редактируемый Word.\n\n"
                "Для резюме понадобятся фамилия и имя, телефон, почта и желаемая должность.\n\n"
                "Ответы сохраняются автоматически. В «Моих резюме» можно продолжить или удалить "
                "черновик. При удалении резюме копии в чате сохраняются."
            )
            ui.rows.append([("➕ Создать новое", ("new",)), ("📂 Мои резюме", ("library",))])
            ui.button("🏠 В главное меню", "exit")
            return ui
        if action == "library":
            state["view"] = "library"
            docs, drafts = store.library(), store.drafts()
            ui = Screen(
                "📂 Мои резюме\n\n📝 Черновики можно продолжить.\n📄 Готовые резюме можно скачать или изменить."
                if docs or drafts
                else "📂 Мои резюме\n\nЗдесь появятся твои черновики и готовые резюме."
            )
            for key, entry, date in drafts:
                title = (
                    entry["data"].get("role") or entry["data"].get("name") or f"Этап {entry['section'] + 1}"
                )
                ui.button(f"📝 {title[:24]} · {date}", "draft", key)
            for key, role, date in docs:
                ui.button("📄 " + role[:36] + " · " + date, "show", key)
            ui.button("⬅️ К конструктору", "home")
            return ui
        if action in ("draft", "discard", "discard_confirm"):
            if action == "discard_confirm":
                store.take_draft(arg, discard=True)
                return self.transition(store, state, "library", None, username)
            if action == "discard":
                ui = Screen("Удалить этот черновик вместе с фотографией? Готовые файлы сохранятся.")
                ui.button("🗑 Да, удалить", "discard_confirm", arg)
                ui.button("↩️ Отмена", "draft", arg)
                return ui
            entry = next((d for k, d, _ in store.drafts() if k == arg), None)
            if entry is None:
                return self.transition(store, state, "library", None, username)
            ui = Screen("📝 Черновик\n\n" + summary(entry["data"]))
            ui.button("▶️ Продолжить заполнение", "continue", arg)
            ui.button("🗑 Удалить черновик", "discard", arg)
            ui.button("⬅️ Мои резюме", "library")
            return ui
        if action in ("new", "edit"):
            drafts = store.drafts()
            if action == "edit":
                for key, entry, _ in drafts:
                    if entry.get("original") == state["selected"]:
                        return self.transition(store, state, "draft", key, username)
            if len(drafts) >= LIMIT or (action == "new" and store.count() >= LIMIT):
                ui = Screen(
                    "Можно хранить пять черновиков и пять готовых резюме. Освободи место в «Моих резюме»."
                )
                ui.button("📂 Мои резюме", "library")
                ui.button("⬅️ Назад", "home")
                return ui
        if action == "new":
            if not consent:
                return consent_screen(state, "new")
            store.started()
            draft = state["draft"] = start(config)
            draft["consent"] = consent
        elif action in ("continue", "resume"):
            if action == "continue":
                draft = state["draft"] = store.take_draft(arg)
            if consent:
                draft["consent"] = consent
            if not accepted(draft.get("consent", {})):
                return consent_screen(state, "resume")
            draft.pop("last_section", None)
        elif action == "edit":
            data, photo = store.get(state["selected"])
            previous = data.pop("_consent", {})
            consent = consent or previous
            if not accepted(consent):
                return consent_screen(state, "edit")
            store.set_photo(photo)
            draft = state["draft"] = start(config, data, state["selected"])
            draft["consent"] = consent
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
                return ready(key, store.files(key))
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
            if not draft.get("original") and store.count() >= LIMIT:
                ui = Screen("Сохранено пять готовых резюме. Удали одно, чтобы выпустить новое.")
                ui.button("📂 Мои резюме", "library")
                return ui
            wait = self.generations.retry_after(store.owner)
            if wait:
                ui = Screen(f"Можно сформировать три резюме за минуту. Ответы сохранены. Повтори через {wait} сек.")
                ui.button("🔄 Повторить попытку", "generate")
                ui.button("⬅️ К проверке", "review")
                return ui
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
            answers = {**data, "_consent": draft["consent"]}
            key = store.publish(draft["original"], answers, photo, *files)
            store.set_photo(None)
            state.clear()
            state.update(view="saved", selected=key)
            return ready(key, files)
        else:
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
            elif not valid_education(draft["data"]):
                ui.text += "\nПроверь уровень образования, курс и годы выпуска."
            else:
                ui.text += "\nУкажи фамилию и имя, должность, телефон и электронную почту."
            ui.button("✏️ Редактировать раздел", "sections")
            ui.button("🏠 В главное меню", "exit")
            return ui
        state["view"] = "ask"
        return question(draft, config, username)


def ready(key, files):
    ui = Screen(
        "Резюме готово. Отправляй работодателю PDF, а для правок используй Word.",
        files=files,
        filename="resume-" + key,
        mode="ready",
    )
    ui.button("✏️ Редактировать резюме", "edit")
    ui.button("📂 Мои резюме", "library")
    ui.button("🏠 В главное меню", "exit")
    return ui

"""Per-user state transitions in PostgreSQL. Callback ids only address the current screen."""

import logging
import secrets
import time

from ..consultations.validation import OPTIONS
from ..limits import RequestLimit
from .admin import settings_screen
from .documents import first_page, render
from .gallery import gallery, personal_preview
from .layout import DEFAULT_COLOR
from .library import (
    LIMIT,
    draft_screen,
    filename,
    home_screen,
    list_screen,
    saved_screen,
)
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
from .templates import TEMPLATES, template_id

POLICY = OPTIONS["consent"]


def accepted(record):
    return record.get("version") == POLICY["version"] and bool(record.get("acceptedAt"))


def consent_screen(state, target, template=None):
    state["view"] = "consent"
    chosen = f"Выбран шаблон «{TEMPLATES[template].name}».\n\n" if template in TEMPLATES else ""
    ui = Screen(
        "🔐 Обработка персональных данных\n\n"
        f"{chosen}Бот сохранит твои ответы и фото, если ты его добавишь. "
        "По ним он подготовит резюме в PDF и Word. Черновик и готовое резюме "
        "можно удалить в конструкторе.\n\n"
        "Даёшь согласие на обработку персональных данных для создания и хранения резюме?",
        mode="consent",
    )
    ui.button("✅ Даю согласие", "consent", [target, POLICY["version"], template])
    ui.button("⬅️ Не даю согласия", "library" if target in ("edit", "templates") else "home")
    return ui


class Builder:
    def __init__(self, database, staff):
        self.database = database
        self.staff = staff
        self.generations = RequestLimit(3)
        self.previews = RequestLimit(6)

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
            callback = event == "callback"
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
                    if event == "current":
                        # The selected template is a status row. Keep this keyboard valid.
                        return
                    payload = args[0] if args else None
                except (KeyError, ValueError, IndexError):
                    return Screen("Эта кнопка устарела. Открой последнее сообщение или /resume.", mode="stale")
            elif event in ("contact", "photo", "text", "invalid"):
                if view != "ask" and not (view == "admin" and state.get("target")):
                    return
            elif event not in ("open", "admin"):
                return
            # Reopen old sessions without consuming a contact, answer or stale
            # generation callback before the current policy has been accepted.
            if (view in ("ask", "review", "sections", "templates") and state.get("draft")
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
            was_preview = view in ("templates", "samples", "saved_preview")
            screen.close_preview = was_preview and screen.preview is None
            screen.replace_menu = callback and view in ("home", "saved") and screen.preview is not None
            if screen.preview is not None:
                screen.refresh = callback and was_preview
            else:
                screen.refresh = (
                    callback and not was_preview and not screen.remove_keyboard
                    and not screen.photo and not screen.files and len(screen.text) <= 3500
                    and view not in ("details", "admin") and state.get("view") != "details"
                )
            state["token"] = secrets.token_hex(8)
            state["actions"] = [action for row in screen.rows for _, action in row]
            screen.token = state["token"]
            store.save(state)
            return screen

    def transition(self, store, state, action, arg, username):
        draft = state.get("draft")
        state.pop("target", None)
        if action == "samples":
            state["view"] = "samples"
            return gallery(arg, None, saved=False)
        if action == "browse" and state.get("gallery_source"):
            return gallery(arg, state["gallery_source"], saved=draft is None)
        state.pop("gallery_source", None)
        consent = None
        if action == "consent":
            action, version, *options = arg
            arg = options[0] if options else None
            if version != POLICY["version"]:
                return consent_screen(state, action, arg)
            consent = {"version": version, "acceptedAt": int(time.time())}
        if action in ("open", "home", "library", "drafts", "new", "edit"):
            state.pop("copy_consent", None)
            store.park(state)
        if action in ("open", "home"):
            state.clear()
            state["view"] = "home"
            return home_screen(*store.overview())
        if action in ("library", "drafts"):
            state["view"] = action
            if action == "drafts":
                return list_screen(store.drafts(), drafts=True)
            return list_screen(store.library())
        if action in ("draft", "discard", "discard_confirm"):
            state["view"] = "draft"
            if action == "discard_confirm":
                store.take_draft(arg, discard=True)
                return self.transition(store, state, "drafts", None, username)
            if action == "discard":
                ui = Screen("Удалить этот черновик вместе с фотографией? Готовые файлы сохранятся.")
                ui.button("🗑 Да, удалить", "discard_confirm", arg)
                ui.button("↩️ Отмена", "draft", arg)
                return ui
            for key, entry, date in store.drafts():
                if key == arg:
                    return draft_screen(key, entry, date)
            return self.transition(store, state, "drafts", None, username)
        if action in ("new", "edit"):
            if action == "edit":
                drafts = store.drafts()
                for key, entry, _ in drafts:
                    if entry.get("original") == state["selected"]:
                        return self.transition(store, state, "draft", key, username)
                full = len(drafts) >= LIMIT
            else:
                full = store.draft_count() >= LIMIT
            if full or (action == "new" and store.count() >= LIMIT):
                state["view"] = "limit"
                if full:
                    ui = Screen("Сохранено пять черновиков. Освободи место для нового.")
                    ui.button("📝 Черновики", "drafts")
                else:
                    ui = Screen("Сохранено пять резюме. Удали одно, чтобы создать новое.")
                    ui.button("📂 Мои резюме", "library")
                ui.button("⬅️ Назад", "home")
                return ui
        if action in ("templates", "browse", "preview", "choose", "leave_gallery"):
            saved = draft is None
            if action == "leave_gallery" and saved:
                state["view"] = "saved"
                return saved_screen(*store.card(state["selected"]))
            if not saved and action in ("leave_gallery", "choose"):
                if action == "choose":
                    draft["data"]["_template"] = arg
                state["view"] = "review"
                return review_screen(draft["data"], compact=True)
            if saved:
                data, photo = store.get(state["selected"])
                previous = data.pop("_consent", {})
                if consent:
                    state["copy_consent"] = consent
                consent = state.get("copy_consent", previous)
                if not accepted(consent):
                    return consent_screen(state, "templates")
            else:
                data = draft["data"]
            state["view"] = "templates"
            state["gallery_source"] = template_id(data)
            key = template_id(data) if action == "templates" else arg
            if action == "preview":
                wait = self.previews.retry_after(store.owner)
                if wait:
                    return gallery(key, template_id(data), saved=saved, notice=f"Повтори предпросмотр через {wait} сек.")
                return personal_preview(key, data, photo if saved else store.photo(), store.settings()[0], saved)
            if action != "choose":
                return gallery(key, template_id(data), saved=saved)
            state.pop("gallery_source", None)
            if store.count() >= LIMIT or store.draft_count() >= LIMIT:
                state["view"] = "saved"
                ui = Screen("Для копии нужно место и в готовых резюме, и в черновиках. Лимит — пять каждого вида.")
                ui.button("📂 Мои резюме", "library")
                ui.button("📝 Черновики", "drafts")
                ui.button("⬅️ К резюме", "show", state["selected"])
                return ui
            draft = state["draft"] = start(store.settings()[0], data)
            draft["consent"] = consent
            state.pop("copy_consent", None)
            store.set_photo(photo)
            jump(draft, 9)
            state["view"] = "review"
            draft["data"]["_template"] = key
            action = "generate" if complete(draft["data"]) else "review"
        if action == "new":
            if not consent:
                return consent_screen(state, "new", arg)
            store.started()
            draft = state["draft"] = start(store.settings()[0])
            if arg in TEMPLATES:
                draft["data"]["_template"] = arg
            draft["consent"] = consent
        elif action in ("continue", "resume"):
            if action == "continue":
                draft = state["draft"] = store.take_draft(arg)
            if consent:
                draft["consent"] = consent
            if not accepted(draft.get("consent", {})):
                return consent_screen(state, "resume")
        elif action == "edit":
            data, photo = store.get(state["selected"])
            previous = data.pop("_consent", {})
            consent = consent or previous
            if not accepted(consent):
                return consent_screen(state, "edit")
            store.set_photo(photo)
            draft = state["draft"] = start(store.settings()[0], data, state["selected"])
            draft["consent"] = consent
        elif action in ("show", "files", "delete", "remove", "details", "saved_preview"):
            state.pop("copy_consent", None)
            if action == "show":
                state["selected"] = arg
            key = state["selected"]
            state["view"] = "saved"
            if action == "remove":
                store.remove(key)
                for draft_id, entry, _ in store.drafts():
                    if entry.get("original") == key:
                        store.take_draft(draft_id, discard=True)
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
            if action == "details":
                state["view"] = "details"
                data, photo = store.get(key)
                ui = Screen(review_text(data), photo=photo)
                ui.button("✏️ Редактировать резюме", "edit")
                ui.button("🗑 Удалить резюме", "delete")
                ui.button("⬅️ К резюме", "show", key)
                return ui
            data, updated = store.card(key)
            if action == "files":
                return ready(store.files(key), data)
            if action == "saved_preview":
                wait = self.previews.retry_after(store.owner)
                if wait:
                    return Screen(f"Повтори предпросмотр через {wait} сек.")
                try:
                    image, pages = first_page(store.saved_pdf(key))
                except (OSError, RuntimeError, ValueError, IndexError):
                    return Screen("Не удалось показать страницу. Скачай PDF из карточки резюме.")
                state["view"] = "saved_preview"
                label = f"Страница 1 из {pages}" if pages > 1 else "Нажми на изображение, чтобы увеличить."
                ui = Screen(f"📄 {data['role']}\n{label}", preview=image)
                ui.button("📥 Скачать PDF и Word", "files")
                ui.button("⬅️ К резюме", "show", key)
                return ui
            return saved_screen(data, updated)
        elif action == "sections":
            state["view"] = "sections"
            ui = Screen("✏️ Редактирование резюме\n\nВыбери раздел, который хочешь изменить.", mode="menu")
            ui.button("👤 Личные данные и контакты", "section", 0)
            labels = ("Должность", "Условия", "Опыт", "Образование", "Навыки", "Языки", "Проекты", "О себе")
            ui.options([(name, ("section", index)) for index, name in enumerate(labels, start=1)])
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
            config = store.settings()[0]
            try:
                files = render(data, photo, config.get("color", DEFAULT_COLOR), config.get("headings"))
            except Exception as exc:  # noqa: BLE001 - keep answers and never log personal data
                logging.getLogger(__name__).error("Resume generation failed (%s)", type(exc).__name__)
                ui = Screen("Не удалось собрать файлы. Ответы сохранены.")
                ui.button("🔄 Повторить попытку", "generate")
                ui.button("⬅️ Вернуться к проверке", "review")
                return ui
            answers = {**data, "_consent": draft["consent"]}
            published = store.publish(draft["original"], answers, photo, *files)
            store.set_photo(None)
            state.clear()
            state.update(view="saved", selected=published)
            return ready(files, answers)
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
            return review_screen(draft["data"], store.photo())
        state["view"] = "ask"
        return question(draft, store.settings()[0], username)


def review_text(data):
    return summary(data) + "\n🎨 Шаблон · " + TEMPLATES[template_id(data)].name


def review_screen(data, photo=None, *, compact=False):
    details = f"🎨 Шаблон · {TEMPLATES[template_id(data)].name}" if compact else review_text(data)
    ui = Screen("Этап 10 из 10 · Проверка\n\n" + details, photo=photo)
    if complete(data):
        ui.button("🎨 Изменить шаблон" if compact else "🎨 Выбрать шаблон", "templates")
        ui.button("📄 Сформировать резюме", "generate")
    elif not valid_education(data):
        ui.text += "\nПроверь уровень образования, курс и годы выпуска."
    else:
        ui.text += "\nУкажи фамилию и имя, должность, телефон и электронную почту."
    if compact:
        ui.button("📋 Посмотреть анкету", "review")
    ui.button("✏️ Редактировать раздел", "sections")
    ui.button("💾 Сохранить и выйти", "exit")
    return ui


def ready(files, data):
    name = TEMPLATES[template_id(data)].name
    ui = Screen(
        f"Резюме готово · {name}\n\nОтправляй работодателю PDF, а для правок используй Word.",
        files=files,
        filename=filename(data["name"]),
        mode="ready",
    )
    ui.options([("✏️ Изменить", ("edit",)), ("🎨 Шаблон", ("templates",))])
    ui.button("📂 Мои резюме", "library")
    ui.button("🏠 В главное меню", "exit")
    return ui

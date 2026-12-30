"""The private letter wizard. Only the encrypted session holds button arguments and drafts."""

from dataclasses import dataclass, field

from mirea_career.consultations.errors import Problem

STYLES = {"business": "Деловой", "natural": "Живой", "short": "Краткий"}
QUESTIONS = {
    "title": ("Должность", "Как называется вакансия? Например, «Стажёр-аналитик».", 2, 140),
    "company": ("Компания", "Как называется компания? Если не знаешь, пропусти этот шаг.", 0, 140),
    "description": ("Описание вакансии", "Пришли задачи и требования из вакансии. Достаточно ключевых пунктов.", 3, 6000),
    "education": ("Образование", "Где и на кого ты учишься или учился? Укажи направление и курс или год выпуска.", 2, 300),
    "skills": ("Навыки", "Что ты умеешь? Перечисли несколько навыков, например SQL, анализ данных, Excel.", 2, 500),
    "experience": ("Опыт", "Приведи пример по этой вакансии. Что ты сделал на работе, практике или в учебном проекте? Какой был результат?", 2, 1200),
    "text": ("Правка письма", "Скопируй письмо из предыдущего сообщения и пришли исправленный текст целиком.", 10, 1800),
}
FACTS = ("education", "skills", "experience")
VACANCY_FIELDS = ("title", "company", "description")
REVERT = ("↩️ Отменить замену", "continue")
PAGE = 5
HOME = ("⬅️ В раздел писем", "home")
BACK = ("⬅️ Назад", "review")
COPY_HINT = "Чтобы скопировать письмо целиком, зажми его текст или щёлкни правой кнопкой и выбери «Копировать»."
VACANCY_HINT = (
    "✍️ Своя вакансия\n\n"
    "Пришли только должность, и я спрошу остальное по шагам. "
    "Можно сразу одним сообщением, каждое поле с новой строки.\n\n"
    "1. Должность\n2. Компания или «—», если она неизвестна\n3. Задачи и требования\n\n"
    "Пример\nСтажёр-аналитик\nСтудия данных\nПисать запросы на SQL, собирать отчёты в Excel.\n\n"
    "Должность и компания — до 140 знаков каждая. Описание — до 6000 знаков, можно в несколько строк."
)


@dataclass
class Card:
    text: str
    rows: list = field(default_factory=list)
    policy: bool = False
    copyable: bool = False
    editor: str = ""
    neutral: bool = False  # No personal data; can reuse a shareable preview bubble.

    def row(self, *buttons):
        self.rows.append(buttons)


def short(text, limit=58):
    value = " ".join(text.split())
    return value if len(value) <= limit else value[:limit - 1].rstrip() + "…"


def position(data):
    return " · ".join(filter(None, (data["title"], data.get("company"))))


def field_value(name, text):
    label, _, lower, upper = QUESTIONS[name]
    text = text.strip()
    if name == "company" and text in ("—", "–", "-"):
        return ""
    if name in ("title", "company") and "\n" in text:
        raise Problem(422, f"Поле «{label}» должно занимать одну строку.")
    if not text or not lower <= len(text) <= upper or any(
        not c.isprintable() and c not in "\n\t\u00a0\u202f\u200d" for c in text
    ):
        raise Problem(422, f"Проверь поле «{label}». Пришли текст от {max(1, lower)} до {upper} знаков.")
    return text


def parse_vacancy(text):
    parts = text.split("\n", 2)
    if len(parts) < 3 or not parts[2].strip():
        raise Problem(422, "Пришли должность, компанию или «—» и описание с отдельных строк. "
                           "Для пошагового ввода отправь только должность.")
    title = field_value("title", parts[0])
    company = field_value("company", parts[1]) if parts[1].strip() else ""
    return title, company, field_value("description", parts[2])


def listing(title, items, page, action, select):
    page = min(page, max(0, (len(items) - 1) // PAGE))
    card = Card(title)
    for item in items[page * PAGE:(page + 1) * PAGE]:
        label = short(position(item), 43)
        date = item.get("updated") or item.get("date")
        card.row((f"{label} · {date}" if date else label, select, item["id"]))
    arrows = []
    if page:
        arrows.append(("← Назад", action, page - 1))
    if (page + 1) * PAGE < len(items):
        arrows.append(("Ещё →", action, page + 1))
    if arrows:
        card.row(*arrows)
    return card


class LetterDialog:
    def __init__(self, letters, user, state):
        self.letters = letters
        self.user = user
        self.state = state
        self.draft = state.setdefault("draft", {})
        # Drop obsolete form fields without rewriting any existing letter text.
        for revision in ("output", "previous"):
            (state.get(revision) or {}).get("inputs", {}).pop("motivation", None)
        self.draft.pop("motivation", None)
        # A session started before form snapshots may still be open for an hour.
        output = state.get("output")
        if (output and not output.get("id") and "inputs" not in output and state.get("reviewed")
                and all(self.draft.get(key) == output.get(key) for key in ("title", "company", "style"))
                and all(key in self.draft for key in (*VACANCY_FIELDS, *FACTS, "noExperience"))):
            output["inputs"] = self.draft.copy()

    async def call(self, action, **values):
        return await self.letters.handle(self.user, {"action": action, **values})

    def home(self):
        self.state.pop("allowed_ai", None)
        card = Card(
            "✉️ Сопроводительное письмо\n\n"
            "Выбери вакансию. Подставлю данные из профиля и спрошу, чего не хватает. Можно выбрать готовое резюме. "
            "Письмо отправишь работодателю самостоятельно."
        )
        if self.state.get("changed") or self.draft:
            source = self.state["output"] if self.state.get("changed") else self.draft
            stage = "Текст готов" if self.state.get("changed") else (
                "Проверка данных" if self.state.get("reviewed") else
                "Обо мне" if "description" in source else "Вакансия"
            )
            card.text += f"\n\n📝 Черновик · {stage}\n{short(position(source), 84)}"
            card.text += "\nДоступен час после последнего действия."
            if self.state.pop("generation_failed", False):
                card.text += "\n\nНе удалось создать новый вариант. Открой черновик, чтобы попробовать ещё раз."
            card.row(("▶️ Открыть черновик" if self.state.get("changed") else "▶️ Продолжить заполнение", "continue"))
        card.row(("✍️ Новое письмо", "new"))
        card.row(("📂 Мои письма", "library"))
        card.row(("⬅️ В главное меню", "exit"))
        return card

    def sources(self):
        card = Card("💼 Вакансия\n\nДля какой вакансии готовим письмо?")
        if self.state.get("reviewed"):
            card.text = f"💼 Вакансия\n\n{position(self.draft)}\n\n{short(self.draft['description'], 2800)}"
        if self.state.get("reviewed") and not self.draft.get("vacancyId"):
            card.row(("Должность", "fact", "title"), ("Компания", "fact", "company"))
            card.row(("✏️ Изменить описание", "fact", "description"))
        card.row(("🎓 Вакансии Центра карьеры", "jobs"))
        card.row(("✍️ Ввести вручную", "manual"))
        if self.state.get("reviewed"):
            card.row(BACK, HOME)
        else:
            card.row(HOME)
        return card

    def use_background(self, data, resume=None, resume_id=None):
        details = data.get("profile", {})
        defaults = {**details, "education": data.get("education") or details.get("education", "")}
        for key in FACTS:
            value = (resume or {}).get(key, "")
            self.draft[key] = value if len(value) >= 2 else defaults.get(key, "")
        self.draft["noExperience"] = not self.draft["experience"] and bool(details.get("noExperience"))
        self.draft["resumeId"] = resume_id
        self.draft["fromProfile"] = bool(defaults["education"] or defaults.get("skills")
                                         or defaults.get("experience") or defaults.get("noExperience"))
        self.state.pop("reviewed", None)

    async def resumes(self, page=0, *, auto=False):
        data = await self.letters.section(self.user, "resumes")
        items = data["resumes"]
        self.state["hasResumes"] = bool(items)
        details = data.get("profile", {})
        profile = data.get("education") or details.get("noExperience") or any(details.get(key) for key in FACTS)
        if auto and profile:
            self.use_background(data)
            return await self.fill()
        hint = "Выбери источник данных. Правки останутся только в этом письме."
        if items and profile:
            hint += " Пропуски в резюме дополню из профиля."
        elif not items and not profile:
            hint = "Ответь на три вопроса об учёбе, навыках и опыте. Ответы останутся только в этом письме."
        card = listing(f"📄 Обо мне\n\n{position(self.draft)}\n\n{hint}", items, page, "resumes", "resume")
        card.row(("👤 Мой профиль" if profile else "📝 Короткая анкета", "survey"))
        if self.state.get("reviewed"):
            card.row(BACK)
        elif self.draft.get("vacancyId"):
            card.row(("⬅️ К списку вакансий", "jobs", self.state.get("jobs_page", 0)))
        else:
            card.row(("⬅️ К вакансии", "sources"))
        return card

    @property
    def vacancy(self):
        # A replacement is tentative until the last vacancy field is accepted.
        return self.state.get("pending_vacancy", self.draft)

    def select_vacancy(self, vacancy):
        """Only commit complete replacements."""
        keys = (*VACANCY_FIELDS, "vacancyId", "vacancyVersion")
        for key in keys:
            if key in vacancy:
                self.draft[key] = vacancy[key]
            else:
                self.draft.pop(key, None)

    def ask(self, field_name, target):
        self.state["question"] = [field_name, target]
        label, prompt, minimum, limit = QUESTIONS[field_name]
        text = f"✍️ {label}\n\n{prompt}\nДо {limit} знаков."
        if field_name == "title" and target == "fill":
            text = VACANCY_HINT
        current = self.vacancy if field_name in VACANCY_FIELDS else self.draft
        if field_name != "text" and current.get(field_name):
            text += "\n\nСейчас\n" + short(current[field_name], 1200)
        if field_name in FACTS:
            text += "\n\nИзменения останутся только в этом письме."
        card = Card(text)
        if not minimum:
            card.row(("🧹 Очистить" if current.get(field_name) else "⏭ Пропустить", "skip", [field_name, target]))
        if field_name == "experience":
            card.row(("⏭ Опыта пока нет", "skip", [field_name, target]))
        if field_name == "text":
            card.row(("⬅️ К письму", "preview"))
        elif target == "review":
            card.row(BACK)
        elif field_name in ("company", "description"):
            prior = "title" if field_name == "company" else "company"
            card.row(("⬅️ Назад", "previous", prior))
        elif field_name in FACTS and self.state.get("hasResumes", True):
            card.row(("⬅️ К выбору резюме", "resumes"))
        elif field_name in FACTS and self.draft.get("vacancyId"):
            card.row(("⬅️ К списку вакансий", "jobs", self.state.get("jobs_page", 0)))
        else:
            card.row(("⬅️ К вакансии", "sources"))
        if "pending_vacancy" in self.state:
            card.row(REVERT)
        elif self.state.get("changed") and target == "fill":
            card.row(("↩️ Вернуться к черновику", "preview"))
        return card

    async def answer(self, text):
        name, target = self.state["question"]
        if name == "motivation":  # An old prompt can still be open during deployment.
            return await self.act("fill")
        text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if name == "title" and target == "fill" and "\n" in text:
            title, company, text = parse_vacancy(text)
            self.vacancy.update(title=title, company=company)
            name = "description"
        upper = QUESTIONS[name][3]
        if target == "append":
            remaining = upper - len(self.vacancy[name])
            if not text or len(text) > remaining:
                raise Problem(422, f"Осталось {remaining} знаков. Сократи продолжение или нажми «Готово».")
            text = self.vacancy[name] + ("\n" if len(text) < remaining else "") + text
        text = field_value(name, text)
        # Telegram splits a long pasted vacancy into consecutive messages.
        if name == "description" and target != "append" and 3000 <= len(text) < upper:
            if target == "review":
                self.state["pending_vacancy"] = {key: self.draft[key] for key in ("title", "company")}
            self.vacancy[name] = text
            self.state["question"] = [name, "append"]
            card = Card(
                f"📄 Описание вакансии\n\nПринято {len(text)} знаков из {upper}. "
                "Пришли продолжение одним сообщением или нажми «Готово»."
            )
            card.row(("✅ Готово", "fill"))
            if "pending_vacancy" in self.state:
                card.row(REVERT)
            return card
        return await self.accept(name, "fill" if target == "append" else target, text)

    async def accept(self, name, target, text):
        if name == "text":
            output = self.state["output"]
            if output["text"] != text:
                output.update(text=text, edited=True)
            self.state["changed"] = True
        elif name in VACANCY_FIELDS:
            if target == "review":
                self.select_vacancy({**self.draft, name: text})
                return await self.act("fill")
            self.vacancy[name] = text
        else:
            self.draft[name] = text
            if name == "experience":
                self.draft["noExperience"] = not text
        return await self.act(target)

    async def fill(self):
        for name in VACANCY_FIELDS:
            if name not in self.vacancy:
                return self.ask(name, "fill")
        if "pending_vacancy" in self.state:
            self.select_vacancy(self.state.pop("pending_vacancy"))
        if "skills" not in self.draft:
            return await self.resumes(auto=True)
        for name in FACTS:
            if name == "experience" and self.draft.get("noExperience"):
                continue
            if name not in self.draft or len(self.draft[name]) < QUESTIONS[name][2]:
                return self.ask(name, "fill")
        return self.review()

    def review(self):
        self.state["reviewed"] = True
        draft = self.draft
        style = draft.setdefault("style", "business")
        source = "Резюме" if draft.get("resumeId") else "Мой профиль" if draft.get("fromProfile") else "Анкета"
        card = Card(
            f"📋 Проверь данные · {source}\n\n💼 {short(position(draft), 86)}\n"
            f"🎓 Учёба · {short(draft['education'], 52)}\n"
            f"🛠 Навыки · {short(draft['skills'], 56)}\n"
            f"💬 Опыт · {short(draft['experience'], 64) or 'Пока нет'}\n\n"
            f"Стиль письма · {STYLES[style]}\n"
            "Перед отправкой проверь факты и добавь подпись. Если просят портфолио, приложи ссылку."
        )
        card.row(*((("✓ " if style == key else "") + label, "style", key) for key, label in STYLES.items()))
        card.row(("💼 Вакансия", "sources"), ("👤 Обо мне", "facts"))
        if self.state.get("hasResumes", True) and (draft.get("resumeId") or draft.get("fromProfile")):
            card.row(("📄 Сменить источник данных", "resumes"))
        if self.letters.ai_info():
            card.row(("✨ Составить с ИИ", "cloud"))
        card.row(("⚡ Составить без ИИ", "generate"))
        if self.state.get("changed"):
            card.row(("↩️ Вернуться к черновику", "preview"))
        card.row(HOME)
        return card

    def preview(self):
        output = self.state["output"]
        if inputs := output.get("inputs"):
            # Editing a form must never mutate either revision's original answers.
            self.state["draft"] = self.draft = inputs.copy()
            self.state["reviewed"] = True
            self.state.pop("pending_vacancy", None)
        card = Card(output["text"], copyable=True)
        if self.state.get("changed"):
            card.row(("💾 Сохранить", "confirm_save"), ("✏️ Изменить", "edit"))
        else:
            card.row(("✏️ Изменить текст", "edit"))
        if output.get("id"):
            if not self.state.get("changed"):
                card.editor = output["id"]
                card.row(("🗑 Удалить", "confirm_delete"))
            else:
                card.row(("Отменить правки", "open", output["id"]))
        else:
            if not output.get("inputs"):
                # Legacy text without a matching form is still editable and saveable.
                card.row(("✍️ Новое письмо", "new"))
            else:
                card.row(("🔄 Другой вариант", "another"), ("📋 К данным", "review"))
            if self.state.get("previous"):
                card.row(("↔️ Вернуть предыдущий вариант", "swap"))
        card.row(HOME)
        return card

    @property
    def previous_edited(self):
        # Older encrypted sessions have no edit flag. Protect them as a precaution.
        previous = self.state.get("previous")
        return bool(previous and previous.get("edited", True))

    def cloud_confirmation(self, another, error=None):
        ai = self.letters.ai_info()
        self.state.pop("allowed_ai", None)
        if error and error.status in (404, 410):
            heading = "Вакансия изменилась" if error.status == 410 else "Вакансия больше недоступна"
            card = Card(f"💼 {heading}\n\nВыбери вакансию заново. Твои ответы об опыте и навыках сохранятся.")
            card.row(("💼 Выбрать вакансию", "sources"))
            if self.state.get("changed"):
                card.row(("↩️ Вернуться к черновику", "preview"))
            card.row(HOME)
            return card
        previous = another and self.state.get("output")
        title = "🔄 Другой вариант" if previous else "✨ Письмо с ИИ"
        card = Card(title, neutral=True)
        if error:
            card.text += f"\n\n{error}"
        if self.previous_edited:
            card.text += "\n\n⚠️ Предыдущий вариант с твоими правками удалится. Текущий текст можно будет вернуть."
        elif previous:
            card.text += "\n\nТекущий текст можно вернуть."
        if ai and (error is None or error.status in (409, 503)):
            self.state["allowed_ai"] = ai["id"]
            card.text += (
                f"\n\n{ai['name']} · {ai['host']}\n"
                "Передадим только темы и задачи вакансии, совпавшие навыки из анкеты, стиль и акцент письма. "
                "Все пункты из справочника. Тексты анкеты и вакансии не отправим.\n\n"
                "Разрешаешь передать эти данные для одного запроса?"
            )
            label = "✨ Да, повторить с ИИ" if error else "✨ Да, составить с ИИ"
            card.row((label, "generate_cloud", another))
        if error is None or error.status in (409, 429, 503):
            card.row(("⚡ Сразу без ИИ", "replace_local" if self.previous_edited else "generate", another))
        if previous:
            card.row(("⬅️ Вернуться к письму", "preview"))
            if error and error.status not in (409, 429, 503):
                card.row(("📋 К данным", "review"))
        else:
            card.row(("⬅️ К данным", "review"))
        return card

    async def generate(self, cloud=False, another=False):
        draft = self.draft
        variant = (draft.get("variant", 0) + int(another)) % 4
        if draft.get("vacancyId"):
            vacancy = {"vacancyId": draft["vacancyId"], "vacancyVersion": draft.get("vacancyVersion")}
        else:
            vacancy = {key: draft[key] for key in VACANCY_FIELDS}
        output = await self.call(
            "generate", consent=True, **vacancy, **{key: draft[key] for key in FACTS},
            noExperience=draft["noExperience"], style=draft["style"], variant=variant, cloud=cloud,
            aiId=self.state.pop("allowed_ai", None) if cloud else None,
            aiContext="matches-v1" if cloud else None,
        )
        # Save only one revision and only after a successful response.
        if self.state.get("changed") and not self.state["output"].get("id"):
            self.state["previous"] = self.state["output"]
        else:
            self.state.pop("previous", None)
        draft["variant"] = variant
        # Only the encrypted, short-lived chat session keeps the answers. Saving a
        # letter still sends just its text, job title, company and style.
        self.state.update(output={**output, "inputs": draft.copy(), "edited": False}, changed=True)
        return self.preview()

    async def library(self, page=0, notice=""):
        items = (await self.letters.section(self.user, "letters"))["letters"]
        title = f"📂 Мои письма · {len(items)} из 20\n\n{notice}"
        title += "Выбери письмо, чтобы открыть или изменить его.\n\n" + COPY_HINT if items else "Здесь появятся сохранённые письма."
        card = listing(title, items, page, "library", "select")
        card.row(HOME)
        return card

    async def documents(self, action, arg):
        state = self.state
        if action == "library":
            return await self.library(arg or 0)
        if action == "select" and (state.get("changed") or self.draft):
            card = Card("Открыть сохранённое письмо?\n\nТекущий черновик будет заменён. Сохранённые письма останутся в папке.")
            card.row(("Открыть", "open", arg))
            card.row(("⬅️ К черновику", "continue"))
            return card
        if action in ("select", "open"):
            output = await self.call("open", id=arg)
            self.state.pop("previous", None)
            self.draft.clear()
            state.pop("reviewed", None)
            state.update(output=output, changed=False)
            return self.preview()
        if action == "preview":
            return self.preview()
        if action == "edit":
            return self.ask("text", "preview")
        output = state["output"]
        if action == "confirm_save":
            note = "Правки заменят сохранённый текст." if output.get("id") else "Письмо появится в папке «Мои письма»."
            card = Card(
                f"💾 Сохранение письма\n\n{position(output)}\n\n{note} "
                "Текст хранится в зашифрованном виде до удаления. Можно сохранить до 20 писем.",
                policy=True,
            )
            if self.previous_edited:
                card.text += "\n\n⚠️ Сохранится только текущий текст. Предыдущий вариант с твоими правками удалится."
            card.row(("💾 Сохранить", "save"))
        elif action == "save":
            values = {k: output[k] for k in ("title", "company", "style", "text", "id", "version") if k in output}
            result = await self.call("save", **values, consent=True)
            self.state.pop("previous", None)
            self.draft.clear()
            state.pop("reviewed", None)
            state.update(output=result, changed=False)
            card = Card("✅ Письмо сохранено\n\n" + position(result) + "\n\n" + COPY_HINT, editor=result["id"])
            card.row(("📄 Открыть текст", "preview"))
            card.row(("📂 Мои письма", "library"))
            card.row(HOME)
            return card
        elif action == "confirm_delete":
            card = Card(
                "🗑 Удалить письмо?\n\n" + position(output) +
                "\n\nВосстановить письмо не получится. Сообщения в чате останутся."
            )
            card.row(("🗑 Да, удалить", "delete"))
        elif action == "delete":
            await self.call("delete", id=output["id"], version=output["version"])
            state.pop("output", None)
            return await self.library(notice="Письмо удалено.\n\n")
        else:
            raise Problem(409, "Открой письма заново через /letters.")
        card.row(("⬅️ К письму", "preview"))
        return card

    async def act(self, action, arg=None):
        state, draft = self.state, self.draft
        state.pop("question", None)
        if action != "generate_cloud":
            state.pop("allowed_ai", None)
        if action in ("home", "sources", "continue", "begin", "job"):
            state.pop("pending_vacancy", None)
        if action == "home":
            return self.home()
        if action == "continue":
            if state.get("changed"):
                return self.preview()
            return await self.fill()
        if action == "new":
            card = Card(
                "🔐 Обработка персональных данных\n\n"
                "Для письма возьмём учёбу, навыки и опыт из профиля или выбранного резюме. Недостающие сведения можно дописать. "
                "Черновик хранится час после последнего действия. Не присылай паспортные данные и контакты.\n\n"
                "Даёшь согласие на обработку персональных данных для подготовки письма?"
                + ("\n\nНовая анкета заменит несохранённый черновик." if state.get("changed") or draft else ""),
                policy=True,
            )
            card.row(("✅ Даю согласие", "begin"))
            card.row(HOME)
            return card
        if action == "begin":
            draft.clear()
            for key in ("output", "previous", "changed", "reviewed"):
                state.pop(key, None)
            return self.sources()
        if action == "sources":
            return self.sources()
        if action == "jobs":
            items = await self.letters.vacancies(self.user)
            state["jobs_page"] = arg or 0
            hint = "Выбери вакансию." if items else "Активных вакансий пока нет."
            card = listing(f"🎓 Вакансии Центра карьеры\n\n{hint}", items, arg or 0, "jobs", "job")
            card.row(("✍️ Ввести вручную", "manual"))
            card.row(("⬅️ Назад", "sources"))
            return card
        if action == "job":
            items = await self.letters.vacancies(self.user)
            job = next((item for item in items if item["id"] == arg), None)
            if not job:
                raise Problem(404, "Вакансия больше недоступна. Выбери другую.")
            self.select_vacancy({
                "vacancyId": arg, "vacancyVersion": job.get("version"),
                **{key: job[key] for key in VACANCY_FIELDS},
            })
            return await self.fill()
        if action == "manual":
            if "title" in draft:
                state["pending_vacancy"] = {}
            return self.ask("title", "fill")
        if action == "previous":
            return self.ask(arg, "fill")
        if action == "resumes":
            return await self.resumes(arg or 0)
        if action in ("resume", "survey"):
            # Returning to the same source must not re-import blank profile fields
            # over the student's own answers, including a partial questionnaire.
            if "skills" in draft and draft.get("resumeId") == arg:
                return await self.fill()
            data = await self.letters.section(self.user, "profile")
            resume = await self.call("resume", id=arg) if action == "resume" else None
            self.use_background(data, resume, arg)
            return await self.fill()
        if action == "fill":
            return await self.fill()
        if (action == "fact" and arg == "motivation") or (action == "skip" and arg[0] == "motivation"):
            return await self.fill()
        if action == "skip":
            return await self.accept(*arg, "")
        if action == "facts":
            facts = [f"{QUESTIONS[key][0]}\n{draft[key] or ('Опыта пока нет' if key == 'experience' else 'Не указана')}"
                     for key in FACTS]
            card = Card("👤 Обо мне\n\n" + "\n\n".join(facts) + "\n\nВыбери поле, чтобы изменить его.")
            for key in FACTS:
                card.row((QUESTIONS[key][0], "fact", key))
            if self.state.get("hasResumes", True):
                card.row(("📄 Выбрать другое резюме", "resumes"))
            card.row(BACK)
            return card
        if action == "fact":
            card = self.ask(arg, "review")
            if arg == "education":
                data = await self.letters.section(self.user, "profile")
                old = data.get("profile", {}).get("education")
                if old and old != draft["education"]:
                    card.text += "\n\nПрежняя запись\n" + old
                    card.row(("📚 Использовать прежнюю запись", "education_saved"))
            return card
        if action == "education_saved":
            data = await self.letters.section(self.user, "profile")
            if old := data.get("profile", {}).get("education"):
                draft["education"] = old
            return self.review()
        if action == "style":
            draft["style"] = arg
            return self.review()
        if action == "review":
            return self.review()
        if action == "swap" and state.get("previous"):
            state["previous"], state["output"] = state["output"], state["previous"]
            return self.preview()
        if action == "cloud" or (action == "another" and self.letters.ai_info()):
            return self.cloud_confirmation(action == "another")
        if action == "generate_cloud":
            try:
                return await self.generate(cloud=True, another=bool(arg))
            except Problem as exc:
                return self.cloud_confirmation(bool(arg), exc)
        if action in ("generate", "another", "replace_local"):
            another = action == "another" or bool(arg)
            if action != "replace_local" and self.previous_edited:
                card = Card(
                    "⚠️ Составить новое письмо?\n\nПредыдущий вариант с твоими правками удалится. "
                    "Текущий текст можно будет вернуть."
                )
                card.row(("⚡ Заменить предыдущий вариант", "replace_local", another))
                card.row(("⬅️ Отмена", "preview" if another else "review"))
                return card
            try:
                return await self.generate(another=another)
            except Problem as exc:
                return self.cloud_confirmation(another, exc)
        return await self.documents(action, arg)

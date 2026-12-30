"""Local cover letters. The vacancy ranks evidence but never supplies candidate facts."""
import re

from .context import job_requirements, stated_skills
from .tasks import activities, task_for

_WORD = re.compile(r"\.?[\w]+(?:\.[\w]+)*(?:\+\+|#)?")
_END = re.compile(r"(?<=[а-я]{4})(?:иями|ами|ого|ему|ями|ыми|ая|ые|ой|ов|ей|ом|ам|ах|ия|ие|ию|ий|ии|а|и|ы|е|у|я)$")
_COMMON = {"для", "или", "это", "как", "наш", "ваш", "есть", "опыт", "навык", "знан", "работ", "проект",
           "учебн", "команд", "стажер", "стажировк", "компан", "задач", "умени", "различн"}
_EMPTY = re.compile(r"(?:(?:пока |ещё |еще )?(?:нет|без)(?: опыта| проектов)?|опыта (?:пока )?нет|не указано)", re.IGNORECASE)
_SHORT_WORDS = {"c", "c#", "go", "bi", "1c", "js", "hr", "ux", "ui", "r", "qa", "ai", "ml"}


def _terms(text: str) -> set[str]:
    # Match common Russian case endings, but keep C, C++, C#, SQL and NoSQL distinct.
    text = text.casefold().replace("ё", "е").replace("с++", "c++").replace("с#", "c#").replace("1с", "1c")
    words = _WORD.findall(text)
    return {_END.sub("", word) for word in words if len(word) >= 3 or word in _SHORT_WORDS} - _COMMON


def _clean(text: str) -> str:
    text = " ".join(text.split()).strip(" \t•—–-;,")
    text = re.sub(r"^\d{1,2}[.)]\s+", "", text).rstrip(".")
    return "" if _EMPTY.fullmatch(text) else text


def _sentence(text: str) -> str:
    text = _clean(text)
    if not text:
        return ""
    return text[:1].upper() + text[1:] + ("" if text.endswith(("!", "?", "…")) else ".")


def _quote(text: str) -> str:
    text = text.strip()
    if text.startswith(("«", "„", '"')) and text.endswith(("»", "“", '"')):
        text = text[1:-1]
    return "«" + text.replace("«", "„").replace("»", "“") + "»"


def _education(value: str) -> str:
    if not value:
        return ""
    parts = [p.strip() for p in value.split(",")]
    if len(parts) == 3 and (course := re.fullmatch(r"([1-6])(?:-й)? курс", parts[2], re.IGNORECASE)):
        return f"Учусь на {course[1]}-м курсе по направлению {_quote(parts[1])} ({parts[0]})."
    if len(parts) == 3 and parts[2].casefold() == "выпускник":
        return f"Моё образование — {parts[0]}, направление {_quote(parts[1])}."
    if re.fullmatch(r"[А-ЯЁA-Z][А-ЯЁA-Z .-]+", value):
        return _sentence("Место учёбы — " + value)
    if re.match(r"^(?:студент(?:ка)?|выпускни[кц]а?|бакалавр|магистрант(?:ка)?)\b", value, re.IGNORECASE):
        return _sentence("Я " + value[:1].lower() + value[1:])
    if re.match(r"^(?:я|учусь|изучаю|обучаюсь|получаю|закончил[а]?|окончил[а]?|заканчиваю|оканчиваю)\b", value, re.IGNORECASE):
        return _sentence(value)
    return _sentence("Моё образование — " + value)


def _example(line: str) -> str:
    heading, sep, body = line.partition(" — ")
    if not sep or not body:
        return _sentence(line)
    project = re.fullmatch(r"(?:(?:учебный|командный|личный|курсовой|дипломный) )?проект\s*:?\s+(.+)", heading, re.IGNORECASE)
    if project:
        prefix = "В проекте " + _quote(project[1])
    elif (len(heading) <= 90 and not re.search(r"[.!?]", heading)
          and re.search(r"\b(?:стаж[её]р|ассистент|аналитик|специалист|координатор|разработчик|инженер|"
                        r"консультант|дизайнер|менеджер|лаборант|техник|редактор|тестировщик)\b", heading, re.I)):
        prefix = "На позиции " + _quote(heading)
    else:
        return _sentence(line)
    # Preserve the author's own wording and grammatical gender in the evidence.
    if re.match(r"^[А-Яа-яЁё][а-яё]+(?:ла?|аю|яю|ую|юсь)\b", body):
        return _sentence(f"{prefix} я {body[0].lower()}{body[1:]}")
    if re.match(r"^я\s", body, re.IGNORECASE):
        return _sentence(prefix + " я " + body[2:])
    return _sentence(line)


def _first(text: str, limit: int) -> str:
    """Keep complete sentences only. Do not truncate a result or its numbers."""
    if len(text) <= limit:
        return text
    stops = list(re.finditer(r"[.!?](?=\s+[А-ЯЁA-Z])", text[:limit]))
    return text[:stops[-1].end()] if stops else ""


def _evidence(facts: dict, short: bool, variant: int) -> tuple[str, str]:
    title = _terms(facts["title"])
    description = job_requirements(facts["description"])
    vacancy = title | _terms(description)
    # Match the candidate's own tools to common wording in job descriptions.
    if re.search(r"\bсводн\w* таблиц", description, re.I):
        vacancy.add("excel")
    if re.search(r"\b(?:front[ -]?end|фронт[еэ]нд|в[её]рстк)", facts["title"], re.I):
        vacancy.update({"html", "css", "верстк", "интерфейс", "фильтр", "компонент"})

    duties = activities(facts["title"] + " " + description)

    def relevance(value: str) -> int:
        terms = _terms(value)
        # Prefer multiple specific matches over counting the same tool both
        # as a keyword and as an activity (e.g. "дашборд" for an unrelated product).
        weight = 3 * len(title & terms) + 2 * len(vacancy & terms)
        return weight + len(duties & activities(value))

    examples = [_example(line) for part in facts["experience"].splitlines() if (line := _clean(part))]
    examples = [text for value in examples if (text := _first(value, 245 if short else 660))]
    # One relevant result is more useful than repeating the entire CV.
    ranked = [(relevance(x), bool(re.search(r"\d", x)), x) for x in examples]
    best = max((row[:2] for row in ranked), default=None)
    tied = [row[2] for row in ranked if row[:2] == best]
    example = tied[variant % len(tied)] if tied else ""
    used = _terms(example)
    skills = []
    for raw in re.split(r"[,;]+", stated_skills(facts["skills"])):
        skill = _clean(raw)
        if not skill or len(skill) > 105 or skill.casefold() in {s.casefold() for s in skills}:
            continue
        words = _terms(skill)
        # "Проведение интервью" and "провела 18 интервью" describe the same skill.
        substantive = words - {"проведен", "веден", "подготовк", "составлен", "создан", "разработк"}
        if words and (substantive or words) <= used:
            continue
        if re.match(r"^[А-ЯЁ][а-яё]", skill):
            skill = skill[:1].lower() + skill[1:]
        skills.append(skill)
    skills.sort(key=relevance, reverse=True)
    relevant = [s for s in skills if relevance(s)]
    if relevant and not relevance(example):
        example = ""
    if example and relevance(example):
        # Complement a result only with explicitly requested tools not already mentioned.
        selected = [s for s in relevant if _terms(s) & vacancy
                    and re.fullmatch(r"[A-Za-z0-9.+#/-]+(?: [A-Za-z0-9.+#/-]+)?", s)][:2]
    else:
        selected = (relevant or skills)[:2 if short else 3]
    if not selected:
        return example, ""
    listing = ", ".join(selected[:-1]) + " и " + selected[-1] if len(selected) > 1 else selected[0]
    if re.match(r"^(?:я|умею|знаю|владею|работаю|использую|пишу)\b", listing, re.IGNORECASE):
        return example, _sentence(listing)
    if all(re.fullmatch(r"[A-Za-z0-9.+#/-]+(?: [A-Za-z0-9.+#/-]+)?", s) for s in selected):
        lead = ("Использую ", "Работаю с ", "Знаю ", "Умею работать с ")[variant]
    else:
        lead = ("Среди моих навыков — ", "В числе моих навыков — ")[variant % 2]
    return example, _sentence(lead + listing)


def evidence(facts: dict, style: str, variant: int, *, paragraph: str = "") -> str:
    """Return a self-contained paragraph for either a local or a hosted draft."""
    variant %= 4
    short = style == "short"
    example, skills = _evidence(facts, short, variant)
    education = _education(_clean(facts["education"]))
    if short:
        return example or skills or education
    # Do not repeat a standalone tool list if the example and the model
    # paragraph already cover those skills.
    if example and skills and paragraph:
        tools = _terms(skills) - {"использую", "работаю", "знаю", "умею", "работать"}
        if tools and tools <= _terms(paragraph):
            skills = ""
    pieces = {"experience": example, "skills": skills, "education": education}
    order = (
        ("education", "experience", "skills"),
        ("skills", "experience", "education"),
        ("experience", "education", "skills"),
        ("education", "skills", "experience"),
    )[variant]
    # Keep the strongest example when space is limited. Do not cut words mid-sentence.
    remaining = 920
    chosen = {}
    for key, value in pieces.items():
        if value and value not in chosen.values() and len(value) <= remaining:
            chosen[key] = value
            remaining -= len(value) + 1
    return " ".join(chosen[key] for key in order if key in chosen)


def role_name(facts: dict) -> str:
    title = _clean(facts["title"])
    company = _clean(facts.get("company", ""))
    role = _quote(title)
    if company and not re.search(r"(?<!\w)" + re.escape(company) + r"(?!\w)", title, re.I):
        legal = re.match(r"^(?:ООО|АО|ПАО|ИП|АНО|ФГУП)\s", company)
        role += " в " + (company if legal else "компании " + _quote(company))
    return role


# These are intentions for the role, never claims about the employer or past results.
_PURPOSES = {
    "описывать бизнес-процессы": "находить лишние шаги и предлагать способы упростить работу",
    "писать SQL-запросы": "проверять гипотезы на данных",
    "собирать дашборды": "помогать команде замечать изменения в ключевых показателях",
    "писать автотесты": "выявлять ошибки до выпуска новой версии",
    "создавать прототипы": "проверять идеи до начала разработки",
    "консультировать клиентов": "помогать им выбирать подходящее решение",
    "собирать требования": "переводить запросы пользователей в понятные задачи для разработчиков",
    "проводить лабораторные исследования": "разобраться, как условия эксперимента влияют на результат",
    "адаптировать страницы под разные экраны": "сайтом было удобно пользоваться и с телефона",
    "организовывать мероприятия": "получить опыт работы с участниками на всех этапах подготовки",
}


def compose(facts: dict, style: str, variant: int, *, paragraph: str = "") -> str:
    """Frame one vacancy-specific interest and the applicant's own evidence as a short reply."""
    variant %= 4
    title = _clean(facts["title"])
    role = role_name(facts)
    short = style == "short"
    greeting = ("Здравствуйте!", "Добрый день!")[(variant + int(style == "natural")) % 2]
    lead = ("Откликаюсь на вакансию ", "Пишу по поводу вакансии ",
            "Хочу откликнуться на позицию ", "Меня заинтересовала вакансия ")
    if style == "natural":
        lead = ("Пишу вам о вакансии ", "Меня заинтересовала позиция ",
                "Откликаюсь на вакансию ", "Пишу по поводу позиции ")
    elif short:
        lead = ("Пишу по поводу вакансии ", "Откликаюсь на позицию ",
                "Меня заинтересовала вакансия ", "Хочу откликнуться на вакансию ")
    if re.match(r"^стажировк", title, re.IGNORECASE):
        lead = ("Откликаюсь на программу ", "Подаю заявку на программу ",
                "Меня заинтересовала программа ", "Пишу по поводу программы ")
    opening = lead[variant] + role + "."
    body = evidence(facts, style, variant, paragraph=paragraph)
    if not paragraph:
        task = task_for(facts, variant)
        if task:
            lead_in = ("Мне особенно интересно ", "Хочу ", "В этой роли мне интересно ",
                       "В вашей команде хочу ")[variant]
            purpose = _PURPOSES.get(task) if not short else None
            paragraph = lead_in + task + (", чтобы " + purpose if purpose else "") + "."
        elif not short:
            paragraph = "Какая задача будет первой на этой позиции?"

    if short:
        ending = ("Спасибо! Отвечу на ваши вопросы.", "Спасибо за внимание!")[variant % 2]
    elif style == "natural":
        ending = ("Спасибо за внимание! С удовольствием отвечу на вопросы.",
                  "Спасибо за ваше время! Предлагаю обсудить задачи на встрече.")[variant % 2]
    else:
        ending = ("Спасибо за внимание! На собеседовании могу подробнее рассказать о проекте."
                  if re.search(r"\bпроект\w*", body, re.I) else
                  "Благодарю за внимание. На собеседовании отвечу на ваши вопросы.")
    if paragraph.endswith("?") or "собеседован" in paragraph.casefold():
        ending = "Спасибо! С удовольствием отвечу на ваши вопросы."

    if opening.startswith("Меня заинтересовала") and re.match(r"^(Мне .*интересно|Меня привлекает)", paragraph):
        opening = "Откликаюсь на вакансию " + role + "."
    if opening.startswith("Хочу") and paragraph.startswith("Хочу"):
        opening = "Пишу по поводу вакансии " + role + "."

    # Preserve complete sentences and space for the closing, including for long job titles.
    remaining = 1800 - sum(map(len, (greeting, opening, body, ending))) - 8
    paragraph = _first(paragraph, min(remaining, 190 if short else 420))
    if short:
        return "\n\n".join(filter(None, (greeting + " " + opening, body, paragraph, ending)))
    if style == "natural" and len(paragraph) < 105:
        return "\n\n".join(filter(None, (greeting, (opening + " " + paragraph).strip(), body, ending)))
    if style == "natural" and variant % 2 == 0:
        return "\n\n".join(filter(None, (greeting + " " + opening, paragraph, body, ending)))
    return "\n\n".join(filter(None, (greeting, opening, body, paragraph, ending)))

"""Local cover letters. The vacancy ranks evidence but never supplies candidate facts."""
import re

from .tasks import task_for

_WORD = re.compile(r"\.?[\w]+(?:\.[\w]+)*(?:\+\+|#)?")
_END = re.compile(r"(?<=[а-я]{4})(?:иями|ами|ого|ему|ями|ыми|ая|ые|ой|ов|ей|ом|ам|ах|ия|ие|ию|ий|ии|а|и|ы|е|у|я)$")
_COMMON = {"для", "или", "это", "как", "наш", "ваш", "есть", "опыт", "навык", "знан", "работ", "проект",
           "учебн", "команд", "стажер", "стажировк", "компан", "задач", "умени", "различн"}
_EMPTY = re.compile(r"(?:(?:пока |ещё |еще )?(?:нет|без)(?: опыта| проектов)?|опыта (?:пока )?нет|не указано)", re.IGNORECASE)
_INTERN = re.compile(r"\b(?:стаж[её]р\w*|стажировк\w*|практикант\w*|intern(?:ship)?)\b", re.IGNORECASE)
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
    if re.match(r"^(?:студент(?:ка)?|выпускни[кц]а?|бакалавр|магистрант(?:ка)?)\b", value, re.IGNORECASE):
        return _sentence("Я " + value[:1].lower() + value[1:])
    if re.match(r"^(?:я|учусь|изучаю|обучаюсь|получаю|закончил[а]?|окончил[а]?|заканчиваю|оканчиваю)\b", value, re.IGNORECASE):
        return _sentence(value)
    return _sentence("Моё образование — " + value)


def _example(line: str) -> str:
    heading, sep, body = line.partition(" — ")
    if not sep or not body:
        return _sentence(line)
    project = re.fullmatch(r"(?:учебный )?проект\s*:?\s+(.+)", heading, re.IGNORECASE)
    if project:
        prefix = "В проекте " + _quote(project[1])
    elif len(heading) <= 90 and not re.search(r"[.!?]", heading):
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
    vacancy = title | _terms(facts["description"])
    # Match the candidate's own tools to common wording in job descriptions.
    if re.search(r"\bсводн\w* таблиц", facts["description"], re.I):
        vacancy.add("excel")
    if re.search(r"\b(?:front[ -]?end|фронт[еэ]нд|в[её]рстк)", facts["title"], re.I):
        vacancy.update({"html", "css", "верстк", "интерфейс", "фильтр", "компонент"})

    def relevance(value: str) -> int:
        terms = _terms(value)
        return 2 * len(title & terms) + len(vacancy & terms)

    examples = [_example(line) for part in facts["experience"].splitlines() if (line := _clean(part))]
    examples = [text for value in examples if (text := _first(value, 245 if short else 660))]
    examples = sorted(dict.fromkeys(examples), key=lambda x: (relevance(x), bool(re.search(r"\d", x))), reverse=True)
    example = examples[0] if examples else ""
    if not short and len(examples) > 1 and relevance(examples[1]):
        pair = " ".join(examples[:2])
        if len(pair) <= 580:
            example = pair
    used = _terms(example)
    skills = []
    for raw in re.split(r"[,;\n•]+", facts["skills"]):
        skill = _clean(raw)
        if not skill or len(skill) > 105 or skill.casefold() in {s.casefold() for s in skills}:
            continue
        words = _terms(skill)
        if words and words <= used:
            continue
        if re.match(r"^[А-ЯЁ][а-яё]", skill):
            skill = skill[:1].lower() + skill[1:]
        skills.append(skill)
    skills.sort(key=relevance, reverse=True)
    relevant = [s for s in skills if relevance(s)]
    if relevant and not relevance(example) and (short or used.isdisjoint(_terms(facts["skills"]))):
        example = ""
    selected = (relevant or ([] if relevance(example) else skills))[:2 if short else 4]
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


def evidence(facts: dict, style: str, variant: int) -> str:
    """Return a self-contained paragraph for either a local or a hosted draft."""
    variant %= 4
    short = style == "short"
    example, skills = _evidence(facts, short, variant)
    education = _education(_clean(facts["education"]))
    pieces = {"experience": example, "skills": skills, "education": education}
    order = (
        ("education", "experience", "skills"),
        ("skills", "experience", "education"),
        ("experience", "education", "skills"),
        ("education", "skills", "experience"),
    )[variant]
    # Keep the strongest example when space is limited. Do not cut words mid-sentence.
    remaining = 360 if short else 1000
    chosen = {}
    for key, value in pieces.items():
        if short and key == "education" and example:
            continue
        if value and value not in chosen.values() and len(value) <= remaining:
            chosen[key] = value
            remaining -= len(value) + 1
    return " ".join(chosen[key] for key in order if key in chosen)


def role_name(facts: dict) -> str:
    title = _clean(facts["title"])
    company = _clean(facts.get("company", ""))
    role = _quote(title)
    if company and company.casefold() not in title.casefold():
        legal = re.match(r"^(?:ООО|АО|ПАО|ИП|АНО|ФГУП)\s", company)
        role += " в " + (company if legal else "компании " + _quote(company))
    return role


def motivation(facts: dict, body: str, short: bool) -> str:
    intern = bool(_INTERN.search(facts["title"]))
    motive = _sentence(facts.get("motivation", ""))
    if motive.casefold().startswith("потому что "):
        motive = "Выбираю эту " + ("стажировку" if intern else "работу") + ", " + motive[0].lower() + motive[1:]
    elif re.match(r"^(?:получить|применить|научиться|попробовать|развить|освоить|работать|узнать|развиваться)\b", motive, re.IGNORECASE):
        motive = "Хочу " + motive[0].lower() + motive[1:]
    if motive and motive.casefold() in body.casefold():
        motive = ""
    if short:
        motive = _first(motive, 155)
    return motive


def compose(facts: dict, style: str, variant: int, *, paragraph: str = "") -> str:
    """Only locally supplied facts can describe the applicant’s background."""
    variant %= 4
    title = _clean(facts["title"])
    role = role_name(facts)
    intern = bool(_INTERN.search(title))
    short = style == "short"
    greeting = ("Здравствуйте!", "Добрый день!")[variant % 2]
    if style == "business":
        lead = ("Откликаюсь на вакансию ", "Пишу по поводу вакансии ",
                "Меня заинтересовала позиция ", "Направляю отклик на вакансию ")
        close = ("С удовольствием отвечу на ваши вопросы на собеседовании.",
                 "Буду ждать вашего ответа.", "Спасибо за внимание к моей кандидатуре.",
                 "На собеседовании могу подробнее рассказать о своей подготовке.")
    elif short:
        lead = ("Откликаюсь на вакансию ", "Меня заинтересовала позиция ",
                "Пишу по поводу вакансии ", "Хочу откликнуться на позицию ")
        close = ("Спасибо!", "Отвечу на ваши вопросы.", "Спасибо за внимание!", "Буду ждать вашего ответа.")
    else:
        lead = ("Меня заинтересовала вакансия ", "Откликаюсь на позицию ",
                "Хочу откликнуться на вакансию ", "Пишу вам по поводу позиции ")
        close = ("Будет интересно узнать, как устроена работа в вашей команде.",
                 "С удовольствием расскажу о себе подробнее при встрече.",
                 "Какие задачи вы планируете поручить новому сотруднику в первую очередь?",
                 "Предлагаю обсудить, чем могу помочь вашей команде.")
    opening = lead[variant] + role + "."
    ending = close[variant]
    if intern:
        if not short and variant in (0, 2):
            ending = ("Будет интересно обсудить, какие задачи вы поручаете стажёрам в первые недели."
                      if style == "business" else "С каких задач обычно начинают стажёры в вашей команде?")
        if re.match(r"^стажировк", title, re.IGNORECASE):
            opening = ("Меня заинтересовала программа ", "Направляю отклик на программу ",
                       "Хочу подать заявку на программу ", "Пишу по поводу программы ")[variant] + role + "."

    body = evidence(facts, style, variant)
    motive = motivation(facts, body, short)
    task = task_for(facts, variant)
    if not paragraph and task and not motive:
        paragraph = ("Мне интересно ", "Хочу ", "В этой роли мне особенно интересно ",
                     "В вашей команде хочу ")[variant] + task + "."
    if paragraph.endswith("?"):
        ending = "Спасибо за внимание!" if short else "С удовольствием отвечу на ваши вопросы."
    # Keep whole sentences and the student's own reason. Never truncate a name or result.
    remaining = max(0, 1800 - sum(map(len, (greeting, opening, body, ending))) - 12)
    motive = _first(motive, remaining)
    if motive and motive.casefold() in paragraph.casefold():
        paragraph = ""
    paragraph = _first(paragraph, min(remaining - len(motive), 190 if short else 440))
    if short:
        opening = " ".join(filter(None, (opening, motive, paragraph)))
        return "\n\n".join(filter(None, (greeting, opening, body, ending)))
    opening = " ".join(filter(None, (opening, motive)))
    middle = (body, paragraph) if variant % 2 or motive else (paragraph, body)
    return "\n\n".join(filter(None, (greeting, opening, *middle, ending)))

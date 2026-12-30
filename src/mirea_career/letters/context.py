"""Reduce vacancy and skill text to a small, closed vocabulary before any network call."""
import re

from .tasks import duties, tasks_for

# Always emit the label, never a match, a word from the source or a user-defined tag.
_SKILLS = (
    "SQL", "Excel", "Power BI", "Power Query", "DataLens", "Python", "pandas", "PostgreSQL",
    "Linux", "Windows", "TCP/IP", "VLAN", "SIEM", "Git", "Docker", "Java", "C++", "C#",
    "JavaScript", "TypeScript", "React", "Vue", "HTML", "CSS", "FastAPI", "Django", "pytest",
    "API", "Postman", "Figma", "BPMN", "UML", "SAP", "1С", "AutoCAD", "КОМПАС-3D", "KiCad",
    "STM32", "ВЭЖХ", "ПЛК", "scikit-learn", "Яндекс Метрика", "SMM", "Trados Studio",
)
_METHODS = {
    "сводные таблицы": r"сводн\w* таблиц\w*",
    "анализ данных": r"анализ\w* данных",
    "визуализация данных": r"визуализаци\w* данных|дашборд\w*",
    "прототипирование": r"прототип\w*",
    "интервью": r"интервью",
    "подбор персонала": r"подбор\w* персонала|рекрутинг\w*|(?:поиск|искать) кандидат\w*",
    "сбор требований": r"(?:сбор\w*|собира\w*) требовани\w*",
    "редактура": r"редактур\w*|редактир\w*",
    "организация мероприятий": r"организ\w* мероприяти\w*",
    "пайка": r"пайк\w*|пая\w*",
    "пробоподготовка": r"пробоподготов\w*|(?:готови\w*|подготов\w*) (?:растворы и )?проб[ыу]",
    "хроматография": r"хроматографи\w*",
    "бухгалтерский учёт": r"бухгалтерск\w* учет\w*",
    "деловая переписка": r"делов\w* переписк\w*",
}
_TOPICS = {
    "продажи": r"продаж\w*",
    "расходы и бюджет": r"расход\w*|бюджет\w*",
    "учебные курсы": r"онлайн[ -]курс\w*|каталог\w* курс\w*|прохождени\w* курс\w*|броса\w* курс\w*",
    "учебная платформа": r"(?:учебн|образовательн)\w* платформ\w*",
    "экран записи": r"экран\w* запис\w*",
    "запись к врачу": r"запис\w* к врачу",
    "оплата проезда": r"оплат\w* проезда",
    "запись на встречу": r"запис\w* на (?:встреч\w*|консультаци\w*)",
    "регистрация": r"регистраци\w*",
    "бронирование": r"бронировани\w*",
    "мобильная версия": r"мобильн\w* верси\w*",
    "доставка": r"доставк\w*",
    "реклама": r"реклам\w*",
    "стажировки": r"(?:набор|кандидат\w*) на стажировк\w*",
    "технические инструкции": r"инструкци\w* по сборке|техническ\w* инструкци\w*",
    "классификация изображений": r"классификаци\w* изображени\w*|размечать изображения",
    "микроконтроллеры": r"микроконтроллер\w*",
    "анализ воды": r"проб\w* воды",
    "содержание кофеина": r"содержани\w* кофеина",
}
_NEGATIVE = re.compile(r"\b(?:не|нет|без|кроме|исключая|отсутств\w*)\b", re.I)
_FUTURE = re.compile(r"\b(?:хочу|планирую|хотел[а]? бы|собираюсь|мечтаю|надеюсь|предстоит|"
                     r"планах|изучить|освоить|научиться|попробовать|интересуюсь|изучаю|осваиваю|учусь)\b", re.I)
_PRESENT = re.compile(r"(?:я )?(?:(?:уверенно|хорошо|уже) )?"
                      r"(?:умею|знаю|владею|использую|пишу|работаю|освоил[а]?|изучил[а]?)\b", re.I)
_SKILL_BREAK = re.compile(
    rf",\s*|\s+и\s+(?=(?:я )?(?:{_FUTURE.pattern}|{_NEGATIVE.pattern}|{_PRESENT.pattern}))", re.I
)
_BENEFITS = re.compile(r"\b(?:бонусы|условия(?: работы)?|что (?:мы )?предлагаем|мы предлагаем|"
                       r"у нас есть|мы гарантируем|соцпакет)\b", re.I)


def _skill_items(clause):
    # Keep explicit skills before a qualification, but let "не знаю" and
    # "хочу изучить" govern the following list until a new assertion.
    excluded = False
    for part in _SKILL_BREAK.split(clause):
        part = part.strip()
        if _NEGATIVE.search(part) or _FUTURE.search(part):
            excluded = True
            continue
        assertion = _PRESENT.match(part)
        if not part or (excluded and not assertion):
            continue
        excluded = False
        # A ranking change must not produce "Excel и умею SQL".
        tool = part[assertion.end():].strip() if assertion else ""
        yield tool if tool in _SKILLS else part


def _positive(text, *, skills=False):
    text = re.sub(r"https?://\S+|(?<!\S)\S+@\S+", " ", text, flags=re.I)
    text = re.sub(r"[^\S\n]+", " ", text)
    parts = re.split(r"[\n;!?•]+|\.(?:\s+|$)|\s+(?:но|зато|а)\s+", text, flags=re.I)
    if skills:
        return "; ".join(item for part in parts for item in _skill_items(part))
    return "; ".join(" ".join(part.split()) for part in parts if not _NEGATIVE.search(part))


def stated_skills(text):
    return _positive(text, skills=True)


def job_requirements(text):
    return _positive(_BENEFITS.split(text, maxsplit=1)[0])


def _normalize(text):
    text = text.casefold().replace("ё", "е").replace("1c", "1с").replace("с++", "c++").replace("с#", "c#")
    return text.replace("яндекс.метрика", "яндекс метрика")


def _patterns(items):
    return [(label, re.compile(r"(?<!\w)(?:" + pattern + r")(?!\w)", re.I))
            for label, pattern in items.items()]


_TOOLS = _patterns({**{label: re.escape(label) for label in _SKILLS}, **_METHODS})
_SUBJECTS = _patterns(_TOPICS)


def context_for(facts, variant):
    job = _normalize(facts["title"] + "\n" + job_requirements(facts["description"]))
    work = _normalize(facts["title"] + "\n" + duties(facts["description"]))
    skills = _normalize(stated_skills(facts.get("skills", "")))
    matches = [label for label, pattern in _TOOLS if pattern.search(job) and pattern.search(skills)]
    topics = [label for label, pattern in _SUBJECTS if pattern.search(work)]
    return {"задачи": tasks_for(facts, variant), "темы": topics[:2], "совпавшие навыки": matches[:3]}

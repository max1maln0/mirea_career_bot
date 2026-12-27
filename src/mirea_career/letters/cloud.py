"""Opt-in Chat Completions. Only server configuration chooses the destination and key."""
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import aiohttp

from ..consultations.errors import Problem
from ..urls import checked_https
from .composer import evidence, motivation, role_name

_ENDPOINT = "https://foundation-models.api.cloud.ru/v1/chat/completions"
_DEFAULT_MODEL = "GigaChat/GigaChat-4-708B-A41"
_DEFAULT_MAX_TOKENS = 400
# GigaChat 4 counts reasoning tokens against the same budget as the final text.
_MODELS = {
    _DEFAULT_MODEL: ("GigaChat 4 Preview", 2048),
    "ai-sage/GigaChat3.5-432B-A28B": ("GigaChat 3.5 Ultra", _DEFAULT_MAX_TOKENS),
}


@dataclass(frozen=True)
class Provider:
    endpoint: str = field(repr=False)
    key: str = field(repr=False)
    model: str
    name: str
    host: str
    max_tokens: int = _DEFAULT_MAX_TOKENS

    def public(self):
        # A stale prompt cannot grant permission to a different provider or model.
        identity = f"{self.endpoint}\n{self.model}\n{self.host}\n{self.name}"
        return {"id": hashlib.sha256(identity.encode()).hexdigest(), "name": self.name, "host": self.host}


def provider() -> Provider | None:
    selected = os.getenv("LETTERS_AI_PROVIDER", "gigachat").strip()
    if selected == "gigachat":
        if os.getenv("LETTERS_GIGACHAT_ENABLED") != "1":
            return None
        model = os.getenv("LETTERS_GIGACHAT_MODEL", _DEFAULT_MODEL).strip()
        key = os.getenv("LETTERS_GIGACHAT_API_KEY", "").strip()
        if model in _MODELS and key:
            name, max_tokens = _MODELS[model]
            return Provider(_ENDPOINT, key, model, name, "Cloud.ru", max_tokens)
        return None
    if selected != "compatible":
        return None
    # No fallback to a Cloud.ru credential, even when both services have been configured.
    key = os.getenv("LETTERS_AI_API_KEY", "").strip()
    model = os.getenv("LETTERS_AI_MODEL", "").strip()
    endpoint = os.getenv("LETTERS_AI_ENDPOINT", "").strip()
    if not key or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,149}", model) or model.endswith("/"):
        return None
    try:
        url = urlsplit(checked_https(endpoint))
        if (url.query or url.fragment or not url.netloc.isascii()
                or not url.path.rstrip("/").endswith("/chat/completions")):
            return None
    except ValueError:
        return None
    return Provider(endpoint, key, model, model.rsplit("/", 1)[-1], url.netloc)


# A closed vocabulary prevents accidental disclosure through pasted text, URLs or document titles.
# Prefer concrete work in the description to the broader job title. The phrases
# are also safe to use as infinitives in a local sentence if the model rambles.
_TASKS = (
    ("собирать дашборды", r"дашборд|dashboard"),
    ("анализировать поведение пользователей", r"поведени\w* пользовател|пользовательск\w* поведени"),
    ("строить сводные таблицы", r"сводн\w* таблиц"),
    ("писать SQL-запросы", r"sql\b"),
    ("разрабатывать формы", r"(?:формы|форму|форм) (?:регистраци|поиск|заяв|обратной связи)"),
    ("готовить отчёты", r"отч[её]т(?:ы|ов|ам|а|ность|ностью|ности)?\b"),
    ("адаптировать страницы под разные экраны", r"адаптивн\w* (?:в[её]рстк|интерфейс|дизайн)|разные экраны"),
    ("разрабатывать компоненты интерфейса", r"компонент\w* интерфейс|react\b|vue\b|angular\b|кнопк\w* и пол[яе]"),
    ("верстать страницы", r"в[её]рстк|верстать|html\b"),
    ("разрабатывать интерфейсы", r"front[ -]?end|фронт[еэ]нд|интерфейс"),
    ("писать автотесты", r"автотест|автоматизаци\w* тестирован"),
    ("проверять работу приложения", r"тестирован|тестировщик|qa\b"),
    ("разрабатывать серверную часть", r"back[ -]?end|б[эе]к[еэ]нд|серверн\w* част"),
    ("анализировать данные", r"аналити[кч]\w* данных|анализ\w* данных|datalens|power bi"),
    ("создавать прототипы", r"прототип"),
    ("готовить макеты", r"макет|figma"),
    ("готовить чертежи", r"черт[её]ж|сапр|autocad|компас-3d"),
    ("проектировать электронные схемы", r"схемотех|электронн\w* схем"),
    ("проводить лабораторные исследования", r"лабораторн\w* (?:работ|исследован|анализ)|хроматограф"),
    ("составлять техническую документацию", r"техническ\w* документац"),
    ("обрабатывать данные в таблицах", r"excel\b|электронн\w* таблиц"),
    ("организовывать мероприятия", r"организаци\w* мероприяти|организовывать мероприяти"),
    ("проводить интервью", r"проводить (?:интервью|собеседован)|проведени\w* (?:интервью|собеседован)"),
    ("искать кандидатов", r"рекрут|подбор персонала|поиск кандидат"),
    ("работать с рекламными кампаниями", r"рекламн\w* кампан"),
    ("редактировать тексты", r"редакти\w* текст|редактор"),
    ("помогать пользователям", r"техподдерж|поддержк\w* пользовател"),
    ("работать с микроконтроллерами", r"микроконтроллер"),
    ("разрабатывать мобильные приложения", r"android|ios\b|мобильн\w* приложени"),
    ("вести бухгалтерский учёт", r"бухгалтерск\w* уч[её]т"),
    ("собирать требования", r"сбор\w* требован|собирать требован|системн\w* аналитик"),
    ("писать код", r"python\b|java\b|golang|программир|javascript|typescript|c\+\+"),
)
_METRICS = (
    ("отслеживать прохождение курсов", r"прохождени\w* курс|интерес к курсу|заверша\w* курс"),
    ("следить за динамикой продаж", r"динамик\w* продаж|данны\w* о продажах"),
    ("оценивать эффективность рекламы", r"эффективност\w* реклам|конверси\w* реклам"),
    ("понимать поведение пользователей", r"поведени\w* пользовател|активност\w* пользовател"),
)
_STYLES = {"business": "деловой", "short": "максимально краткий", "natural": "естественный"}
_FOCUS = ("интерес к задаче", "польза для команды", "интерес к результату", "возможность развития")
_PROMPT = """Напиши две короткие фразы для сопроводительного письма студента по-русски.
Приветствие и предложение с точным названием вакансии уже есть. Продолжи от первого лица.
Первая фраза — почему интересна одна указанная задача. Упомяни саму задачу простыми словами.
Если задачи нет, спроси, с чего предстоит начать. Не перечисляй темы, не выдумывай обязанности.
Следующей строкой напиши [ФАКТЫ] ровно один раз. Сервис подставит сюда образование и навыки.
Последняя фраза — предложи обсудить работу на собеседовании или задай короткий вопрос о задаче.
Не повторяй вопрос. Не пиши о своём опыте, достижениях или владении навыками.
Без приветствия, подписи, названий, личных данных, цифр, ссылок, заголовков и разметки.
Избегай канцелярита, форм мужского и женского рода и фраз вроде «вызывает мой интерес».
Каждую фразу заверши точкой или вопросительным знаком. Проверь запятые.
Верни только эти три строки. В кратком стиле формулируй мысли лаконично."""


def _matches(text: str):
    for task, pattern in _TASKS:
        if re.search(r"\b(?:" + pattern + ")", text, re.IGNORECASE):
            yield task


def _task(facts, variant):
    # A tool in "будет плюсом" should not eclipse what the person will actually do.
    sections = re.split(r"\b(?:задачи|обязанности|чем предстоит заниматься|что предстоит делать)\s*:",
                        facts["description"], maxsplit=1, flags=re.I)
    description = re.split(r"\b(?:требования\s*:|будет плюсом|пригодятся|от вас жд[её]м|мы предлагаем)",
                           sections[-1], maxsplit=1, flags=re.I)[0]
    clauses = re.split(r"[.!?;\n]+", description)
    positive = " ".join(line for line in clauses if not re.search(
        r"\b(?:не (?:нуж|требу|прид[её]тся|входит|занима)|без\s+работы)", line, re.I))
    tasks = list(_matches(positive)) or list(_matches(facts["title"]))
    if not tasks:
        return ""
    task = tasks[0]
    if variant % 2:
        skills = set(_matches(facts["skills"] + " " + facts["experience"]))
        task = next((item for item in tasks if item in skills), task)
    if task in {"собирать дашборды", "готовить отчёты", "анализировать данные"}:
        for goal, pattern in _METRICS:
            if re.search(pattern, positive, re.I):
                return task + ", чтобы " + goal
    return task


def payload(facts, style, variant, backend: Provider):
    # No free-form fields, job titles or personal details leave the service.
    context = {
        "стиль": _STYLES[style], "акцент": _FOCUS[variant],
        "задача": _task(facts, variant),
    }
    return {"model": backend.model, "messages": [
        {"role": "system", "content": _PROMPT},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ], "max_tokens": backend.max_tokens, "temperature": 0.5, "stream": False}


def _phrases(template):
    if not isinstance(template, str) or len(template) > 450:
        raise ValueError
    parts = re.split(r"\[\s*факты\s*\]", template, flags=re.I)
    if len(parts) == 1:
        # A provider may omit the separator. Only accept two unambiguous lines.
        parts = [line for line in template.splitlines() if line.strip()]
    if len(parts) != 2 or re.search(r"[\[\]{}<>@#*_\d]|https?:|www\.|[\x00-\x09\x0b-\x1f]",
                                    " ".join(parts), re.I):
        raise ValueError
    result = []
    for part in parts:
        line = " ".join(part.split()).strip(" .,:;—-")
        if not line or not line[0].isalpha():
            raise ValueError
        line = line[0].upper() + line[1:]
        if not line.endswith(("?", "!", "…")):
            question = re.match(r"^(как|како\w*|каки\w*|когда|можно ли|с чего|что|чем|есть ли|подскажите)\b", line, re.I)
            line += "?" if question else "."
        result.append(line)
    return result


def personalize(template, facts, style, variant):
    start, end = _phrases(template)
    short = style == "short"
    main = evidence(facts, style, variant)
    motive = motivation(facts, main, short)
    task = _task(facts, variant)
    # Position and company always appear in a complete, grammatically stable sentence.
    lead = ("Откликаюсь на вакансию ", "Меня заинтересовала вакансия ",
            "Пишу по поводу вакансии ", "Хочу откликнуться на вакансию ")[variant]
    opening = lead + role_name(facts) + "."
    if re.search(r"\b(?:я (?:умею|владею|работал|занимал)|мой опыт|моего опыта|я создал)", start + " " + end, re.I):
        raise ValueError
    if not task and (not start.endswith("?") or any(_matches(start))):
        start = "Подскажите, с каких задач предстоит начать?"
    elif task and (task.partition(",")[0] not in _matches(start) or len(start) > (115 if short else 190)
                   or "вызыва" in start.lower() or (", чтобы " in task and "чтобы" not in start.lower())):
        start = "Мне интересно " + task + "."
    # The applicant's own reason takes precedence over generated motivation.
    interest = motive or start
    if (len(end) > (100 if short else 160) or end.casefold() == interest.casefold()
            or (interest.endswith("?") and end.endswith("?"))):
        end = "С удовольствием отвечу на ваши вопросы."
    if len(interest) + sum(map(len, (opening, main, end))) > 1770:
        interest = start if len(start) <= 190 else ""
    text = "\n\n".join(filter(None, ("Здравствуйте!", opening + " " + interest, main, end)))
    if len(text) > 1800:
        raise ValueError
    return text


async def generate(facts, style, variant, backend: Provider):
    try:
        # Use the same configuration that was checked against the student's consent.
        async with (
            # Leave room for app/DB overhead before the Mini App proxy's 35 s deadline.
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=29, connect=8)) as session,
            session.post(backend.endpoint, json=payload(facts, style, variant, backend),
                         headers={"Authorization": "Bearer " + backend.key}, allow_redirects=False) as response,
        ):
            if response.status == 429:
                raise Problem(503, f"{backend.name} временно ограничил запросы. Попробуй без ИИ или повтори позже.")
            if response.status != 200:
                raise ValueError
            data = bytearray()
            async for part in response.content.iter_chunked(8192):
                data.extend(part)
                if len(data) > 32768:
                    raise ValueError
            choice = json.loads(data)["choices"][0]
            if not isinstance(choice, dict) or choice.get("finish_reason") == "length":
                raise ValueError
            template = choice["message"]["content"]
    except TimeoutError:
        raise Problem(503, f"{backend.name} не успел ответить. Попробуй без ИИ или повтори позже.") from None
    except (aiohttp.ClientError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        raise Problem(503, f"Не удалось получить письмо от {backend.name}. Попробуй без ИИ или повтори позже.") from None
    try:
        return personalize(template, facts, style, variant)
    except ValueError:
        raise Problem(503, f"Ответ {backend.name} не подошёл для письма. Можно составить его без ИИ или повторить.") from None

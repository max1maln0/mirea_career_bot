"""Opt-in Chat Completions. Only server configuration chooses the destination and key."""
import asyncio
import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import monotonic
from urllib.parse import urlsplit

import aiohttp

from ..consultations.errors import Problem
from ..runtime_logs import elapsed, emit
from ..urls import checked_https
from .composer import compose
from .context import context_for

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
        identity = f"letter-matches-v1\n{self.endpoint}\n{self.model}\n{self.host}\n{self.name}"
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


_STYLES = {
    "business": "деловой, спокойно и конкретно, два предложения до 45 слов в сумме",
    "short": "одно ёмкое предложение до 20 слов, выбери одну задачу и её цель",
    "natural": "дружелюбный разговор с будущим коллегой без сленга, два коротких предложения до 40 слов в сумме",
}
_FOCUS = (
    "объясни, как результат одной задачи пригодится для следующей",
    "покажи, как можно проверить результат на простом примере",
    "объясни, что станет проще для человека, который воспользуется результатом",
    "выдели деталь, в которой мне хочется разобраться, и объясни зачем",
)
_PROMPT = """Напиши от первого лица центральный абзац отклика на вакансию на русском языке.
Скажи, что именно мне интересно в первой задаче. Для конкретики свяжи её со второй
задачей или одним совпавшим навыком. Используй тему вакансии, если она указана.
Покажи понятную пользу на примере из входных данных. Не выдумывай проблемы, процессы,
действующих лиц или детали продукта. Не перечисляй обязанности.
Пиши простыми словами. Избегай сленга, метафор и канцелярита. Не повторяй текст инструкций.
Говори о намерениях. Формулируй пользу как возможность, избегай категоричных выводов.
Не сочиняй опыт, уровень владения навыками, факты о компании, имена, показатели и обещания.
Не добавляй инструменты, которых нет во входных данных.
Не указывай пол автора. Верни только абзац без заголовка, приветствия и подписи."""
_QUESTION = """Напиши один короткий вопрос от кандидата о первой рабочей задаче на русском языке.
Начни с «С чего» или «Какая». Если известна тема, учти её. Никаких фактов о себе и пояснений."""


def payload(facts, style, variant, backend: Provider):
    context = context_for(facts, variant)
    prompt = _PROMPT if context["задачи"] else _QUESTION
    context.update({"стиль": _STYLES[style], "акцент": _FOCUS[variant]})
    return {"model": backend.model, "messages": [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ], "max_tokens": backend.max_tokens, "temperature": 0.55, "stream": False}


class Throttled(Problem):
    def __init__(self, seconds):
        self.seconds = seconds
        super().__init__(503, f"Сервис ИИ временно ограничил запросы. Попробуй через {seconds} сек. "
                         "Попытка не списана. Без ИИ можно продолжить сразу.")


def retry_delay(value: str, *, fallback=60) -> int:
    if re.fullmatch(r"[0-9]{1,9}", value):
        return min(86400, max(1, int(value)))
    try:
        delay = parsedate_to_datetime(value) - datetime.now(timezone.utc)
        return min(86400, max(1, math.ceil(delay.total_seconds())))
    except (ValueError, TypeError, OverflowError):
        return fallback


# The model supplies intentions only. All claims about training and previous work
# are rendered locally from the applicant's own words.
_CLAIMS = re.compile(
    r"\b(?:мой опыт|моего опыта|мои навыки|есть опыт|за плечами|на прошл\w+|владею|умею|знаю|"
    r"уже|работаю|занимаюсь|студент(?:ка)?|выпускни[кц]а?|окончил[аи]?|опыт\w* работы|"
    r"являюсь|имею|был[аи]?|эксперт\w*|профессионал|специализируюсь|окончи\w*|"
    r"резюме|практиковал[аи]?|в компании|сертификат\w*|диплом\w*|наград\w*|зовут|"
    r"обещаю|гарантирую|начну|сравню|соберу|создам|сделаю|увеличу|улучшу|настрою|разработаю|сокращу|смогу|"
    r"победител\w*|приз[её]р\w*|лауреат\w*|финалист\w*|достижени\w*|"
    r"здравствуйте|добрый день|спасибо|благодарю|с уважением|синерги\w*|динамично развива\w*)\b", re.I)
# A claim can omit the subject entirely, e.g. "На практике автоматизировала отчёты".
_HISTORY = re.compile(
    r"\b(?:у меня (?:есть )?(?:опыт|за плечами|стаж)|по итогам (?:стажировки|практики)|"
    r"мо[яеёий]\w* (?:проект|опыт|практик|стажировк|работ|команд|результат)\w*|"
    r"(?:прошл|предыдущ|заверш[её]нн)\w+ (?:проект|практик|стажировк|работ)\w*|"
    r"(?:[а-яё]+(?:ировал|изовал|изовывал)|разработал|разрабатывал|писал|написал|проводил|прош[её]л|"
    r"прошл|работал|занимал|участвовал|повысил|сократил|улучшил|создал|настроил|подготовил|решил|"
    r"сделал|построил|собрал|внедрил|изучал|изучил|научил|помогал|освоил|выполнил|выполнял|"
    r"победил|выиграл|занял|завершил|получил|успел|сумел|ускорил|увеличил|снизил|запустил|"
    r"защитил|составил|обучил|руководил|в[её]л|вн[её]с|внесл|добил)[аио]?(?:сь|ся)?|"
    r"отвечал[аи]?|удалось|смог(?:ла|ли)?|достиг(?:ла|ли)?)\b", re.I)
_TECH = re.compile(r"[a-zA-Z0-9+#]+|[А-ЯЁ]{2,}")
_INTENT = re.compile(r"\b(?:мне|меня|хоч\w*|интерес\w*|важно|хотелось|планирую|я бы|привлекает)\b", re.I)
_FIRST_PERSON = re.compile(r"\bя\s+(?!(?:хочу|бы|планирую|предлагаю|мог(?:ла)? бы|вижу смысл|возьму (?:их )?в работу)\b)", re.I)
_GENERAL = {"чтобы", "работать", "проводить", "готовить", "писать", "собирать", "делать", "работу",
            "заниматься", "которые", "проверять", "разрабатывать", "создавать", "разные"}


def personalize(template, facts, style, variant):
    if not isinstance(template, str) or not 10 <= len(template) <= 650:
        raise ValueError
    context = context_for(facts, variant)
    tasks = context["задачи"]
    line = " ".join(template.split()).strip(" .,:;—-")
    if (not line or not line[0].isalpha()
            or re.search(r"[^а-яёa-z0-9 \n\r,.?!:;«»()—–+/#-]|https?:|www\.|//", template, re.I)
            or re.search(r"\w[.]\w|[.!?]{2}", line)):
        raise ValueError
    # A model cannot introduce a new tool, acronym, figure or contact.
    allowed = " ".join(label for values in context.values() for label in values)
    known = {word.lower() for word in _TECH.findall(allowed)}
    if any(word.lower() not in known for word in _TECH.findall(line)):
        raise ValueError
    # Conditional proposals do not assert past experience.
    claims = re.sub(r"\b\w+л[аио]? бы\b|\bбы \w+л[аио]?\b", "", line, flags=re.I)
    if _CLAIMS.search(claims) or _HISTORY.search(claims) or _FIRST_PERSON.search(line):
        raise ValueError
    line = line[0].upper() + line[1:]
    if not tasks:
        if len(line) > 160 or re.search(r"[.!?]\s", line) or not re.match(
                r"^(?:как\w*|с чего|что|чем|подскажите)\b", line, re.I):
            raise ValueError
        line = line.rstrip("?!") + "?"
    else:
        if not line.endswith(("?", "!")):
            line += "."
        sentences = re.split(r"(?<=[.!?])\s+", line)
        if (len(line) > (190 if style == "short" else 420) or len(sentences) > (1 if style == "short" else 3)
                or len(set(sentences)) != len(sentences)
                or not _INTENT.search(sentences[0])):
            raise ValueError
        # A paraphrase may explain the goal via the second task instead of
        # repeating the first verbatim. Check the whole vacancy, not the skills.
        job = " ".join(tasks + context["темы"])
        stems = {word[:4] for word in re.findall(r"[а-яё]{4,}", job.casefold()) if word not in _GENERAL}
        words = re.findall(r"[а-яё]+", line.casefold())
        if not (any(word[:4] in stems for word in words)
                or ("писать код" in tasks and any(w.startswith(("код", "программир")) for w in words))
                or set(_TECH.findall(job)) & set(_TECH.findall(line))):
            raise ValueError
        if "автотест" in tasks[0] and not re.search(r"тест|проверк|проверя|проверить", line, re.I):
            raise ValueError
    return compose(facts, style, variant, paragraph=line)


async def generate(facts, style, variant, backend: Provider):
    started = monotonic()
    info = {"model": "compatible"}
    if backend.endpoint == _ENDPOINT and backend.model in _MODELS:
        info["model"] = "gigachat_4_preview" if backend.model == _DEFAULT_MODEL else "gigachat_3_5_ultra"

    def record(event, **details):
        emit(event, duration_ms=elapsed(started), **info, **details)

    reason = "response"
    try:
        # Run text matching off the event loop, particularly for long pasted vacancies.
        request = await asyncio.to_thread(payload, facts, style, variant, backend)
        # Use the same configuration that was checked against the student's consent.
        async with (
            # Leave room for app/DB overhead before the Mini App proxy's 35 s deadline.
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=29, connect=8)) as session,
            session.post(backend.endpoint, json=request,
                         headers={"Authorization": "Bearer " + backend.key}, allow_redirects=False) as response,
        ):
            info["status"] = response.status
            headers = getattr(response, "headers", {})
            if backend.endpoint == _ENDPOINT:
                identifier = headers.get("x-request-id")
                if identifier and identifier != backend.key:
                    info["provider_id"] = identifier
            if response.status == 429:
                header = headers.get("Retry-After", "").strip()
                delay = retry_delay(header, fallback=0)
                record("ai.throttled", retry_after_s=delay or 60, reason="retry_header" if delay else "default_delay")
                raise Throttled(delay or 60)
            if response.status != 200:
                record("ai.http", reason="access" if response.status in (401, 403) else "http")
                raise Problem(503, f"Не удалось получить письмо от {backend.name}. Попробуй без ИИ или повтори позже.")
            data = bytearray()
            async for part in response.content.iter_chunked(8192):
                data.extend(part)
                if len(data) > 32768:
                    reason = "oversize"
                    raise ValueError
            choice = json.loads(data)["choices"][0]
            if not isinstance(choice, dict):
                raise ValueError
            if choice.get("finish_reason") == "length":
                reason = "length"
                raise ValueError
            template = choice["message"]["content"]
    except TimeoutError:
        record("ai.timeout")
        raise Problem(503, f"{backend.name} не успел ответить. Попробуй без ИИ или повтори позже.") from None
    except (aiohttp.ClientError, ValueError, TypeError, KeyError, IndexError, RecursionError) as exc:
        record("ai.transport" if isinstance(exc, aiohttp.ClientError) else "ai.invalid", reason=reason, error=exc)
        raise Problem(503, f"Не удалось получить письмо от {backend.name}. Попробуй без ИИ или повтори позже.") from None
    try:
        letter = await asyncio.to_thread(personalize, template, facts, style, variant)
    except ValueError:
        record("ai.rejected")
        raise Problem(503, f"Ответ {backend.name} не подошёл для письма. Можно составить его без ИИ или повторить.") from None
    record("ai.generated")
    return letter

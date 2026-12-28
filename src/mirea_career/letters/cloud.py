"""Opt-in Chat Completions. Only server configuration chooses the destination and key."""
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
from .tasks import vacancy_topics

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
        identity = f"vacancy-topics-v2\n{self.endpoint}\n{self.model}\n{self.host}\n{self.name}"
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


_STYLES = {"business": "деловой", "short": "максимально краткий", "natural": "естественный"}
_FOCUS = ("что мне интересно в самой работе", "как проверить результат", "польза для людей", "чему хочу научиться")
_PROMPT = """Напиши одно короткое предложение от лица студента для середины отклика.
Начни с «Мне интересно», «Хочу» или «Меня привлекает возможность». До 150 знаков.
Свяжи первую задачу с другой задачей из списка или объясни, что в ней хочется понять.
Используй только указанные задачи. Области навыков относятся к вакансии, о кандидате сведений нет.
Не добавляй методы, инструменты, сроки, географию, детали компании или гарантии результата.
Без опыта от первого лица, обещаний, цифр, названий, приветствия, благодарности, подписи и разметки.
Пиши по-русски простыми словами. Если задач нет, задай только вопрос о первой задаче на этой позиции."""


def payload(facts, style, variant, backend: Provider):
    tasks, areas = vacancy_topics(facts["title"], facts["description"], variant)
    context = {
        "стиль": _STYLES[style], "акцент": _FOCUS[variant],
        "задачи": tasks, "области навыков вакансии": areas,
    }
    prompt = _PROMPT
    if "визуализация данных" in areas:
        prompt += ("\nОпиши, что хочется сравнивать или отслеживать на основе данных из задачи. "
                   "Без метафор и клише. Не перечисляй инструменты, важнее цель анализа.")
    if "проводить собеседования с кандидатами" in tasks:
        prompt += ("\nАвтор отклика хочет заниматься подбором персонала. "
                   "Покажи интерес к общению с кандидатами и тому, что они ищут в работе. "
                   "Не приписывай им навыки рекрутера и не пересказывай список обязанностей.")
    return {"model": backend.model, "messages": [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ], "max_tokens": backend.max_tokens, "temperature": 0.35, "stream": False}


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


def personalize(template, facts, style, variant):
    # Accept a plain paragraph, independent of line breaks and punctuation.
    if not isinstance(template, str) or not 10 <= len(template) <= 650:
        raise ValueError
    line = " ".join(template.split()).strip(" .,:;—-")
    # Conditional proposals like "я бы сделал" don't claim prior experience.
    claims = re.sub(r"\b\w+л[аи]? бы\b|\bбы \w+л[аи]?\b", "", line, flags=re.I)
    if (not line or not line[0].isalpha()
            or re.search(r"[\[\]{}<>@#*_\d]|https?:|www\.|[\x00-\x09\x0b-\x1f]", template, re.I)
            or re.search(r"\b(?:здравствуйте|добрый день|спасибо|благодарю|с уважением|мой опыт|моего опыта|мои навыки|"
                         r"я (?:уже |умею|владею|работал|занимал|создал)|разработал[аи]?|работал[аи]?|"
                         r"повысил[аи]?|сократил[аи]?|улучшил[аи]?|создал[аи]?|достиг(?:ла|ли)?|"
                         r"участвовал[аи]?|сделал[аи]?|реализовал[аи]?|собрал[аи]?|внедрил[аи]?)\b", claims, re.I)):
        raise ValueError
    line = line[0].upper() + line[1:]
    if not line.endswith(("?", "!", "…")):
        question = re.match(r"^(как|како\w*|каки\w*|когда|можно ли|с чего|что|чем|есть ли|подскажите)\b", line, re.I)
        line += "?" if question else "."
    tasks, _ = vacancy_topics(facts["title"], facts["description"], variant)
    if not tasks:
        if not line.endswith("?") or not re.match(r"^(?:как|с чего|что|каки|чем|подскажите)", line, re.I):
            raise ValueError
    elif (len(line) > (190 if style == "short" else 260)
          or not re.match(r"^(?:Мне интересно|Хочу|Меня привлекает возможность)\b", line, re.I)
          or re.search(r"[.!?]\s|\b(?:гарантирую|обещаю|соберу|создам|сделаю|увеличу|улучшу|настрою|"
                       r"разработаю|сокращу|смогу|ваш\w* офис|регион\w*|дедлайн\w*|недел\w*|месяц\w*|"
                       r"пересобрать|выручк\w*|конверси\w*|протокол\w*|KPI)\b", line, re.I)):
        raise ValueError
    if tasks:
        # Keep a concrete link to the vacancy; reject unrelated fluent completions.
        stems = {word[:5] for task in tasks for word in re.findall(r"[а-яёa-z]{5,}", task.casefold())
                 if word not in {"чтобы", "работать", "проводить", "готовить", "писать", "собирать"}}
        if stems and not any(stem in line.casefold() for stem in stems):
            raise ValueError
        if any("автотест" in task for task in tasks) and not re.search(r"тест|проверк|проверя|проверить", line, re.I):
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
        # Use the same configuration that was checked against the student's consent.
        async with (
            # Leave room for app/DB overhead before the Mini App proxy's 35 s deadline.
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=29, connect=8)) as session,
            session.post(backend.endpoint, json=payload(facts, style, variant, backend),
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
        letter = personalize(template, facts, style, variant)
    except ValueError:
        record("ai.rejected")
        raise Problem(503, f"Ответ {backend.name} не подошёл для письма. Можно составить его без ИИ или повторить.") from None
    record("ai.generated")
    return letter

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
from .composer import evidence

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
_TOPICS = {
    "аналитика данных": r"аналити[кч]|анализ\w* данных|sql|datalens|power bi|дашборд",
    "программирование": r"python|java|golang|разработ|программир|javascript|typescript|c\+\+",
    "тестирование": r"тестирован|автотест|qa\b",
    "проектирование": r"проектирован|черт[её]ж|сапр|autocad|компас-3d",
    "электроника": r"схемотех|электрони|микроконтрол|радиотех",
    "производство": r"производств|технологи[яи]|станк",
    "лабораторная работа": r"хими|лаборатор|хроматограф|спектрометр",
    "работа с документами": r"документац|документооборот|отч[её]тност|excel",
    "коммуникация": r"переговор|продаж|коммуникаци|клиент",
    "управление проектами": r"управлени\w+ проект|координац|планирован",
    "подбор персонала": r"рекрут|hr\b|подбор персонала",
    "маркетинг": r"маркетинг|продвижен|реклам|smm\b",
    "тексты": r"копирайт|редакт|написани\w+ текст",
    "дизайн": r"дизайн|figma|иллюстрац|макет",
    "финансы": r"бухгалтер|экономи|финанс",
    "поддержка": r"техподдерж|поддержк\w+ пользовател",
}
_STYLES = {"business": "деловой", "short": "максимально краткий", "natural": "естественный"}
_FOCUS = ("интерес к задачам", "польза для команды", "интерес к команде", "возможность развития")
_PROMPT = """Ты помогаешь студенту написать на русском языке сопроводительное письмо.
Напиши вступление с интересом к задачам и вежливое завершение. Вступление начни сразу после
приветствия, которое добавит сервис. Вместо названия позиции обязательно напиши [РОЛЬ] ровно один раз,
например «Меня заинтересовала вакансия [РОЛЬ].». В середине оставь отдельную строку [ФАКТЫ].
На её место сервис подставит образование и примеры работ. Не включай личные данные, имена,
цифры, ссылки, подпись, приветствие, названия компаний. Не утверждай ничего о прошлом кандидата,
навыках, достижениях или условиях вакансии. Темы служат только для формулировки интереса.
Без заголовков, разметки и комментариев. Не более двух коротких предложений во вступлении
и одного в завершении. Для краткого стиля — по одному предложению."""


def _topics(text):
    return [label for label, pattern in _TOPICS.items() if re.search(r"\b(?:" + pattern + ")", text, re.IGNORECASE)][:3]


def payload(facts, style, variant, backend: Provider):
    # The only variable content in this request is selected from constants above.
    context = {
        "стиль": _STYLES[style], "акцент": _FOCUS[variant],
        "темы вакансии": _topics(facts["title"] + " " + facts["description"]),
        "темы подготовки": _topics(facts["skills"] + " " + facts["experience"]),
    }
    return {"model": backend.model, "messages": [
        {"role": "system", "content": _PROMPT},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ], "max_tokens": backend.max_tokens, "temperature": 0.6, "stream": False}


def personalize(template, facts, style, variant):
    if not isinstance(template, str) or template.count("[РОЛЬ]") != 1 or template.count("[ФАКТЫ]") != 1:
        raise ValueError
    start, end = (part.strip() for part in template.split("[ФАКТЫ]"))
    if "[РОЛЬ]" not in start or not end or len(template) > (245 if style == "short" else 450):
        raise ValueError
    if re.search(r"[\[\]{}<>@#*_\d]|https?:|www\.|[\x00-\x09\x0b-\x1f]", template.replace("[РОЛЬ]", "").replace("[ФАКТЫ]", "")):
        raise ValueError
    role = "«" + facts["title"].strip("«»\"") + "»"
    if facts["company"]:
        role += " в компании «" + facts["company"].strip("«»\"") + "»"
    main = evidence(facts, style, variant)
    motive = " ".join(facts["motivation"].split())
    if motive and not motive.endswith((".", "!", "?", "…")):
        motive += "."
    text = "\n\n".join(filter(None, ("Здравствуйте!", start.replace("[РОЛЬ]", role), main, motive, end)))
    if len(text) > 1800:
        raise ValueError
    return text


async def generate(facts, style, variant, backend: Provider):
    try:
        # Use the same configuration that was checked against the student's consent.
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=22, connect=5)) as session,
            session.post(backend.endpoint, json=payload(facts, style, variant, backend),
                         headers={"Authorization": "Bearer " + backend.key}, allow_redirects=False) as response,
        ):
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
        return personalize(template, facts, style, variant)
    except (TimeoutError, aiohttp.ClientError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        raise Problem(503, f"Не удалось получить письмо от {backend.name}. Попробуй без ИИ или повтори позже.") from None

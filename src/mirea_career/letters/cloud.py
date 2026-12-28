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
from .composer import compose
from .tasks import task_for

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


_STYLES = {"business": "деловой", "short": "максимально краткий", "natural": "естественный"}
_FOCUS = ("что хочу сделать и зачем", "как проверить результат", "кому поможет результат", "что хочу освоить на практике")
_PROMPT = """Напиши от первого лица фрагмент сопроводительного письма на русском языке.
Покажи интерес к указанной задаче через конкретное действие и его цель. Учитывай акцент и стиль.
Не пересказывай вакансию. Объясни, как подойдёшь к задаче или чем результат поможет команде.
Пиши о намерении, без рассказа о прошлом. Не придумывай факты о кандидате или компании.
Избегай общих комплиментов, клише, обещаний, гендерных окончаний и перечисления навыков.
Если задача не указана, верни только один вежливый вопрос о первой задаче на этой позиции.
Ответ — один абзац до 350 знаков, одно-два предложения, для краткого стиля одно до 150 знаков.
Без приветствия, благодарности, подписи, имён, цифр, ссылок и разметки."""


def payload(facts, style, variant, backend: Provider):
    # No free-form fields, job titles or personal details leave the service.
    context = {
        "стиль": _STYLES[style], "акцент": _FOCUS[variant],
        "задача": task_for(facts, variant),
    }
    return {"model": backend.model, "messages": [
        {"role": "system", "content": _PROMPT},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ], "max_tokens": backend.max_tokens, "temperature": 0.5, "stream": False}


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
    if not task_for(facts, variant) and not line.endswith("?"):
        raise ValueError
    return compose(facts, style, variant, paragraph=line)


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
                delay = response.headers.get("Retry-After", "").strip()
                hint = "Повтори позже."
                if re.fullmatch(r"[1-9][0-9]{0,3}", delay):
                    hint = f"Повтори через {delay} сек."
                raise Problem(503, f"{backend.name} временно ограничил запросы. {hint} Без ИИ можно продолжить сразу.")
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

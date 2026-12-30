"""Common entry point for the web editor and the private Telegram dialog."""
import asyncio
from time import monotonic

from pydantic import ValidationError

from ..cabinet import Cabinet
from ..consultations.errors import Problem
from ..limits import RequestLimit
from ..runtime_logs import emit
from . import cloud
from .composer import compose
from .models import Generate, Read, command
from .storage import Library


class Letters:
    def __init__(self, database):
        self.database = database
        self.reads = RequestLimit(60)
        self.writes = RequestLimit(24)
        self._active = set()
        self._cleanup_due = 0

    @staticmethod
    def ai_info():
        backend = cloud.provider()
        return backend.public() if backend else None

    async def vacancies(self, user):
        self.reads.check(user)
        return await asyncio.to_thread(Cabinet(self.database).vacancies)

    async def section(self, user, section):
        """Only load data used on the current bot screen."""
        self.reads.check(user)
        library = Library(self.database, user)
        return await asyncio.to_thread(library.index, section)

    async def session(self, user):
        return await asyncio.to_thread(Library(self.database, user).session)

    async def set_session(self, user, state):
        await asyncio.to_thread(Library(self.database, user).set_session, state)

    async def consume_confirmation(self, user, token):
        return await asyncio.to_thread(Library(self.database, user).consume_confirmation, token)

    async def handle(self, user, body=None):
        library = Library(self.database, user)
        if body is None:
            self.reads.check(user)
            result = await asyncio.to_thread(library.index)
            ai = self.ai_info()
            return {**result, "cloud": bool(ai), "ai": ai}
        try:
            action = command.validate_python(body)
        except ValidationError:
            raise Problem(422, "Проверь данные вакансии, анкеты и длину текста письма.") from None
        if isinstance(action, Read):
            self.reads.check(user)
            return await asyncio.to_thread(library.read, action)
        self.writes.check(user)
        if not isinstance(action, Generate):
            return await asyncio.to_thread(library.write, action)
        backend = cloud.provider() if action.cloud else None
        if action.cloud and not backend:
            emit("letter.failed", reason="disabled")
            raise Problem(503, "Облачная генерация отключена. Можно составить письмо без ИИ.")
        ai = backend.public() if backend else None
        # A cached client may fetch a fresh provider ID while still showing the old consent.
        if ai and (action.aiId != ai["id"] or action.aiContext != "matches-v1"):
            raise Problem(409, "Настройки ИИ изменились. Открой письма заново и проверь выбранный сервис.")
        if user in self._active or len(self._active) >= 8:
            emit("letter.limit", reason="busy")
            raise Problem(429, "Генерация уже идёт. Попробуй чуть позже.")
        self._active.add(user)
        try:
            facts, bucket = await asyncio.to_thread(library.prepare, action)
            if backend:
                try:
                    text = await cloud.generate(facts, action.style, action.variant, backend)
                except Problem as exc:
                    delay = exc.seconds if isinstance(exc, cloud.Throttled) else None
                    await asyncio.to_thread(library.failed_generation, action.aiId, bucket, delay)
                    raise
            else:
                try:
                    text = await asyncio.to_thread(compose, facts, action.style, action.variant)
                except Exception as exc:
                    emit("letter.failed", reason="local", error=exc)
                    raise
                emit("letter.local")
            return {"title": facts["title"], "company": facts["company"], "style": action.style,
                    "text": text, "source": "cloud" if action.cloud else "local", "ai": ai}
        finally:
            self._active.discard(user)

    async def cleanup(self, _bot):
        if monotonic() >= self._cleanup_due:
            await asyncio.to_thread(self._purge)
            self._cleanup_due = monotonic() + 300
        return False

    def _purge(self):
        with self.database.pool.connection() as db:
            db.execute("DELETE FROM letter_sessions WHERE expires_at<=now()")
            db.execute("DELETE FROM letter_provider_backoff WHERE retry_at <= now()")
            db.execute("DELETE FROM letter_usage WHERE bucket < now() - interval '2 days'")

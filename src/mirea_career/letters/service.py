"""Common entry point for the web editor and the private Telegram dialog."""
import asyncio
from time import monotonic

from pydantic import ValidationError

from ..cabinet import Cabinet
from ..consultations.errors import Problem
from ..limits import RequestLimit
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

    async def vacancies(self, user):
        self.reads.check(user)
        return await asyncio.to_thread(Cabinet(self.database).vacancies)

    async def session(self, user):
        return await asyncio.to_thread(Library(self.database, user).session)

    async def set_session(self, user, state):
        await asyncio.to_thread(Library(self.database, user).set_session, state)

    async def handle(self, user, body=None):
        library = Library(self.database, user)
        if body is None:
            self.reads.check(user)
            result = await asyncio.to_thread(library.index)
            return {**result, "cloud": bool(cloud.api_key())}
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
        if action.cloud and not cloud.api_key():
            raise Problem(503, "GigaChat не подключён. Можно составить письмо без ИИ.")
        if user in self._active or len(self._active) >= 8:
            raise Problem(429, "Генерация уже идёт. Попробуй чуть позже.")
        self._active.add(user)
        try:
            facts = await asyncio.to_thread(library.prepare, action)
            if action.cloud:
                text = await cloud.generate(facts, action.style, action.variant)
            else:
                text = await asyncio.to_thread(compose, facts, action.style, action.variant)
            return {"title": facts["title"], "company": facts["company"], "style": action.style,
                    "text": text, "source": "cloud" if action.cloud else "local"}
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
            db.execute("DELETE FROM letter_usage WHERE bucket < now() - interval '2 days'")

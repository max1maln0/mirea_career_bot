"""Temporary Telegram pilot. Only the production Next.js server crosses the tunnel."""
import argparse
import asyncio
import os
import re
import shutil
from contextlib import AsyncExitStack
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import CallbackQuery, Message
from aiohttp import ClientError, ClientSession, ClientTimeout, web

from mirea_career.api.server import app_for
from mirea_career.bot.__main__ import run_bot
from mirea_career.bot.handlers.start import router
from mirea_career.bot.keyboards import SHOW_ABOUT, SHOW_MAIN, main_keyboard
from mirea_career.config import Settings
from mirea_career.consultations.models import MOSCOW, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.validation import next_bookable

ROOT = Path(__file__).resolve().parent
APP = ROOT / "miniapp"
DATA = ROOT / "data"
STOP = DATA / "pilot.stop"
LOCAL = "http://127.0.0.1:3212"


def add_example(repo):
    if repo.list(0, False):
        return
    today = datetime.now(MOSCOW).date()
    first = next_bookable(today)
    days = [first, next_bookable(first)]
    repo.create(0, Request.model_validate({
        "id": str(uuid4()), "consent": True, "fullName": "Тестова Анна", "phone": "+79991234567",
        "email": "student@example.org", "institute": "ИИТ", "group": "ИКБО-12-25",
        "course": "2 курс", "direction": "09.03.03 Прикладная информатика",
        "topic": "Поиск стажировки", "format": "any",
        "comment": "Учебный пример. Хочу подготовиться к первой стажировке в аналитике. Контакты вымышленные.",
        "intervals": [
            {"date": str(days[0]), "from": "10:00", "to": "12:00"},
            {"date": str(days[1]), "from": "14:00", "to": "15:00"},
        ],
    }))


def child_environment():
    return {key: value for key, value in os.environ.items()
            if key.upper() not in {"BOT_TOKEN", "STAFF_TELEGRAM_IDS", "MINI_APP_URL"}
            and not key.upper().startswith("SMTP_")}


async def stop_process(process):
    if process.returncode is None:
        process.terminate()
        await process.wait()


async def wait_ready(url, process, seconds):
    # The first external page load can take longer than a local startup probe.
    async with ClientSession(timeout=ClientTimeout(total=6 if url == LOCAL else 15)) as http:
        async with asyncio.timeout(seconds):
            while process.returncode is None:
                try:
                    async with http.get(url, allow_redirects=False) as page:
                        if page.status == 200 and "telegram-web-app.js" in await page.text():
                            async with http.get(url + "/api/consultations", headers={"X-Mini-App": "1"},
                                                allow_redirects=False) as api:
                                if api.status == 401 and api.content_type == "application/json":
                                    return
                except (ClientError, TimeoutError):
                    pass
                await asyncio.sleep(1)
    raise RuntimeError("Сервис завершился до проверки готовности.")


async def check_tunnel(url, process, changes):
    """Probe only the small unauthenticated API response while the UI is loading."""
    async with ClientSession(timeout=ClientTimeout(total=12)) as http:
        for attempt in range(3):
            if process.returncode is not None or not changes.empty():
                return
            try:
                async with http.get(url + "/api/consultations", headers={"X-Mini-App": "1"},
                                    allow_redirects=False) as response:
                    if response.status == 401 and response.content_type == "application/json":
                        return
            except (ClientError, TimeoutError):
                pass
            if attempt < 2:
                await asyncio.sleep(2)
    raise RuntimeError("Туннель не ответил на три проверки.")


async def ssh_tunnel(binary, stack):
    tunnel = await asyncio.create_subprocess_exec(
        binary, "-F", "none", "-T", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
        "-o", "IdentityFile=none", "-o", "IdentityAgent=none", "-o", "ForwardAgent=no",
        "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=15",
        "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
        "-o", "StrictHostKeyChecking=accept-new", "-o", "UserKnownHostsFile=data/pilot_known_hosts",
        "-R", "80:127.0.0.1:3212", "nokey@localhost.run", cwd=ROOT, env=child_environment(),
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    stack.push_async_callback(stop_process, tunnel)
    async with asyncio.timeout(40):
        async for line in tunnel.stdout:
            match = re.search(rb"https://[a-z0-9-]+\.(?:app\.)?lhr\.life\b", line)
            if match:
                url = match[0].decode()
                break
            if b"failed" in line.lower() or b"permission denied (" in line.lower():
                print(line.decode(errors="replace").strip()[:200], flush=True)
        else:
            raise RuntimeError("Не удалось получить адрес от localhost.run.")

    changes = asyncio.Queue()

    async def drain():
        async for line in tunnel.stdout:
            match = re.search(rb"https://[a-z0-9-]+\.(?:app\.)?lhr\.life\b", line)
            if match:
                changes.put_nowait(match[0].decode())
        changes.put_nowait(None)

    reader = asyncio.create_task(drain())
    stack.callback(reader.cancel)
    return url, tunnel, changes


class PilotLink:
    """Inject the currently verified URL into each menu without restarting polling."""

    def __init__(self, settings):
        self.settings = settings
        self.url = None
        self.menus = {}
        self.changed = asyncio.Event()

    async def __call__(self, handler, event, data):
        if not self.url:
            await event.answer("Стенд переподключается. Повтори /start через несколько секунд.")
            return
        url = self.url
        data["settings"] = replace(self.settings, mini_app_url=url)
        result = await handler(event, data)
        if isinstance(event, CallbackQuery):
            message = event.message
            if isinstance(message, Message) and event.data == SHOW_ABOUT:
                current = self.menus.get(message.chat.id)
                if current and current[0] == message.message_id:
                    self.menus.pop(message.chat.id)
                return result
            if event.data != SHOW_MAIN:
                return result
        else:
            message = result
        if isinstance(message, Message) and message.chat.type == "private":
            self.menus[message.chat.id] = (message.message_id, url, data["bot"])
            if self.url != url:
                self.changed.set()
        return result

    async def refresh_menus(self):
        # Only edit keyboards created during this run. Never send a new message.
        while True:
            await self.changed.wait()
            self.changed.clear()
            for chat, entry in list(self.menus.items()):
                message_id, previous, bot = entry
                url = self.url
                if not url or previous == url or self.menus.get(chat) != entry:
                    continue
                try:
                    await bot.edit_message_reply_markup(
                        chat_id=chat, message_id=message_id,
                        reply_markup=main_keyboard(url, staff=chat in self.settings.staff_ids),
                        request_timeout=5,
                    )
                except (TelegramBadRequest, TelegramForbiddenError):
                    if self.menus.get(chat) == entry:
                        self.menus.pop(chat)
                    continue
                except (TelegramAPIError, TimeoutError) as error:
                    await asyncio.sleep(error.retry_after if isinstance(error, TelegramRetryAfter) else 5)
                    self.changed.set()
                    break
                if self.menus.get(chat) == entry:
                    self.menus[chat] = (message_id, url, bot)
                await asyncio.sleep(0.1)

    async def maintain(self, binary, username):
        while True:
            stage = "получение адреса"
            try:
                async with AsyncExitStack() as stack:
                    url, tunnel, changes = await ssh_tunnel(binary, stack)
                    while url:
                        if url == self.url:
                            stage = "проверка работающего туннеля"
                            await check_tunnel(url, tunnel, changes)
                        else:
                            stage = "первое открытие миниаппы"
                            await wait_ready(url, tunnel, 45)
                            self.url = url
                            self.changed.set()
                            print(f"HTTPS {url} | Telegram https://t.me/{username} /start", flush=True)
                        try:
                            updated = await asyncio.wait_for(changes.get(), timeout=20)
                        except TimeoutError:
                            continue
                        if updated != url:
                            self.url = None
                            url = updated
            except (TimeoutError, RuntimeError, OSError, ClientError) as exc:
                print(f"Туннель недоступен ({stage}, {type(exc).__name__}). Повторяю подключение.", flush=True)
            finally:
                self.url = None
            await asyncio.sleep(2)


async def wait_stop():
    while not STOP.exists():
        await asyncio.sleep(1)


async def launch(example):
    settings = Settings.load()
    binary = shutil.which("ssh")
    node = shutil.which("node")
    if not node or not binary or not (APP / ".next/BUILD_ID").exists():
        raise SystemExit("Нужны node, ssh и npm.cmd --prefix miniapp run build.")
    async with Bot(token=settings.bot_token) as bot:
        me = await bot.get_me()
        if (await bot.get_webhook_info()).url:
            raise SystemExit("Для бота уже настроен webhook.")
    repo = ConsultationRepository(DATA / "pilot.sqlite3")
    link = PilotLink(settings)
    runner = web.AppRunner(app_for(repo, settings.bot_token, settings.staff_ids, pilot=True, notify=True,
                                   consultant=settings.consultant, app_url=lambda: link.url), access_log=None)
    async with AsyncExitStack() as stack:
        await runner.setup()
        stack.push_async_callback(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 8010).start()
        STOP.unlink(missing_ok=True)
        if example:
            add_example(repo)
        frontend = await asyncio.create_subprocess_exec(
            node, "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", "3212", cwd=APP,
            env=child_environment(),
        )
        stack.push_async_callback(stop_process, frontend)
        await wait_ready(LOCAL, frontend, 20)
        router.message.middleware(link)
        router.callback_query.middleware(link)
        tasks = [asyncio.create_task(coro) for coro in (
            run_bot(settings), frontend.wait(), link.maintain(binary, me.username),
            link.refresh_menus(), wait_stop(),
        )]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--example", action="store_true", help="Create one fictitious request on first use")
    parser.add_argument("--stop", action="store_true", help="Stop the pilot started from this checkout")
    args = parser.parse_args()
    if args.stop:
        DATA.mkdir(exist_ok=True)
        STOP.touch()
    else:
        try:
            asyncio.run(launch(args.example))
        except KeyboardInterrupt:
            pass
        except TimeoutError:
            raise SystemExit("Стенд не ответил вовремя. Проверьте сеть и повторите запуск.") from None
        except OSError as exc:
            if exc.errno in (98, 10048):
                raise SystemExit("Порт занят. Проверьте, не запущен ли уже стенд или API.") from None
            raise

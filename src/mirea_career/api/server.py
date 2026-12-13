import asyncio
import json
import re
import sqlite3
from collections.abc import Set as AbstractSet
from uuid import UUID

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile
from aiohttp import web
from pydantic import ValidationError

from mirea_career.consultations.archive import MIME, registry
from mirea_career.consultations.reporting import Export, Filters, Report
from mirea_career.events import Events
from mirea_career.cabinet import Cabinet, ProfileEdit, Vacancy
from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.schedule import ScheduleEdit, update_schedule
from mirea_career.consultations.resume import MAX_BODY, decode_resume
from mirea_career.consultations.validation import MESSAGES
from mirea_career.notifications import enable_notifications

from .auth import authenticate
from .limits import RequestLimit


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def reject_constant(value):
    raise ValueError("invalid JSON number")


async def read_json(req):
    if "Content-Encoding" in req.headers:
        raise Problem(415, "Сжатие запросов не поддерживается.")
    if req.content_length is not None and req.content_length > req.client_max_size:
        raise Problem(413, "Слишком большой запрос.")
    if req.content_type != "application/json" or (req.charset or "utf-8").lower() != "utf-8":
        raise Problem(415, "Ожидается JSON в кодировке UTF-8.")
    async with asyncio.timeout(30 if req.path in ("/events", "/resume") else 8):
        raw = await req.read()
    # Large bodies are only for base64 uploads. Bound JSON container allocation
    # before parsing a payload made up of millions of tiny arrays or fields.
    if len(raw) > 32768 and sum(raw.count(c) for c in (b"[", b"{", b",")) > 32768:
        raise Problem(413, "Слишком сложная структура запроса.")
    body = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)
    return body


def compact_json(body):
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


@web.middleware
async def private_response(request, handler):
    response = await handler(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def app_for(store: ConsultationRepository, token: str, staff_ids: AbstractSet[int], *, demo=False, demo_staff=False, pilot=False, notify=False,
            consultant=None, app_url=None):
    if demo and (token or staff_ids):
        raise ValueError("Demo cannot use Telegram credentials")
    if demo_staff and not demo:
        raise ValueError("Staff simulation requires demo mode")
    if not demo and not token:
        raise ValueError("BOT_TOKEN required")

    events = Events(store.path)
    cabinet = Cabinet(store.path)
    exports = RequestLimit(5)
    uploads = RequestLimit(12)
    parsing = asyncio.Semaphore(2)
    reads = RequestLimit(120)
    writes = RequestLimit(60)

    async def handle(req: web.Request):
        try:
            for name in ("Host", "X-Mini-App", "X-Telegram-Init-Data", "Content-Type"):
                if len(req.headers.getall(name, [])) > 1:
                    raise Problem(400, "Повторяющийся заголовок.")
            if not re.fullmatch(r"(127\.0\.0\.1|localhost)(:[0-9]{1,5})?", req.headers.get("Host", "")):
                raise Problem(403, "Нет доступа.")
            if req.headers.get("X-Mini-App") != "1" or "Origin" in req.headers:
                raise Problem(403, "Нет доступа.")
            if demo:
                user = 2 if demo_staff else 1
                staff = demo_staff
            else:
                user = authenticate(token, req.headers.get("X-Telegram-Init-Data", ""))
                staff = user in staff_ids
            (reads if req.method == "GET" else writes).check(user)
            # A client may assert its expected role, never select it.
            expected = req.query.getall("staff", [])
            if expected and expected != [str(int(staff))]:
                raise Problem(403, "Этот раздел недоступен для вашей роли.")
            keys = req.query.getall("id", [])
            key = keys[0] if keys else None
            if len(keys) > 1 or (key is not None and str(UUID(key)) != key):
                raise Problem(400, "Некорректный номер заявки.")
            if req.path == "/resume":
                if req.method == "GET":
                    if not key:
                        raise Problem(400, "Укажите заявку.")
                    content = await asyncio.to_thread(store.resume, user, staff, key)
                    return web.Response(body=content, content_type="application/pdf", headers={
                        "Content-Disposition": 'attachment; filename="resume.pdf"',
                        "Content-Security-Policy": "sandbox",
                    })
                if staff or key:
                    raise Problem(403, "Прикрепить резюме можно только при подаче заявки.")
                uploads.check(user)
                async with parsing:
                    body = await read_json(req.clone(client_max_size=MAX_BODY))
                    if not isinstance(body, dict):
                        raise Problem(400, "Некорректный запрос.")
                    encoded = body.pop("resume", None)
                    request = Request.model_validate(body)
                    try:
                        pdf = await asyncio.to_thread(decode_resume, encoded)
                    except Problem as exc:
                        if exc.status != 422:
                            raise
                        return web.json_response({"error": str(exc), "fields": {"resume": str(exc)}}, status=422)
                    result = await asyncio.to_thread(store.create, user, request, pdf)
                return web.json_response(result)
            if req.path == "/vacancies":
                if not staff:
                    raise Problem(403, "Доступ только для сотрудников.")
                if req.method == "GET":
                    return web.json_response(await asyncio.to_thread(cabinet.vacancies))
                vacancy = Vacancy.model_validate(await read_json(req))
                return web.json_response(await asyncio.to_thread(cabinet.save_vacancy, vacancy))
            if req.path == "/schedule":
                if not staff:
                    raise Problem(403, "Управление расписанием доступно только сотрудникам.")
                edit = ScheduleEdit.model_validate(await read_json(req))
                result = await asyncio.to_thread(update_schedule, store.path, edit, "telegram" in store.channels)
                return web.json_response(result, status=409 if "impact" in result else 200)
            if req.path == "/profile":
                if staff:
                    raise Problem(403, "Доступ только для студентов.")
                update = ProfileEdit.model_validate(await read_json(req))
                return web.json_response(await asyncio.to_thread(cabinet.update, user, update))
            if req.path == "/archive":
                if not staff:
                    raise Problem(403, "Выгрузка доступна только сотрудникам.")
                periods = req.query.getall("period", ["all"])
                if len(periods) != 1 or not re.fullmatch(r"all|unknown|[1-9][0-9]{3}", periods[0]):
                    raise Problem(400, "Некорректный период.")
                period = periods[0]
                if req.method == "POST" and "period" not in req.query:
                    body = await read_json(req)
                    if not isinstance(body, dict) or "mode" not in body:
                        raise Problem(403, "Укажите способ получения отчёта.")
                    export = Export.model_validate(body)
                else:
                    # Existing year-only links and older bot clients.
                    filters = (Filters(start=period + "-01-01", end=period + "-12-31")
                               if period.isdigit() else Filters(undated=period == "unknown"))
                    export = Export(mode="telegram" if req.method == "POST" else "download", filters=filters)
                if export.mode == "telegram" and (demo or not notify):
                    raise Problem(403, "Получение в Telegram доступно только в боте.")
                if export.mode != "preview":
                    exports.check(user)
                selection = await asyncio.to_thread(Report, store.path, export.filters, export.revision)
                if export.mode == "preview":
                    return web.json_response(selection.preview(export.offset))
                report = await asyncio.to_thread(registry, selection, include_registry=export.includeRegistry)
                if export.filters.start:
                    period = f"{export.filters.start}_{export.filters.end}"
                else:
                    period = "unknown" if export.filters.undated else "all"
                scope = "registry" if export.includeRegistry else "statistics"
                filename = f"consultations-{scope}-{period}.xlsx"
                if export.mode == "telegram":
                    # Only the authenticated staff member can request their own private copy.
                    try:
                        async with Bot(token=token) as bot:
                            document = BufferedInputFile(report, filename=filename)
                            await bot.send_document(user, document, protect_content=True, request_timeout=20)
                    except (TelegramAPIError, TimeoutError) as exc:
                        raise Problem(502, "Не удалось отправить файл. Попробуйте скачать его напрямую.") from exc
                    return web.json_response({"sent": True})
                return web.Response(body=report, content_type=MIME, headers={
                    "Content-Disposition": f'attachment; filename="{filename}"'
                })
            if req.path == "/events" and req.method == "GET":
                if key:
                    image = await asyncio.to_thread(events.image, key, staff)
                    return web.Response(body=image, content_type="image/webp")
                result = await asyncio.to_thread(events.list, staff)
            elif req.method == "GET" and key:
                if not staff:
                    raise Problem(403, "Доступ только для сотрудников.")
                result = await asyncio.to_thread(store.staff_detail, key)
            elif req.method == "GET":
                result = {"role": "staff" if staff else "student", "demo": demo, "pilot": pilot,
                          "channels": list(store.channels)}
                if staff:
                    result.update(await asyncio.to_thread(store.staff_inbox, req.query.get("revision")))
                    return web.Response(body=await asyncio.to_thread(compact_json, result),
                                        content_type="application/json", charset="utf-8")
                else:
                    result["items"] = await asyncio.to_thread(store.list, user, False)
                    result["profile"] = await asyncio.to_thread(cabinet.profile, user)
                    result["closures"] = await asyncio.to_thread(store.closures)
            else:
                if req.path == "/events":
                    if not staff:
                        raise Problem(403, "Публикация доступна только сотрудникам.")
                    req = req.clone(client_max_size=1_450_000)
                body = await read_json(req)
                if req.path == "/events":
                    result = await asyncio.to_thread(events.save, body)
                elif key:
                    change = Change.model_validate(body)
                    result = await asyncio.to_thread(store.change, user, staff, key, change)
                elif not staff:
                    result = await asyncio.to_thread(store.create, user, Request.model_validate(body))
                else:
                    raise Problem(403, "Сотрудник не может создавать заявки студента.")
            return web.json_response(result)
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({"error": "Слишком большой запрос."}, status=413)
        except TimeoutError:
            return web.json_response({"error": "Время ожидания истекло."}, status=408)
        except sqlite3.Error:
            return web.json_response({"error": "База временно недоступна. Повторите позже."}, status=503)
        except Problem as exc:
            return web.json_response({"error": str(exc)}, status=exc.status)
        except ValidationError as exc:
            if req.path == "/schedule":
                return web.json_response({"error": "Выберите рабочую дату и непересекающиеся интервалы."}, status=422)
            errors = {}
            for issue in exc.errors(include_input=False):
                location = issue["loc"]
                if req.path == "/profile" and location[:1] == ("data",):
                    location = location[1:]
                field = next(iter(location), "")
                if field in MESSAGES:
                    errors[field] = MESSAGES[field]
            fallback = {"/vacancies": "Проверьте поля вакансии и HTTPS-ссылку для отклика.",
                        "/profile": "Проверь данные профиля и согласие на обработку данных."}
            message = next(iter(errors.values()), fallback.get(req.path, "Проверьте данные заявки."))
            return web.json_response({"error": message, "fields": errors}, status=422)
        except (ValueError, RecursionError):
            return web.json_response({"error": "Некорректный запрос."}, status=400)

    app = web.Application(client_max_size=32768, middlewares=[private_response],
                          handler_args={"auto_decompress": False})
    if notify and not demo:
        if consultant is not None and consultant not in staff_ids:
            raise ValueError("Консультанту нужен доступ к кабинету.")
        store.consultant = consultant if consultant is not None else (next(iter(staff_ids)) if len(staff_ids) == 1 else None)
        enable_notifications(app, store, token, app_url)
    app.router.add_post("/resume", handle)
    app.router.add_get("/resume", handle, allow_head=False)
    app.router.add_post("/profile", handle)
    app.router.add_post("/schedule", handle)
    app.router.add_get("/vacancies", handle, allow_head=False)
    app.router.add_post("/vacancies", handle)
    app.router.add_post("/archive", handle)
    app.router.add_get("/archive", handle, allow_head=False)
    app.router.add_get("/events", handle, allow_head=False)
    app.router.add_post("/events", handle)
    app.router.add_get("/consultations", handle, allow_head=False)
    app.router.add_post("/consultations", handle)
    return app

import asyncio
import json
import re
from collections.abc import Set as AbstractSet
from contextvars import copy_context
from threading import Lock
from time import monotonic
from uuid import UUID

from aiohttp import web
from psycopg import Error as DatabaseError
from pydantic import ValidationError

from mirea_career.cabinet import Cabinet, ProfileEdit, Vacancy
from mirea_career.consultations.archive import MIME, filename
from mirea_career.consultations.attachment_quota import AttachmentLimit
from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change, Request
from mirea_career.consultations.report_delivery import Reports, enqueue, status
from mirea_career.consultations.reporting import Export, Filters, preview
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.resume import MAX_BODY, decode_resume
from mirea_career.consultations.schedule import ScheduleEdit, update_schedule
from mirea_career.consultations.validation import MESSAGES
from mirea_career.events import Events
from mirea_career.letters.service import Letters
from mirea_career.limits import RequestLimit
from mirea_career.notifications import enable_notifications
from mirea_career.resume_builder.encryption import EncryptedDataError
from mirea_career.runtime_logs import elapsed, emit, operation, start_summaries
from mirea_career.workers import DeliveryWorkers

from .auth import authenticate


_cover_slot = Lock()


def _cover_finished(job):
    _cover_slot.release()
    if not job.cancelled():
        job.exception()  # Observe failures even when the HTTP client has gone away.


async def _save_event(events, body):
    if not isinstance(body, dict) or not body.get("photo"):
        return await asyncio.to_thread(events.save, body)
    if not _cover_slot.acquire(blocking=False):
        raise Problem(429, "Уже обрабатывается другая афиша. Повторите сохранение через несколько секунд.")
    try:
        job = asyncio.get_running_loop().run_in_executor(None, copy_context().run, events.save, body)
    except BaseException:
        _cover_slot.release()
        raise
    # Cancelling the HTTP handler cannot stop an already running image conversion.
    job.add_done_callback(_cover_finished)
    return await asyncio.shield(job)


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
    with operation() as request_id:
        started = monotonic()
        failure = None
        try:
            response = await handler(request)
        except web.HTTPException:
            raise
        except (DatabaseError, EncryptedDataError) as exc:
            failure = exc
            response = web.json_response({"error": "База временно недоступна. Повторите позже."}, status=503)
        except Exception as exc:
            failure = exc
            response = web.json_response({"error": "Внутренняя ошибка сервера."}, status=500)
        status = response.status
        duration = elapsed(started)
        details = {"route": request.path.lstrip("/"), "method": request.method,
                   "action": request.get("change"), "duration_ms": duration, "status": status}
        if isinstance(failure, EncryptedDataError):
            emit("data.decrypt", **details)
        elif isinstance(failure, DatabaseError):
            emit("db.failed", error=failure, **details)
        elif status in (401, 403, 408, 429):
            event = {401: "api.auth", 403: "api.denied", 408: "api.timeout", 429: "api.limit"}[status]
            emit(event, **details)
        elif request.path == "/letters" and status == 503:
            pass  # The provider or cooldown decision already produced a more specific event.
        elif status >= 500:
            emit("api.unhealthy" if request.path == "/health" else "api.failed", error=failure, **details)
        elif duration >= (20000 if request.path == "/letters" else 2000):
            emit("api.slow", **details)
        response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def app_for(store: ConsultationRepository, token: str, staff_ids: AbstractSet[int], *,
            notify=False, consultant=None, app_url=None):
    if not token:
        raise ValueError("BOT_TOKEN required")

    events = Events(store.database)
    cabinet = Cabinet(store.database)
    letters = Letters(store.database)
    reports = Reports(store.database, staff_ids)
    workers = DeliveryWorkers()
    exports = RequestLimit(5)
    uploads = RequestLimit(12)
    parsing = asyncio.Semaphore(2)
    reads = RequestLimit(120)
    writes = RequestLimit(60)

    async def health(_request: web.Request):
        try:
            ready = workers.healthy() and await asyncio.to_thread(store.ready)
        except (DatabaseError, TimeoutError):
            ready = False
        return web.Response(status=204 if ready else 503)

    async def handle(req: web.Request):
        original = req  # Upload handlers may replace req with a size-limited clone.
        try:
            for name in ("Host", "X-Mini-App", "X-Telegram-Init-Data", "Content-Type"):
                if len(req.headers.getall(name, [])) > 1:
                    raise Problem(400, "Повторяющийся заголовок.")
            host = req.headers.get("Host", "")
            if host != "api:8010" and not re.fullmatch(r"(127\.0\.0\.1|localhost)(:[0-9]{1,5})?", host):
                raise Problem(403, "Нет доступа.")
            if req.headers.get("X-Mini-App") != "1" or "Origin" in req.headers:
                raise Problem(403, "Нет доступа.")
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
            if req.path == "/letters":
                if staff or key:
                    raise Problem(403, "Письма доступны только владельцу студенческого кабинета.")
                if req.method == "GET" and req.query.get("section") == "profile":
                    return web.json_response(await letters.section(user, "profile"))
                body = None
                if req.method == "POST":
                    body = await read_json(req)
                    if not isinstance(body, dict):
                        raise Problem(400, "Проверь данные письма.")
                return web.json_response(await letters.handle(user, body))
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
                    original["change"] = "create"
                    result = await asyncio.to_thread(store.create, user, request, pdf)
                return web.json_response(result)
            if req.path == "/vacancies":
                if req.method == "GET":
                    return web.json_response(await asyncio.to_thread(cabinet.vacancies, staff))
                if not staff:
                    raise Problem(403, "Публикация доступна только сотрудникам.")
                vacancy = Vacancy.model_validate(await read_json(req))
                return web.json_response(await asyncio.to_thread(cabinet.save_vacancy, vacancy))
            if req.path == "/schedule":
                if not staff:
                    raise Problem(403, "Управление расписанием доступно только сотрудникам.")
                edit = ScheduleEdit.model_validate(await read_json(req))
                result = await asyncio.to_thread(update_schedule, store.database, edit, "telegram" in store.channels)
                return web.json_response(result, status=409 if "impact" in result else 200)
            if req.path == "/profile":
                if staff:
                    raise Problem(403, "Доступ только для студентов.")
                update = ProfileEdit.model_validate(await read_json(req))
                return web.json_response(await asyncio.to_thread(cabinet.update, user, update))
            if req.path == "/archive":
                if not staff:
                    raise Problem(403, "Выгрузка доступна только сотрудникам.")
                if key:
                    if req.method != "GET":
                        raise Problem(400, "Недопустимый запрос статуса отчёта.")
                    return web.json_response(await asyncio.to_thread(status, store.database, user, key))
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
                if export.mode == "telegram" and not notify:
                    raise Problem(403, "Получение в Telegram доступно только в боте.")
                if export.mode != "preview":
                    exports.check(user)
                if export.mode == "preview":
                    async with reports.previews:
                        return web.json_response(await asyncio.to_thread(preview, store.database, export))
                if export.mode == "telegram":
                    job = await asyncio.to_thread(enqueue, store.database, user, export)
                    return web.json_response(job, status=202)
                if reports.workbook.locked():
                    raise Problem(429, "Уже формируется отчёт. Повторите позже или выберите отправку в Telegram.")
                report = await reports.build(export)
                return web.Response(body=report, content_type=MIME, headers={
                    "Content-Disposition": f'attachment; filename="{filename(export)}"'
                })
            if req.path == "/events" and req.method == "GET":
                if key:
                    image = await asyncio.to_thread(events.image, key, staff)
                    return web.Response(body=image, content_type="image/webp")
                result = await asyncio.to_thread(events.list, staff, req.query.get("revision"))
            elif req.method == "GET" and key:
                if not staff:
                    raise Problem(403, "Доступ только для сотрудников.")
                result = await asyncio.to_thread(store.staff_detail, key)
            elif req.method == "GET":
                result = {"role": "staff" if staff else "student",
                          "channels": list(store.channels)}
                known = req.query.get("revision")
                if staff:
                    result.update(await asyncio.to_thread(store.staff_inbox, known))
                else:
                    result.update(await asyncio.to_thread(store.student_inbox, user, known))
                return web.Response(body=await asyncio.to_thread(compact_json, result),
                                    content_type="application/json", charset="utf-8")
            else:
                if req.path == "/events":
                    if not staff:
                        raise Problem(403, "Публикация доступна только сотрудникам.")
                    req = req.clone(client_max_size=1_450_000)
                body = await read_json(req)
                if req.path == "/events":
                    result = await _save_event(events, body)
                elif key:
                    change = Change.model_validate(body)
                    original["change"] = change.action
                    result = await asyncio.to_thread(store.change, user, staff, key, change)
                elif not staff:
                    original["change"] = "create"
                    result = await asyncio.to_thread(store.create, user, Request.model_validate(body))
                else:
                    raise Problem(403, "Сотрудник не может создавать заявки студента.")
            return web.json_response(result)
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({"error": "Слишком большой запрос."}, status=413)
        except TimeoutError:
            return web.json_response({"error": "Время ожидания истекло."}, status=408)
        except AttachmentLimit as exc:
            return web.json_response({"error": str(exc), "fields": {"resume": str(exc)}}, status=exc.status)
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
                if location == ("appointment", "location"):
                    field = "location"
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
    async def diagnostics(_app):
        start_summaries()

    app.on_startup.append(diagnostics)
    if notify:
        if consultant is not None and consultant not in staff_ids:
            raise ValueError("Консультанту нужен доступ к кабинету.")
        store.consultant = consultant if consultant is not None else (next(iter(staff_ids)) if len(staff_ids) == 1 else None)
        enable_notifications(workers, store, app_url)
        workers.add("reports", reports.deliver, max_idle=600)
        workers.add("letter_cleanup", letters.cleanup, max_idle=600)
        workers.enable(app, token)
    app.router.add_get("/health", health)
    app.router.add_get("/letters", handle, allow_head=False)
    app.router.add_post("/letters", handle)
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

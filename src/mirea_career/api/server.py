import asyncio
import json
import re
import sqlite3
from collections.abc import Set as AbstractSet

from aiohttp import web
from pydantic import ValidationError

from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.validation import MESSAGES

from .auth import authenticate


def app_for(store: ConsultationRepository, token: str, staff_ids: AbstractSet[int], *, demo=False, demo_staff=False, pilot=False):
    if demo and (token or staff_ids):
        raise ValueError("Demo cannot use Telegram credentials")
    if demo_staff and not demo:
        raise ValueError("Staff simulation requires demo mode")
    if not demo and not token:
        raise ValueError("BOT_TOKEN required")

    async def handle(req: web.Request):
        try:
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
            # A client may assert its expected role, never select it.
            expected = req.query.getall("staff", [])
            if expected and expected != [str(int(staff))]:
                raise Problem(403, "Этот раздел недоступен для вашей роли.")
            if req.method == "GET" and req.query.get("id"):
                if not staff:
                    raise Problem(403, "Доступ только для сотрудников.")
                result = await asyncio.to_thread(store.staff_detail, req.query["id"])
            elif req.method == "GET":
                items = await asyncio.to_thread(store.list, user, staff)
                result = {"items": items, "role": "staff" if staff else "student", "demo": demo, "pilot": pilot}
            else:
                if req.content_type != "application/json" or (req.charset or "utf-8").lower() != "utf-8":
                    raise Problem(415, "Ожидается JSON в кодировке UTF-8.")
                body = json.loads((await req.read()).decode("utf-8"))
                key = req.query.get("id")
                if key:
                    change = Change.model_validate(body)
                    result = await asyncio.to_thread(store.change, user, staff, key, change)
                elif not staff:
                    result = await asyncio.to_thread(store.create, user, Request.model_validate(body))
                else:
                    raise Problem(403, "Сотрудник не может создавать заявки студента.")
            return web.json_response(result, headers={"Cache-Control": "no-store"})
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({"error": "Слишком большой запрос."}, status=413)
        except sqlite3.OperationalError:
            return web.json_response({"error": "База временно недоступна. Повторите позже."}, status=503)
        except Problem as exc:
            return web.json_response({"error": str(exc)}, status=exc.status)
        except ValidationError as exc:
            errors = {}
            for issue in exc.errors(include_input=False):
                field = next(iter(issue["loc"]), "")
                if field in MESSAGES:
                    errors[field] = MESSAGES[field]
            message = next(iter(errors.values()), "Проверьте данные заявки.")
            return web.json_response({"error": message, "fields": errors}, status=422)
        except (ValueError, RecursionError):
            return web.json_response({"error": "Некорректный запрос."}, status=400)

    app = web.Application(client_max_size=32768)
    app.router.add_get("/consultations", handle, allow_head=False)
    app.router.add_post("/consultations", handle)
    return app

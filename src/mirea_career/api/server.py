import asyncio
import json
import re
import sqlite3
import time
from urllib.parse import parse_qsl

from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web
from pydantic import ValidationError

from .models import Change, Request
from .store import Problem, Store


def authenticate(token: str, raw: str) -> int:
    try:
        fields = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=32)
        if len(dict(fields)) != len(fields) or any("\n" in k or "\n" in v for k, v in fields):
            raise ValueError("ambiguous init data")
        data = safe_parse_webapp_init_data(token, raw)
        age = time.time() - data.auth_date.timestamp()
        if data.user and 0 < data.user.id < 2**53 and -30 <= age <= 3600:
            return data.user.id
    except (ValueError, OverflowError, RecursionError):
        pass
    raise Problem(401, "Откройте мини-приложение заново через Telegram.")


def app_for(store: Store, token: str, staff_ids: set[int], *, demo=False, demo_staff=False):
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
                result = {"items": items, "role": "staff" if staff else "student", "demo": demo}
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
            labels = {"phone": "Проверьте номер телефона.", "email": "Проверьте почту.",
                      "fullName": "Укажите ФИО.", "appointment": "Проверьте дату, время и место встречи.",
                      "intervals": "Проверьте интервалы. Выберите от одного до трёх будущих вариантов."}
            field = next(iter(exc.errors(include_input=False)[0]["loc"]), "")
            return web.json_response({"error": labels.get(field, "Проверьте данные заявки.")}, status=422)
        except (ValueError, RecursionError):
            return web.json_response({"error": "Некорректный запрос."}, status=400)

    app = web.Application(client_max_size=32768)
    app.router.add_get("/consultations", handle, allow_head=False)
    app.router.add_post("/consultations", handle)
    return app

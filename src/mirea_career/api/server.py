import asyncio
import time

from aiohttp import web
from aiogram.utils.web_app import safe_parse_webapp_init_data
from pydantic import ValidationError

from .models import Change, Request
from .store import Problem, Store


def authenticate(token: str, raw: str) -> int:
    try:
        data = safe_parse_webapp_init_data(token, raw)
        age = time.time() - data.auth_date.timestamp()
        if data.user and -30 <= age <= 3600:
            return data.user.id
    except (ValueError, OverflowError, RecursionError):
        pass
    raise Problem(401, "Откройте мини-приложение заново через Telegram.")


def app_for(store: Store, token: str, staff_ids: set[int], *, demo=False):
    if not demo and not token:
        raise ValueError("BOT_TOKEN required")

    async def handle(req: web.Request):
        try:
            if req.headers.get("X-Mini-App") != "1":
                raise Problem(403, "Нет доступа.")
            user = 1 if demo else authenticate(token, req.headers.get("X-Telegram-Init-Data", ""))
            staff = req.query.get("staff") == "1"
            allowed = demo or user in staff_ids
            if staff and not allowed:
                raise Problem(403, "Доступ только для сотрудников.")
            if req.method == "GET":
                items = await asyncio.to_thread(store.list, user, staff)
                result = {"items": items, "canManage": allowed, "demo": demo}
            else:
                body = await req.json()
                key = req.query.get("id")
                if key:
                    change = Change.model_validate(body)
                    result = await asyncio.to_thread(store.change, user, staff, key, change)
                elif not staff:
                    result = await asyncio.to_thread(store.create, user, Request.model_validate(body))
                else:
                    raise Problem(400, "Выберите заявку.")
            return web.json_response(result, headers={"Cache-Control": "no-store"})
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

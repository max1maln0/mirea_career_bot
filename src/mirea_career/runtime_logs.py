"""Closed-schema service diagnostics. Never format messages, arguments or tracebacks."""
import asyncio
import json
import logging
import os
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from time import monotonic
from uuid import uuid4

_log = logging.getLogger("mirea_career.events")
_log.addHandler(logging.NullHandler())
_request = ContextVar("request_id", default=None)
_LEVELS = {name: getattr(logging, name) for name in ("DEBUG", "INFO", "WARNING", "ERROR")}
_EVENTS = {
    logging.DEBUG: set("bot.callback_expired resume.keyboard notice.expired letter.local".split()),
    logging.INFO: set("""
        service.start service.stop db.migrated ai.generated notice.recovered report.recovered worker.recovered
    """.split()),
    logging.WARNING: set("""
        ai.throttled ai.cooldown ai.http ai.timeout ai.transport ai.invalid ai.rejected letter.limit
        letter.delivery resume.delivery resume.preview_state notice.update notice.retry notice.rejected
        digest.rejected digest.retry report.retry report.notice api.slow api.timeout api.denied api.limit
        api.auth db.slow worker.slow attachment.low_space attachment.full
    """.split()),
    logging.ERROR: set("""
        service.failed db.connect db.migration db.failed data.decrypt api.failed api.unhealthy bot.failed
        letter.failed letter.dialog resume.failed resume.preview resume.render notice.failed notice.invalid_link
        report.failed worker.failed worker.stalled
    """.split()),
}
_EVENT_LEVEL = {event: level for level, events in _EVENTS.items() for event in events}
_LABELS = {
    "route": set("consultations archive resume letters events vacancies profile schedule health".split()),
    "method": {"GET", "POST"},
    "action": set("create cancel accept times confirm offer link result".split()),
    "worker": set("telegram smtp reports letter_cleanup notice-cards".split()),
    "channel": {"telegram", "email"},
    "model": {"gigachat_4_preview", "gigachat_3_5_ultra", "compatible"},
    "reason": set("""
        minute day shared personal busy retry_header default_delay access http length
        oversize response local disabled telegram database asyncio library aiohttp
    """.split()),
    "stage": set("snapshot calendar edit migration pdf docx layout".split()),
}
_NUMBERS = {"status": 599, "duration_ms": 86_400_000, "retry_after_s": 86_400, "attempt": 10000}
_PROVIDER_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", re.I)
_ERRORS = set("""
    ValueError TypeError KeyError IndexError RuntimeError OSError TimeoutError ConnectionError
    EncryptedDataError ValidationError ClientError TelegramAPIError TelegramForbiddenError
    TelegramBadRequest TelegramNetworkError TelegramRetryAfter TelegramUnauthorizedError
    OperationalError PoolTimeout LockNotAvailable IntegrityError DatabaseError
""".split())


def elapsed(start):
    return max(0, int((monotonic() - start) * 1000))


@contextmanager
def operation():
    token = _request.set(uuid4().hex)
    try:
        yield _request.get()
    finally:
        _request.reset(token)


def _error_name(error):
    return next((cls.__name__ for cls in type(error).__mro__ if cls.__name__ in _ERRORS), "unexpected")


class _Event(dict):
    """Only allowlisted fields reach logging, even if another handler is installed."""


def emit(event, *, error=None, **fields):
    level = _EVENT_LEVEL.get(event)
    if not level or not _log.isEnabledFor(level):
        return
    safe = _Event(event=event)
    if error is not None:
        safe["error"] = _error_name(error)
    for key, value in fields.items():
        if key in _LABELS and type(value) is str and value in _LABELS[key]:
            safe[key] = value
        elif key in _NUMBERS and type(value) is int and 0 <= value <= _NUMBERS[key]:
            safe[key] = value
        elif (key == "provider_id" and event.startswith("ai.") and type(value) is str
              and _PROVIDER_ID.fullmatch(value)):
            safe[key] = value
    _log.log(level, event, extra={"diagnostic": safe})


def _library(record):
    source = {"aiogram": "telegram", "psycopg": "database", "psycopg_pool": "database",
              "asyncio": "asyncio", "aiohttp": "aiohttp"}.get(record.name.split(".")[0], "library")
    result = {"event": "library.error" if record.levelno >= logging.ERROR else "library.warning",
              "reason": source}
    if record.exc_info and record.exc_info[1] is not None:
        result["error"] = _error_name(record.exc_info[1])
    return result


class _Diagnostics(logging.Handler):
    """Logging holds the handler lock across emit, including calls from pool threads."""

    def __init__(self, service, level):
        super().__init__(level)
        self.service = service if service in ("bot", "api") else "app"
        self.windows = {}

    def write(self, level, fields):
        row = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
               "service": self.service, "level": level, **fields}
        try:
            sys.stderr.write(json.dumps(row, separators=(",", ":")) + "\n")
        except (OSError, ValueError):
            pass  # A broken log stream must not break the operation being observed.

    def emit(self, record):
        if record.name == _log.name and isinstance(getattr(record, "diagnostic", None), _Event):
            fields = record.diagnostic
        elif record.levelno >= logging.WARNING:
            fields = _library(record)
        else:
            return
        level = next(name for name, value in reversed(_LEVELS.items()) if record.levelno >= value)
        group = {k: v for k, v in fields.items() if k not in ("duration_ms", "retry_after_s", "attempt", "provider_id")}
        key = (level, tuple(sorted(group.items())))
        now = monotonic()
        if key in self.windows and now >= self.windows[key][0]:
            self.summarize(key)
        if key not in self.windows:
            if len(self.windows) >= 512:
                self.summarize(next(iter(self.windows)))
            self.windows[key] = [now + 60, 0]
        window = self.windows[key]
        window[1] += 1
        # A single expired Telegram session is routine. Alert on bursts only.
        if window[1] != (3 if fields["event"] == "api.auth" else 1):
            return
        if window[1] > 1:
            fields = {**fields, "count": window[1]}
        if _request.get():
            fields = {**fields, "request_id": _request.get()}
        self.write(level, fields)

    def summarize(self, key):
        level, labels = key
        fields = dict(labels)
        _, count = self.windows.pop(key)
        threshold = 3 if fields["event"] == "api.auth" else 1
        if count > threshold:
            self.write(level, {**fields, "summary": True, "count": count})

    def flush(self, *, expired_only=False):
        with self.lock:
            now = monotonic()
            for key, (deadline, _) in list(self.windows.items()):
                if not expired_only or now >= deadline:
                    self.summarize(key)


def start_summaries():
    # One timer per service loop, including when a burst ends and traffic goes quiet.
    for handler in logging.getLogger().handlers:
        if isinstance(handler, _Diagnostics):
            handler.flush(expired_only=True)
    asyncio.get_running_loop().call_later(10, start_summaries)


def configure_logging(service="app"):
    level = _LEVELS.get(os.getenv("LOG_LEVEL", "INFO").strip().upper(), logging.INFO)
    logging.raiseExceptions = False
    logging.captureWarnings(True)
    logging.basicConfig(level=logging.WARNING, handlers=[_Diagnostics(service, level)], force=True)
    _log.setLevel(level)


@contextmanager
def service_logging(service):
    configure_logging(service)
    emit("service.start")
    try:
        yield
    except Exception as exc:
        emit("service.failed", error=exc)
        raise SystemExit(1) from None
    else:
        emit("service.stop")

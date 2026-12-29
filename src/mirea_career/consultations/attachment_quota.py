"""Admission limits for encrypted consultation PDFs, including archived ones."""
import os
from dataclasses import dataclass

from ..runtime_logs import emit
from .errors import Problem

MIB = 1024 * 1024


class AttachmentLimit(Problem):
    def __init__(self, message):
        super().__init__(422, message)


def _limit(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 9 or int(raw) <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return int(raw)


@dataclass(frozen=True)
class AttachmentQuota:
    files: int
    owner_bytes: int
    total_bytes: int

    @classmethod
    def load(cls):
        return cls(_limit("CONSULTATION_PDF_USER_COUNT", 10),
                   _limit("CONSULTATION_PDF_USER_MIB", 25) * MIB,
                   _limit("CONSULTATION_PDF_TOTAL_MIB", 1024) * MIB)

    def check(self, db, owner: bytes, size: int):
        # calendar_write holds the same inbox_state row until commit. Never
        # reserve a second time for retries, or release quota on cancellation.
        used, = db.execute("SELECT attachment_bytes FROM inbox_state WHERE id=1").fetchone()
        if used + size > self.total_bytes:
            emit("attachment.full")
            raise AttachmentLimit("Сейчас в хранилище нет места для этого PDF. Можно продолжить без резюме.")
        count, volume = db.execute("""
            SELECT count(*), COALESCE(sum(octet_length(r.content)), 0)
            FROM consultations c JOIN resumes r ON r.request_id=c.id
            WHERE c.owner=%s
        """, (owner,)).fetchone()
        if count >= self.files:
            raise AttachmentLimit("Достигнут лимит резюме в заявках. Продолжи без файла или обратись в Центр карьеры.")
        if volume + size > self.owner_bytes:
            raise AttachmentLimit("Превышен общий объём твоих вложений. Выбери PDF поменьше или продолжи без резюме.")
        if (used + size) * 5 >= self.total_bytes * 4:
            emit("attachment.low_space")

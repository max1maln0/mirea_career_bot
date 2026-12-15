"""Encrypted database records and keyed, equality-only lookup tokens."""

import hmac
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from .resume_builder.encryption import EncryptedDataError

HEADER = b"MCP\x01"
KEY_FIELD = "database-key:v1"


class Privacy:
    def __init__(self, secret: bytes):
        if len(secret) != 32:
            raise EncryptedDataError
        self._data = hmac.digest(secret, b"record:v1", "sha256")
        self._index = hmac.digest(secret, b"lookup:v1", "sha256")

    @classmethod
    def load(cls, db, cipher):
        row = db.execute("SELECT wrapped_key FROM cv_settings WHERE id=1").fetchone()
        if not row or not row[0]:
            raise EncryptedDataError("Missing wrapped database key")
        return cls(cipher.read(0, KEY_FIELD, row[0]))

    def token(self, domain: str, value: int | str) -> bytes:
        return hmac.digest(self._index, f"{domain}:{value}".encode(), "sha256")

    def owner(self, user: int) -> bytes:
        return self.token("student", user)

    def _cipher(self, context: str):
        aad = HEADER + context.encode()
        return ChaCha20Poly1305(hmac.digest(self._data, aad, "sha256")), aad

    def seal(self, context: str, data: bytes) -> bytes:
        cipher, aad = self._cipher(context)
        nonce = os.urandom(12)
        return HEADER + nonce + cipher.encrypt(nonce, data, aad)

    def read(self, context: str, blob: bytes) -> bytes:
        if not blob.startswith(HEADER) or len(blob) < len(HEADER) + 12 + 16:
            raise EncryptedDataError
        cipher, aad = self._cipher(context)
        offset = len(HEADER)
        try:
            return cipher.decrypt(blob[offset : offset + 12], blob[offset + 12 :], aad)
        except InvalidTag:
            raise EncryptedDataError from None

    def pack(self, context: str, item: dict) -> bytes:
        return self.seal(context, json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode())

    def unpack(self, context: str, blob: bytes) -> dict:
        return json.loads(self.read(context, blob))

    def attachment(self, key, owner: bytes, pdf: bytes) -> bytes:
        return self.seal(f"attachment:{key}:{owner.hex()}", pdf)

    def read_attachment(self, key, owner: bytes, payload: bytes) -> bytes:
        return self.read(f"attachment:{key}:{owner.hex()}", payload)

    def insert_attachment(self, db, key, owner: bytes, pdf: bytes):
        db.execute(
            "INSERT INTO resumes (request_id, content) VALUES (%s, %s)",
            (key, self.attachment(key, owner, pdf)),
        )

    def item(self, key, owner: bytes, payload: bytes) -> dict:
        item = self.unpack(f"consultation:{key}:{owner.hex()}", payload)
        if item["id"] != str(key) or self.owner(item["_owner"]) != owner:
            raise EncryptedDataError
        return item

    def fields(self, item: dict):
        owner = self.owner(item["_owner"])
        payload = self.pack(f"consultation:{item['id']}:{owner.hex()}", item)
        # Index only the current choices and actual appointments. Recheck slots after decryption.
        slots = list(item.get("rescheduleOptions") or item["intervals"])
        slots.extend(item[key] for key in ("meeting", "proposal") if item.get(key))
        days = sorted({self.token("day", slot["date"]) for slot in slots})
        return owner, payload, item.get("outcome") is None, days

    def insert(self, db, item):
        db.execute(
            """INSERT INTO consultations (id, owner, payload, active, days)
               VALUES (%s, %s, %s, %s, %s)""",
            (item["id"], *self.fields(item)),
        )

    def update(self, db, item):
        owner, payload, active, days = self.fields(item)
        result = db.execute(
            """UPDATE consultations SET payload=%s, active=%s, days=%s
               WHERE id=%s AND owner=%s""",
            (payload, active, days, item["id"], owner),
        )
        if result.rowcount != 1:
            raise EncryptedDataError

    def on_day(self, db, day, exclude=None):
        if not day:
            return
        rows = db.execute(
            """SELECT id, owner, payload FROM consultations
               WHERE days @> %s::bytea[] AND id IS DISTINCT FROM %s ORDER BY id""",
            ([self.token("day", day)], exclude),
        )
        for row in rows:
            yield self.item(*row)

"""Versioned envelopes for private resume fields. The same RSA key also protects the database key."""

import base64
import hashlib
import os

from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

MAGIC = b"MIREA-CV\x02"
WRAPPED_BYTES = 4096 // 8
NONCE_BYTES = 12
TAG_BYTES = 16
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=MAGIC)


class EncryptedDataError(Exception):
    """Stop the operation without treating decryption failures as survey answers."""


class ResumeCipher:
    def __init__(self, encoded: str):
        try:
            pem = base64.b64decode(encoded.strip(), validate=True)
            private = serialization.load_pem_private_key(pem, password=None)
        except (ValueError, TypeError, UnsupportedAlgorithm):
            raise ValueError("Invalid CV_RSA_PRIVATE_KEY_B64") from None
        if not isinstance(private, rsa.RSAPrivateKey) or private.key_size != 4096:
            raise ValueError("Expected RSA-4096")
        self._private = private
        self._public = private.public_key()
        self.fingerprint = hashlib.sha256(
            self._public.public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        ).digest()

    def seal(self, owner: int, field: str, raw: bytes) -> bytes:
        key = ChaCha20Poly1305.generate_key()
        nonce = os.urandom(NONCE_BYTES)
        header = MAGIC + self._public.encrypt(key, OAEP) + nonce
        aad = header + f"{owner}:{field}".encode()
        return header + ChaCha20Poly1305(key).encrypt(nonce, raw, aad)

    def read(self, owner: int, field: str, blob: bytes) -> bytes:
        end = len(MAGIC) + WRAPPED_BYTES
        offset = end + NONCE_BYTES
        if len(blob) < offset + TAG_BYTES or not blob.startswith(MAGIC):
            raise EncryptedDataError
        try:
            key = self._private.decrypt(blob[len(MAGIC) : end], OAEP)
            aad = blob[:offset] + f"{owner}:{field}".encode()
            return ChaCha20Poly1305(key).decrypt(blob[end:offset], blob[offset:], aad)
        except (ValueError, InvalidTag):
            raise EncryptedDataError from None

    def bind(self, db):
        """Pin the public key on first use and reject accidental key changes."""
        row = db.execute("SELECT key_fingerprint FROM cv_settings WHERE id=1 FOR UPDATE").fetchone()
        if not row:
            raise ValueError("Missing resume settings")
        if row[0] is None:
            db.execute("UPDATE cv_settings SET key_fingerprint=%s WHERE id=1", (self.fingerprint,))
        elif row[0] != self.fingerprint:
            raise ValueError("CV key differs from the original key")

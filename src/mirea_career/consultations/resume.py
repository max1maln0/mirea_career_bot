"""Validate the optional PDF before storing the application and file together."""
import base64
from io import BytesIO

import pikepdf

from ..urls import checked_https
from .errors import Problem

MAX_BYTES = 5 * 1024 * 1024
MAX_BODY = 4 * ((MAX_BYTES + 2) // 3) + 32768
BLOCKED = {"/JS", "/JavaScript", "/AA", "/EmbeddedFiles", "/EF", "/XFA", "/RichMediaContent"}
ACTIONS = {"/Launch", "/JavaScript", "/SubmitForm", "/ImportData", "/GoToR", "/GoToE",
           "/Rendition", "/RichMediaExecute", "/Movie", "/Sound"}


def check_object(obj, depth=0):
    if depth > 40:
        raise ValueError("deep nesting")
    if isinstance(obj, pikepdf.Stream):
        obj = obj.stream_dict
    if isinstance(obj, pikepdf.Dictionary):
        if BLOCKED.intersection(obj.keys()) or str(obj.get("/Type", "")) == "/EmbeddedFile":
            raise ValueError("active content")
        if str(obj.get("/S", "")) in ACTIONS:
            raise ValueError("unsafe action")
        # Permit a document's initial page/zoom, never an action on opening.
        initial = obj.get("/OpenAction")
        if initial is not None and not isinstance(initial, pikepdf.Array):
            if (not isinstance(initial, pikepdf.Dictionary) or initial.get("/S") != pikepdf.Name.GoTo
                    or "/Next" in initial):
                raise ValueError("automatic action")
        if obj.get("/S") == pikepdf.Name.URI:
            uri = obj.get("/URI")
            if not isinstance(uri, pikepdf.String):
                raise ValueError("missing URI")
            target = str(uri)
            if not target.isprintable() or any(char.isspace() for char in target):
                raise ValueError("unsafe URI")
            if target.lower().startswith(("http://", "https://")):
                checked_https("https://" + target.split("://", 1)[1])
            elif not target.lower().startswith(("mailto:", "tel:")):
                raise ValueError("unsupported URI")
        children = (value for _, value in obj.items())
    elif isinstance(obj, pikepdf.Array):
        children = obj
    else:
        return
    for child in children:
        # Indirect references are checked once in pdf.objects, including cycles.
        if isinstance(child, pikepdf.Object) and not child.is_indirect:
            check_object(child, depth + 1)


def decode_resume(encoded):
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise Problem(422, "Прикрепи PDF размером до 5 МБ.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
            raise ValueError("invalid PDF")
        with pikepdf.Pdf.open(BytesIO(raw), attempt_recovery=False) as pdf:
            if pdf.is_encrypted or not pdf.pages or len(pdf.objects) > 50000:
                raise ValueError("unsupported PDF")
            for obj in pdf.objects:
                check_object(obj)
    except (ValueError, TypeError, RuntimeError, OverflowError, pikepdf.PdfError, pikepdf.PasswordError) as exc:
        raise Problem(422, "Не удалось принять резюме. Выбери обычный PDF без пароля, скриптов и вложений.") from exc
    return raw

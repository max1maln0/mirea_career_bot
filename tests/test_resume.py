import base64
import json
import tempfile
from io import BytesIO
from pathlib import Path

import pikepdf
from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.resume import MAX_BYTES
from tests.fixtures import TOKEN, sample_request, signed


def pdf_bytes(active=False, locked=False):
    buf = BytesIO()
    with pikepdf.Pdf.new() as pdf:
        pdf.add_blank_page()
        if active:
            pdf.Root.OpenAction = pikepdf.Dictionary(S=pikepdf.Name.JavaScript, JS="void(0)")
        pdf.save(buf, encryption=pikepdf.Encryption(owner="test", user="test") if locked else False)
    return buf.getvalue()


def encoded(raw):
    return base64.b64encode(raw).decode("ascii")


class ResumeTests(AioHTTPTestCase):
    async def get_application(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        return app_for(ConsultationRepository(root / "test.sqlite3"), TOKEN, {9})

    async def call(self, user, path, data=None, status=200):
        body = BytesIO(json.dumps(data).encode()) if data else None
        r = await self.client.request("POST" if data else "GET", path, data=body, headers={
            "Content-Type": "application/json", "X-Mini-App": "1", "X-Telegram-Init-Data": signed(user) if user else "",
        })
        self.assertEqual(r.status, status)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        return r

    async def test_resume_error_identifies_file_field(self):
        data = dict(sample_request(), resume=encoded(b"%PDF-incomplete"))
        response = await self.call(1, "/resume", data, 422)
        body = await response.json()
        self.assertEqual(body["fields"], {"resume": body["error"]})

    async def test_private_attachment_and_retry(self):
        pdf = pdf_bytes()
        data = dict(sample_request(), resume=encoded(pdf))
        url = "/resume?id=" + data["id"]
        await self.call(9, "/resume", data, 403)
        await self.call(1, url, status=404)
        for _ in range(2):
            result = await (await self.call(1, "/resume", data)).json()
            self.assertTrue(result["hasResume"])
            self.assertNotIn("resume", result)
            self.assertNotIn("_resumeHash", result)
        await self.call(1, "/resume", dict(data, resume=encoded(pdf + b" ")), 409)
        await self.call(1, url, data, 403)
        await self.call(None, url, status=401)
        await self.call(2, url, status=404)
        await self.call(2, url + "&staff=1", status=403)
        for user in (1, 9):
            response = await self.call(user, url)
            self.assertEqual(await response.read(), pdf)
            self.assertEqual(response.content_type, "application/pdf")
            self.assertIn("attachment", response.headers["Content-Disposition"])
            self.assertNotIn(data["resume"], await (await self.call(user, "/consultations")).text())
        detail = await self.call(9, "/consultations?id=" + data["id"])
        self.assertTrue((await detail.json())["hasResume"])

    async def test_pdf_open_actions_and_manual_links(self):
        def document(target, automatic):
            buf = BytesIO()
            with pikepdf.Pdf.new() as pdf:
                page = pdf.add_blank_page()
                action = pdf.make_indirect(pikepdf.Dictionary(S=pikepdf.Name.URI, URI=target))
                if automatic:
                    pdf.Root.OpenAction = action
                else:
                    page.Annots = [pikepdf.Dictionary(Subtype=pikepdf.Name.Link, Rect=[0, 0, 50, 20], A=action)]
                pdf.save(buf)
            return encoded(buf.getvalue())

        data = sample_request()
        for target, automatic in [("https://example.org", True), ("http://127.0.0.1", False),
                                  ("javascript:void(0)", False)]:
            await self.call(1, "/resume", dict(data, resume=document(target, automatic)), 422)
        await self.call(1, "/resume", dict(data, resume=document("https://example.org/work", False)))

    async def test_large_nested_payload_rejected_before_file_validation(self):
        await self.call(1, "/resume", {"resume": [[]] * 20000}, 413)
        self.assertEqual((await (await self.call(1, "/consultations")).json())["items"], [])

    async def test_invalid_files_leave_no_application(self):
        request = sample_request()
        for value in ["", "!", encoded(b"%PDF-1.7 invalid %%EOF"), encoded(pdf_bytes(active=True)),
                      encoded(pdf_bytes(locked=True)), encoded(b"x" * (MAX_BYTES + 1))]:
            await self.call(1, "/resume", dict(request, resume=value), 422)
        self.assertFalse((await (await self.call(1, "/consultations")).json())["items"])
        result = await (await self.call(1, "/consultations", request)).json()
        self.assertFalse(result.get("hasResume"))
        await self.call(9, "/resume?id=" + request["id"], status=404)

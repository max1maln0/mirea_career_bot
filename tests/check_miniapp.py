"""Exercise the production Next.js proxy against an isolated, signed test API."""

import asyncio
import shutil
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, main

from aiohttp import ClientConnectorError, ClientSession, ClientTimeout, web

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository
from tests.fixtures import MEETING, SECOND, SLOT, TOKEN, sample_request, signed

APP = Path(__file__).resolve().parents[1] / "miniapp"
BASE = "http://127.0.0.1:3211"


class MiniAppCheck(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        node = shutil.which("node")
        if not node or not (APP / ".next/BUILD_ID").exists():
            self.fail("Сначала выполните npm.cmd --prefix miniapp run build")

        folder = self.enterContext(tempfile.TemporaryDirectory())
        repo = ConsultationRepository(Path(folder) / "check.sqlite3")
        runner = web.AppRunner(app_for(repo, TOKEN, {9}), access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 8010).start()

        self.http = await self.enterAsyncContext(ClientSession(timeout=ClientTimeout(total=10)))
        try:
            _, writer = await asyncio.open_connection("127.0.0.1", 3211)
        except ConnectionRefusedError:
            pass
        else:
            writer.close()
            await writer.wait_closed()
            self.fail("Порт 3211 уже занят")
        self.next = await asyncio.create_subprocess_exec(
            node, "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", "3211",
            cwd=APP,
        )
        self.addAsyncCleanup(self.stop_next)
        async with asyncio.timeout(25):
            while self.next.returncode is None:
                try:
                    async with self.http.get(BASE) as response:
                        self.assertEqual(response.status, 200)
                        self.assertIn("telegram-web-app.js", await response.text())
                        return
                except ClientConnectorError:
                    await asyncio.sleep(0.15)
        self.fail("Next.js не запустился")

    async def stop_next(self):
        if self.next.returncode is None:
            self.next.terminate()
            await self.next.wait()

    async def call(self, user, body=None, *, key=None, expected=200, role=None):
        headers = {"X-Mini-App": "1", "Sec-Fetch-Site": "same-origin"}
        if user:
            headers["X-Telegram-Init-Data"] = signed(user)
        params = {}
        if key:
            params["id"] = key
        if role is not None:
            params["staff"] = role
        async with self.http.request(
            "POST" if body else "GET", BASE + "/api/consultations", headers=headers, params=params, json=body
        ) as response:
            data = await response.json()
            self.assertEqual(response.status, expected, data)
            return data

    async def test_browser_boundary(self):
        nonces = set()
        for _ in range(2):
            async with self.http.get(BASE + "/request", headers={"x-nonce": "forged"}) as page:
                policy = page.headers["Content-Security-Policy"]
                scripts = policy.split("script-src ", 1)[1].split(";")[0]
                self.assertNotIn("unsafe-inline", scripts)
                self.assertNotIn("unsafe-eval", scripts)
                nonce = scripts.split("'nonce-", 1)[1].split("'")[0]
                self.assertNotEqual(nonce, "forged")
                self.assertIn('nonce="' + nonce + '"', await page.text())
                nonces.add(nonce)
        self.assertEqual(len(nonces), 2)
        headers = {"X-Mini-App": "1", "X-Telegram-Init-Data": signed(1)}
        for suffix, extra, status in [
            ("?staff=0&staff=1", {}, 400), ("?id=", {}, 400),
            ("", {"Sec-Fetch-Site": "cross-site"}, 403), ("", {"Content-Encoding": "gzip"}, 415),
        ]:
            async with self.http.post(BASE + "/api/consultations" + suffix, json=sample_request(),
                                      headers={**headers, **extra}) as response:
                self.assertEqual(response.status, status)
                self.assertIn("no-store", response.headers["Cache-Control"])
        async with self.http.post(BASE + "/api/consultations", json={"body": "X" * 34000},
                                  headers=headers) as response:
            self.assertEqual(response.status, 413)
        self.assertEqual((await self.call(1))["items"], [])

    async def test_schedule(self):
        async def edit(data, expected=200):
            headers = {"X-Mini-App": "1", "X-Telegram-Init-Data": signed(9)}
            async with self.http.post(BASE + "/api/schedule", headers=headers, json=data) as response:
                self.assertEqual(response.status, expected)
                return await response.json()

        day = SLOT["date"]
        application = sample_request()
        closed = await edit(dict(date=day, version=None, periods=None))
        self.assertEqual((await self.call(1))["closures"], closed)
        await self.call(1, application, expected=409)
        await edit(dict(date=day, version=closed[day]["version"], periods=[]))
        self.assertEqual((await self.call(1, application))["status"], "in_review")
        for index, slot in enumerate([SLOT, SECOND]):
            change = dict(date=slot["date"], version=None, periods=None)
            impact = (await edit(change, 409))["impact"]
            self.assertEqual(impact["lost"], index)
            await edit(dict(change, confirmation=impact["confirmation"]))
        self.assertTrue((await self.call(1))["items"][0]["needsNewDates"])
        self.assertTrue((await self.call(9))["items"][0]["needsNewDates"])

    async def test_consultation(self):
        await self.call(None, expected=401)
        await self.call(1, role="1", expected=403)
        self.assertEqual((await self.call(1))["role"], "student")
        second = {**SECOND, "from": "14:00", "to": "15:00"}
        request = {**sample_request(), "intervals": [SLOT, second]}
        item = await self.call(1, request, role="0")
        key = item["id"]
        self.assertEqual(item["status"], "in_review")
        self.assertEqual((await self.call(2))["items"], [])
        await self.call(2, {"action": "cancel", "version": 1}, key=key, expected=404)

        inbox = await self.call(9)
        self.assertEqual(inbox["role"], "staff")
        self.assertNotIn("phone", inbox["items"][0])
        self.assertEqual((await self.call(9, key=key))["phone"], request["phone"])
        later = {**MEETING, "from": "16:00", "to": "17:00"}
        await self.call(9, {"action": "offer", "version": 1, "appointment": later}, key=key, role="1")
        item = await self.call(1, {"action": "accept", "version": 2}, key=key, role="0")
        self.assertEqual(item["meeting"], later)
        item = await self.call(1, {"action": "times", "version": 3, "intervals": [SLOT, second]}, key=key)
        self.assertEqual(item["meeting"], later)
        await self.call(9, {"action": "confirm", "version": 4, "appointment": {**MEETING, **second}}, key=key)
        self.assertEqual((await self.call(1))["items"][0]["meeting"]["from"], "14:00")
        await self.call(1, {"action": "cancel", "version": 5}, key=key)
        self.assertEqual((await self.call(9))["items"][0]["status"], "cancelled")


if __name__ == "__main__":
    main(verbosity=2)

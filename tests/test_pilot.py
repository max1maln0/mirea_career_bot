import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository
from pilot import add_example, child_environment
from tests.fixtures import TOKEN, signed


class PilotTests(AioHTTPTestCase):
    async def get_application(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        repo = ConsultationRepository(Path(folder) / "pilot.sqlite3")
        add_example(repo)
        add_example(repo)
        return app_for(repo, TOKEN, {9}, pilot=True)

    async def test_pilot_keeps_telegram_permissions(self):
        headers = {"X-Mini-App": "1"}
        response = await self.client.get("/consultations", headers=headers)
        self.assertEqual(response.status, 401)
        for user, expected in [(1, 0), (9, 1)]:
            headers["X-Telegram-Init-Data"] = signed(user)
            response = await self.client.get("/consultations", headers=headers)
            data = await response.json()
            self.assertTrue(data["pilot"])
            self.assertFalse(data["demo"])
            self.assertEqual(len(data["items"]), expected)

    def test_secret_stays_in_python(self):
        with patch.dict("os.environ", {"BOT_TOKEN": TOKEN, "STAFF_TELEGRAM_IDS": "9"}):
            self.assertNotIn("BOT_TOKEN", child_environment())
            self.assertNotIn("STAFF_TELEGRAM_IDS", child_environment())

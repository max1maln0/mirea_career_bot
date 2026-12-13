import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.schedule import ScheduleEdit, update_schedule
from tests.fixtures import MEETING, SECOND, SLOT, TOKEN, sample_request, signed

DAY = SLOT["date"]
ALL = {"date": DAY, "periods": None, "version": None}
HOURS = {"from": "10:30", "to": "11:30"}


class ScheduleTests(AioHTTPTestCase):
    async def get_application(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = ConsultationRepository(root / "test.sqlite3")
        return app_for(self.store, TOKEN, {8, 9})

    async def call(self, user, path="/consultations", body=None, status=200):
        headers = {"X-Mini-App": "1", "X-Telegram-Init-Data": signed(user)}
        response = await self.client.request("POST" if body is not None else "GET",
                                             path, headers=headers, json=body)
        data = await response.json()
        self.assertEqual(response.status, status, data)
        return data

    async def test_close_reopen_and_concurrent_edit(self):
        await self.call(1, "/schedule", ALL, 403)
        rev = (await self.call(9))["revision"]
        closed = await self.call(8, "/schedule", ALL)
        self.assertIsNone(closed[DAY]["periods"])
        self.assertEqual((await self.call(1))["closures"], closed)
        self.assertEqual((await self.call(9, "/consultations?revision=" + rev))["closures"], closed)
        self.assertEqual(ConsultationRepository(self.store.path).closures(), closed)
        await self.call(9, "/schedule", ALL, 409)
        req = sample_request()
        await self.call(1, body=req, status=409)
        self.assertFalse(self.store.list(1, False))
        edit = dict(ALL, version=closed[DAY]["version"], periods=[])
        self.assertEqual(await self.call(9, "/schedule", edit), {})
        await self.call(8, "/schedule", edit, 409)
        await self.call(1, body=req)

    async def test_hours_cover_new_requests_transfers_and_staff_actions(self):
        item = await self.call(1, body=sample_request())
        path = "/consultations?id=" + item["id"]
        late = {"from": "13:00", "to": "14:00"}
        closures = await self.call(9, "/schedule", dict(ALL, periods=[late, HOURS]))
        self.assertEqual(closures[DAY]["periods"], [HOURS, late])
        await self.call(2, body=sample_request(), status=409)
        await self.call(1, path, dict(action="times", intervals=[SLOT, SECOND], version=1), 409)
        for action in ("offer", "confirm"):
            await self.call(9, path, dict(action=action, version=1, appointment=MEETING), 409)
        adjacent = {**MEETING, "from": "11:30", "to": "13:00"}
        await self.call(9, path, dict(action="offer", version=1, appointment=adjacent))
        await self.call(1, path, dict(action="accept", version=2))
        await self.call(1, path, dict(action="times", intervals=[SLOT, SECOND], version=3), 409)
        await self.call(9, path, dict(action="cancel", version=3, reason="Отмена"))

    async def test_bookings_and_pending_offers_are_protected(self):
        item = await self.call(1, body=sample_request())
        path = "/consultations?id=" + item["id"]
        await self.call(9, path, dict(action="offer", version=1, appointment=MEETING))
        await self.call(8, "/schedule", ALL, 409)
        await self.call(1, path, dict(action="accept", version=2))
        await self.call(8, "/schedule", dict(ALL, periods=[HOURS]), 409)
        self.assertFalse(self.store.closures())
        self.assertEqual((await self.call(1))["items"][0]["meeting"], MEETING)
        await self.call(9, "/schedule", dict(ALL, periods=[{"from": "11:00", "to": "12:00"}]))

    async def test_invalid_ranges(self):
        for day in ("2020-03-02", "2030-02-31", "2030-01-01", "2030-01-12"):
            await self.call(9, "/schedule", dict(ALL, date=day), 422)
        for periods in ([HOURS, HOURS], [dict(HOURS, to="10:30")],
                        [dict(HOURS, to="09:00")], [dict(HOURS, to="29:00")]):
            await self.call(9, "/schedule", dict(ALL, periods=periods), 422)
        self.assertFalse(self.store.closures())

    async def test_concurrent_close_and_confirm(self):
        item = await self.call(1, body=sample_request())
        ready = Barrier(2, timeout=5)

        def reserve(close):
            ready.wait()
            try:
                if close:
                    update_schedule(self.store.path, ScheduleEdit.model_validate(ALL))
                else:
                    change = Change(action="confirm", version=1, appointment=MEETING)
                    self.store.change(9, True, item["id"], change)
                return 200
            except Problem as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, (True, False)))
        self.assertCountEqual(results, [200, 409])
        self.assertNotEqual(bool(self.store.closures()), "meeting" in self.store.staff_detail(item["id"]))

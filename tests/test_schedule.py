import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import AioHTTPTestCase

from mirea_career.api.server import app_for
from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import MOSCOW, Change
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.schedule import ScheduleEdit, update_schedule
from mirea_career.notifications import deliver_one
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
        edit = dict(ALL, periods=[late, HOURS])
        impact = (await self.call(9, "/schedule", edit, 409))["impact"]
        self.assertEqual(impact["lost"], 0)
        closures = await self.call(9, "/schedule", dict(edit, confirmation=impact["confirmation"]))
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
        impact = (await self.call(9, "/schedule", ALL, 409))["impact"]
        confirmed = ScheduleEdit.model_validate(dict(ALL, confirmation=impact["confirmation"]))
        ready = Barrier(2, timeout=5)

        def reserve(close):
            ready.wait()
            try:
                if close:
                    self.assertIn(DAY, update_schedule(self.store.path, confirmed))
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

    async def close_day(self, edit, counts):
        impact = (await self.call(9, "/schedule", edit, 409))["impact"]
        self.assertEqual((impact["affected"], impact["lost"], impact["notifications"]), counts)
        return await self.call(9, "/schedule", dict(edit, confirmation=impact["confirmation"]))

    async def deliver(self):
        bot = AsyncMock()
        while await deliver_one(self.store.path, bot, None, base="https://example.org"):
            self.assertLess(bot.send_message.await_count, 10)
        return bot.send_message

    async def test_last_option_notification_and_new_dates(self):
        item = await self.call(1, body=sample_request())
        self.store.channels = ("telegram",)
        await self.close_day(ALL, (1, 0, 0))
        (await self.deliver()).assert_not_awaited()
        last = dict(ALL, date=SECOND["date"], periods=[HOURS])
        # A shorter appointment is still possible until 10:30.
        partial = (await self.close_day(last, (1, 0, 0)))[SECOND["date"]]
        (await self.deliver()).assert_not_awaited()
        last.update(version=partial["version"], periods=[{"from": "09:00", "to": "10:30"}, HOURS])
        closed = await self.close_day(last, (1, 1, 1))
        sent = await self.deliver()
        sent.assert_awaited_once()
        recipient, message = sent.await_args.args
        self.assertEqual(recipient, 1)
        self.assertIn("Заявка сохранена", message)
        button = sent.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        self.assertEqual(button.text, "Выбрать новые даты")
        self.assertEqual(button.web_app.url, "https://example.org/consultations/" + item["id"] + "?edit=dates")
        for user in (1, 9):
            self.assertTrue((await self.call(user))["items"][0]["needsNewDates"])
        await self.call(9, "/schedule", dict(last, version=closed[SECOND["date"]]["version"],
                                             periods=[{"from": "09:00", "to": "13:00"}]))
        (await self.deliver()).assert_not_awaited()
        # Reopen the first day and let the student replace both choices.
        await self.call(9, "/schedule", dict(ALL, version=closed[DAY]["version"], periods=[]))
        current = (await self.call(1))["items"][0]
        self.assertNotIn("needsNewDates", current)
        await self.close_day(dict(ALL, periods=[{"from": "10:00", "to": "11:00"}]), (1, 1, 1))
        current = (await self.call(1))["items"][0]
        options = [{**s, "from": "14:00", "to": "15:00"} for s in (SLOT, SECOND)]
        saved = await self.call(1, "/consultations?id=" + item["id"],
                                dict(action="times", version=current["version"], intervals=options))
        self.assertNotIn("needsNewDates", saved)
        self.assertEqual(saved["intervals"], options)
        self.assertEqual(saved["status"], "in_review")
        sent = await self.deliver()
        sent.assert_awaited_once()
        self.assertIn("Новые даты отправлены", sent.await_args.args[1])

    async def test_preview_stale_confirmation_preferences_and_reopen(self):
        await self.call(1, body=sample_request())
        preview = (await self.call(9, "/schedule", ALL, 409))["impact"]
        await self.call(2, body=sample_request())
        self.store.channels = ("telegram",)
        await self.call(2, "/profile", dict(version=0, reminders=True, updates=False))
        edit = dict(ALL, confirmation=preview["confirmation"])
        await self.call(9, "/schedule", edit, 409)
        self.assertFalse(self.store.closures())
        await self.close_day(edit, (2, 0, 0))
        last = dict(ALL, date=SECOND["date"])
        warning = (await self.call(9, "/schedule", last, 409))["impact"]
        (await self.deliver()).assert_not_awaited()
        self.assertEqual(warning["notifications"], 1)
        saved = await self.close_day(last, (2, 2, 1))
        await self.call(9, "/schedule", dict(ALL, version=saved[DAY]["version"], periods=[]))
        (await self.deliver()).assert_not_awaited()
        self.assertFalse(any(i.get("needsNewDates") for i in self.store.list(9, True)))

    async def test_pending_offer_excluded_and_transfer_preserves_meeting(self):
        first = await self.call(1, body=sample_request())
        second = await self.call(2, body=sample_request())
        later = {**MEETING, "from": "15:00", "to": "16:00"}
        await self.call(9, "/consultations?id=" + first["id"], dict(action="offer", version=1, appointment=later))
        path = "/consultations?id=" + second["id"]
        await self.call(9, path, dict(action="confirm", version=1, appointment=MEETING))
        choices = [{**s, "from": "12:00", "to": "13:00"} for s in (SLOT, SECOND)]
        await self.call(2, path, dict(action="times", version=2, intervals=choices))
        self.store.channels = ("telegram",)
        await self.close_day(dict(ALL, periods=[{"from": "12:00", "to": "13:00"}]), (1, 0, 0))
        await self.close_day(dict(ALL, date=SECOND["date"]), (1, 1, 1))
        sent = await self.deliver()
        sent.assert_awaited_once()
        self.assertEqual(sent.await_args.args[0], 2)
        self.assertIn("прежняя запись", sent.await_args.args[1])
        self.assertEqual((await self.call(2))["items"][0]["meeting"], MEETING)
        self.assertNotIn("needsNewDates", (await self.call(1))["items"][0])

    async def test_active_window_and_pending_receipt(self):
        self.store.channels = ("telegram",)
        await self.call(1, body=sample_request())
        await self.close_day(dict(ALL, date=SECOND["date"]), (1, 0, 0))
        with patch("mirea_career.consultations.schedule.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(DAY + "T10:15").replace(tzinfo=MOSCOW)
            await self.close_day(dict(ALL, periods=[{"from": "10:16", "to": "11:00"}]), (1, 1, 1))
        sent = await self.deliver()
        sent.assert_awaited_once()
        self.assertIn("Изменился график", sent.await_args.args[1])

    async def test_cancel_before_delivery(self):
        item = await self.call(1, body=sample_request())
        self.store.channels = ("telegram",)
        await self.close_day(ALL, (1, 0, 0))
        await self.close_day(dict(ALL, date=SECOND["date"]), (1, 1, 1))
        current = (await self.call(1))["items"][0]
        cancelled = await self.call(1, "/consultations?id=" + item["id"],
                                    dict(action="cancel", version=current["version"]))
        self.assertNotIn("needsNewDates", cancelled)
        sent = await self.deliver()
        sent.assert_awaited_once()
        self.assertIn("отменили", sent.await_args.args[1])

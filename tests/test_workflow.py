import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier

from tests.fixtures import SLOT, sample_request
from mirea_career.consultations.validation import OPTIONS, bookable

from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change, Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.consultations.workflow import transition


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        day = SLOT["date"]
        self.slot = {"date": day, "from": "10:00", "to": "11:00"}
        self.item = {
            "_owner": 1, "version": 1, "status": "in_review",
            "format": "online", "intervals": [self.slot],
        }
        self.meeting = {**self.slot, "format": "online", "location": "https://example.org/call"}

    def test_calendar(self):
        for day in ("2026-12-31", "2027-01-08", "2027-02-20", "2027-02-22", "2027-06-14", "2027-11-05"):
            self.assertFalse(bookable(date.fromisoformat(day)))
        self.assertTrue(bookable(date(2027, 1, 11)))

    def test_change_of_format_requires_consent(self):
        appointment = {**self.slot, "format": "in_person", "location": "Тестовый кабинет"}
        confirm = Change(version=1, action="confirm", appointment=appointment)
        with self.assertRaises(Problem) as caught:
            transition(self.item, confirm, 9, True, [])
        self.assertEqual(caught.exception.status, 409)
        offer = Change(version=1, action="offer", appointment=appointment)
        pending = transition(self.item, offer, 9, True, [])
        self.assertEqual(pending["status"], "needs_reply")
        self.assertEqual(self.item["status"], "in_review")
        accepted = transition(pending, Change(version=2, action="accept"), 1, False, [])
        self.assertEqual(accepted["meeting"], {**appointment, "location": OPTIONS["office"]})
        self.assertEqual(accepted["_meeting"], 9)
        self.assertNotIn("meeting", pending)

    def test_all_admins_share_one_consultation_calendar(self):
        change = Change(version=1, action="confirm", appointment=self.meeting)
        for key in ("meeting", "proposal"):
            other = {"_owner": 2, "_" + key: 8, key: {**self.meeting, "from": "10:30", "to": "11:30"}}
            with self.assertRaises(Problem) as caught:
                transition(self.item, change, 9, True, [other])
            self.assertEqual(caught.exception.status, 409)
            other[key]["from"] = "11:00"
            self.assertEqual(transition(self.item, change, 9, True, [other])["status"], "scheduled")

    def test_simultaneous_booking_and_release(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        repo = ConsultationRepository(root / "test.sqlite3")
        ids = [repo.create(owner, Request.model_validate(sample_request()))["id"] for owner in (1, 2)]
        ready = Barrier(2, timeout=5)
        change = Change(version=1, action="confirm", appointment=self.meeting)

        def reserve(index):
            ready.wait()
            try:
                repo.change(8 + index, True, ids[index], change)
                return 200
            except Problem as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, range(2)))
        self.assertCountEqual(results, [200, 409])
        repo.change(9, True, ids[results.index(200)], Change(version=2, action="cancel", reason="Отмена"))
        row = repo.change(8, True, ids[results.index(409)], change)
        self.assertEqual(row["status"], "scheduled")

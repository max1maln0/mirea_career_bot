import unittest
from datetime import date

from tests.fixtures import SLOT
from mirea_career.consultations.validation import OPTIONS, bookable

from mirea_career.consultations.errors import Problem
from mirea_career.consultations.models import Change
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

    def test_overlapping_meetings_block_only_the_same_participants(self):
        change = Change(version=1, action="confirm", appointment=self.meeting)
        for student, staff in [(1, 8), (2, 9)]:
            other = {"_owner": student, "_meeting": staff, "meeting": self.meeting}
            with self.assertRaises(Problem) as caught:
                transition(self.item, change, 9, True, [other])
            self.assertEqual(caught.exception.status, 409)
        unrelated = {"_owner": 2, "_meeting": 8, "meeting": self.meeting}
        self.assertEqual(transition(self.item, change, 9, True, [unrelated])["status"], "scheduled")

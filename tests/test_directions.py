import unittest

from mirea_career.consultations.models import StudentData
from mirea_career.consultations.validation import GUIDE, OPTIONS
from tests.fixtures import sample_request


class DirectionTests(unittest.TestCase):
    def test_every_picker_option_is_valid_student_data(self):
        request = sample_request()
        student = {key: request[key] for key in StudentData.model_fields}
        levels = {"undergraduate": "1 курс", "masters": "Магистратура, 1 курс", "postgraduate": "Аспирантура"}
        for level, course in levels.items():
            for institute in OPTIONS["institutes"]:
                if institute == "ПИШ" and course != "Аспирантура":
                    continue
                choices = GUIDE[level]["Аспирантура" if level == "postgraduate" else institute]
                self.assertTrue(choices)
                self.assertEqual(len(set(choices)), len(choices))
                for label in choices:
                    with self.subTest(institute=institute, course=course, direction=label):
                        result = StudentData(**dict(student, institute=institute, course=course, direction=label))
                        self.assertEqual(result.direction, label)

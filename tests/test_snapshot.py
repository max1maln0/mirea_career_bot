import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest import TestCase

from mirea_career.cabinet import Cabinet, ProfileEdit
from mirea_career.consultations.models import Request
from mirea_career.consultations.repository import ConsultationRepository
from mirea_career.events import Events, OPTIONS
from tests.fixtures import SLOT, sample_request
from tests.test_resume import pdf_bytes
from tools.snapshot import snapshot


class SnapshotTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = ConsultationRepository(root / "live.sqlite3")
        self.copy = root / "copies" / "snapshot.sqlite3"

    def test_backup_while_open_and_restore_to_new_file(self):
        repo = self.repo
        repo.channels = ("telegram",)
        repo.consultant = 9
        profile = Cabinet(repo.path).update(1, ProfileEdit(version=0, updates=True, reminders=False))
        pdf = pdf_bytes()
        request = repo.create(1, Request.model_validate(sample_request()), pdf)
        event = Events(repo.path).save(dict(id=sample_request()["id"], title="День карьеры",
            version=0, date=SLOT["date"], time="14:00", place=OPTIONS["eventPlaces"][0],
            description="Встреча с работодателями", published=True))
        with closing(sqlite3.connect(repo.path)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("UPDATE consultations SET payload='{}'")
            snapshot(repo.path, self.copy)
            writer.rollback()
        repo.create(2, Request.model_validate(sample_request()))
        restored = repo.path.with_name("restored.sqlite3")
        snapshot(self.copy, restored)
        data = ConsultationRepository(restored)
        self.assertEqual(data.list(1, False), [request])
        self.assertFalse(data.list(2, False))
        self.assertEqual(data.resume(1, False, request["id"]), pdf)
        self.assertEqual(Cabinet(restored).profile(1), profile)
        self.assertEqual(Events(restored).list(True), [event])
        with closing(sqlite3.connect(restored)) as db:
            jobs = [row[0] for row in db.execute("SELECT channel FROM link_outbox")]
            self.assertCountEqual(jobs, ["staff:create", "update:create"])

    def test_no_overwrite_or_empty_database(self):
        with self.assertRaises(FileNotFoundError):
            snapshot(self.copy, self.repo.path)
        self.assertFalse(self.copy.exists())
        snapshot(self.repo.path, self.copy)
        with self.assertRaises(FileExistsError):
            snapshot(self.copy, self.repo.path)
        blank = self.copy.with_name("blank.sqlite3")
        blank.touch()
        rejected = blank.with_name("invalid.sqlite3")
        with self.assertRaises(ValueError):
            snapshot(blank, rejected)
        self.assertFalse(rejected.exists())

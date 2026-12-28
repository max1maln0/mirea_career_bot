"""One synchronous PostgreSQL pool per API process. Handlers use asyncio.to_thread."""
import os
from contextlib import contextmanager
from pathlib import Path

from psycopg_pool import ConnectionPool

from .privacy import Privacy
from .private_migration import migrate_private
from .resume_builder.encryption import ResumeCipher


class Database:
    def __init__(self):
        self.cipher = ResumeCipher(os.getenv("CV_RSA_PRIVATE_KEY_B64", ""))
        self.privacy: Privacy
        self.pool = ConnectionPool(
            kwargs={
                "host": os.getenv("DB_HOST", "127.0.0.1"),
                "dbname": "career", "user": "career_app", "password": os.environ["DB_PASSWORD"],
                "connect_timeout": 5, "options": "-c timezone=Europe/Moscow -c lock_timeout=5000",
            },
            min_size=1, max_size=8, timeout=5, open=False, check=ConnectionPool.check_connection,
        )

    def __enter__(self):
        try:
            self.pool.open(wait=True, timeout=30)
            self.migrate()
        except BaseException:
            self.pool.close()
            raise
        return self

    def __exit__(self, *_):
        self.pool.close()

    def migrate(self):
        scripts = sorted(Path(__file__).with_name("migrations").glob("*.sql"))
        if not scripts:
            raise RuntimeError("Не найдены миграции PostgreSQL.")
        with self.pool.connection() as db:
            db.execute("SET LOCAL lock_timeout = '150s'")
            db.execute("SELECT pg_advisory_xact_lock(78120401)")
            db.execute("SET LOCAL lock_timeout = '15s'")
            db.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
            )""")
            applied = {name for (name,) in db.execute("SELECT name FROM schema_migrations")}
            for script in scripts:
                if script.name in applied:
                    continue
                converting = script.name == "003_private_data.sql"
                if converting:
                    # Exclude old bot writes and check the original key before converting any rows.
                    db.execute("LOCK TABLE cv_sessions, cv_documents IN ACCESS EXCLUSIVE MODE")
                    self.cipher.bind(db)
                db.execute(script.read_text(encoding="utf-8"))
                if converting:
                    migrate_private(db, self.cipher)
                db.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (script.name,))

            self.cipher.bind(db)
            self.privacy = Privacy.load(db, self.cipher)

    @contextmanager
    def snapshot(self):
        with self.pool.connection() as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield db

    @contextmanager
    def calendar_write(self):
        # Serialize decisions for the one shared calendar, including previously empty slots.
        # Read committed ensures the checks after waiting see the last committed booking.
        with self.pool.connection() as db:
            if not db.execute("SELECT id FROM inbox_state WHERE id=1 FOR UPDATE").fetchone():
                raise RuntimeError("Отсутствует состояние календаря.")
            yield db

    @staticmethod
    def lock_record(db, kind: str, key: str):
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))", (kind, key))

    @contextmanager
    def edit_record(self, kind: str, key: str):
        with self.pool.connection() as db:
            self.lock_record(db, kind, key)
            yield db

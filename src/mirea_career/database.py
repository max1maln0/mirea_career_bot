"""One synchronous PostgreSQL pool per API process. Handlers use asyncio.to_thread."""
import os
from contextlib import contextmanager
from pathlib import Path

from psycopg_pool import ConnectionPool


class Database:
    def __init__(self):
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
            db.execute("SELECT pg_advisory_xact_lock(78120401)")
            db.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
            )""")
            applied = {name for (name,) in db.execute("SELECT name FROM schema_migrations")}
            for script in scripts:
                if script.name not in applied:
                    db.execute(script.read_text(encoding="utf-8"))
                    db.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (script.name,))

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

    @contextmanager
    def edit_record(self, kind: str, key: str):
        with self.pool.connection() as db:
            db.execute("SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))", (kind, key))
            yield db

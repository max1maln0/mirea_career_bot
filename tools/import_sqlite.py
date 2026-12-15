"""One-time, offline import from the previous release into an empty PostgreSQL database."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from mirea_career.database import Database

# Fixed columns only. Preserve relative order when assigning new identity values.
TABLES = {
    "consultations": ("id", "owner", "payload"),
    "resumes": ("request_id", "content"),
    "student_profiles": ("owner", "payload"),
    "closures": ("day", "version", "periods"),
    "events": ("id", "starts", "published", "version", "payload", "cover"),
    "vacancies": ("id", "payload"),
    "recent_requests": ("owner", "created"),
    "link_outbox": ("request_id", "channel", "attempts", "due"),
}


def encrypted_values(db, privacy, name, row):
    if name == "student_profiles":
        owner = privacy.owner(row[0])
        return owner, privacy.seal(f"profile:{owner.hex()}", row[1].encode())
    if name == "resumes":
        key, pdf = row
        (owner,) = db.execute("SELECT owner FROM consultations WHERE id=%s", (key,)).fetchone()
        return key, privacy.attachment(key, owner, pdf)
    if name == "recent_requests":
        return privacy.token("rate", row[0]), row[1]
    if name == "vacancies":
        return row[0], privacy.seal(f"vacancy:{row[0]}", row[1].encode())
    if name == "events":
        key, starts, published, version, payload, cover = row
        return (key, starts, bool(published), version, privacy.seal(f"event:{key}", payload.encode()),
                privacy.seal(f"cover:{key}", cover) if cover else None)
    if name == "closures":
        return row[0], row[1], Jsonb(json.loads(row[2]))
    if name == "link_outbox":
        return row
    raise ValueError("Unknown table")


def migrate(source: Path, database: Database):
    uri = source.resolve(strict=True).as_uri() + "?mode=ro"
    counts = {}
    with closing(sqlite3.connect(uri, uri=True)) as old, database.pool.connection() as db:
        old.execute("BEGIN")
        if old.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or old.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Исходная SQLite не прошла проверку целостности.")
        tables = sql.SQL(", ").join(map(sql.Identifier, TABLES))
        db.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(tables))
        for name in TABLES:
            if db.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(name))).fetchone():
                raise ValueError("PostgreSQL уже содержит записи. Импорт отменён.")
        for name, columns in TABLES.items():
            insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier(name), sql.SQL(", ").join(map(sql.Identifier, columns)),
                sql.SQL(", ").join(sql.Placeholder() for _ in columns),
            )
            # Names come exclusively from TABLES. Stream even large PDF and WebP files.
            rows = old.execute(f"SELECT {', '.join(columns)} FROM {name} ORDER BY rowid")
            count = 0
            for row in rows:
                if name == "consultations":
                    item = json.loads(row[2])
                    if item["id"] != row[0] or item["_owner"] != row[1]:
                        raise ValueError("Inconsistent consultation identity")
                    database.privacy.insert(db, item)
                else:
                    db.execute(insert, encrypted_values(db, database.privacy, name, row))
                count += 1
            total = db.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(name))).fetchone()[0]
            if total != count:
                raise ValueError(f"{name}: число записей не совпало.")
            counts[name] = count
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    with Database() as database:
        result = migrate(args.source, database)
    for name, count in result.items():
        print(f"{name}: {count}")

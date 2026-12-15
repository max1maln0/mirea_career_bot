"""One-time transactional conversion of the 002 schema, before serving traffic."""

import json
import os

from psycopg import sql

from .privacy import HEADER, KEY_FIELD, Privacy


def rows(db, query, batch=128):
    # Server cursors bound memory even for a large archive of attachments.
    with db.cursor("private_conversion", binary=True) as cursor:
        cursor.itersize = batch
        cursor.execute(query)
        yield from cursor


def user_id(raw):
    return int.from_bytes(raw, "big", signed=True)


def migrate_private(db, cipher):
    wrapped = cipher.seal(0, KEY_FIELD, os.urandom(32))
    db.execute("UPDATE cv_settings SET wrapped_key=%s WHERE id=1", (wrapped,))
    privacy = Privacy.load(db, cipher)
    (config,) = db.execute("SELECT config FROM cv_settings WHERE id=1").fetchone()
    db.execute("UPDATE cv_settings SET config=%s WHERE id=1", (privacy.seal("cv:config", config),))

    for raw, payload in rows(db, "SELECT owner, payload FROM student_profiles"):
        owner = privacy.owner(user_id(raw))
        db.execute(
            "UPDATE student_profiles SET owner=%s, payload=%s WHERE owner=%s",
            (owner, privacy.seal(f"profile:{owner.hex()}", payload), raw),
        )

    for key, raw, payload in rows(db, "SELECT id, owner, payload FROM consultations"):
        item = json.loads(payload)
        if item["id"] != str(key) or item["_owner"] != user_id(raw):
            raise ValueError("Inconsistent consultation identity")
        db.execute(
            "UPDATE consultations SET owner=%s, payload=%s, active=%s, days=%s WHERE id=%s",
            (*privacy.fields(item), key),
        )

    for key, owner, pdf in rows(
        db,
        """SELECT c.id, c.owner, r.content FROM resumes r
               JOIN consultations c ON r.request_id=c.id""",
        1,
    ):
        db.execute(
            "UPDATE resumes SET content=%s WHERE request_id=%s",
            (privacy.attachment(key, owner, pdf), key),
        )

    for key, payload, cover in rows(db, "SELECT id, payload, cover FROM events", 4):
        db.execute(
            "UPDATE events SET payload=%s, cover=%s WHERE id=%s",
            (
                privacy.seal(f"event:{key}", payload),
                privacy.seal(f"cover:{key}", cover) if cover else None,
                key,
            ),
        )
    for key, payload in rows(db, "SELECT id, payload FROM vacancies"):
        db.execute(
            "UPDATE vacancies SET payload=%s WHERE id=%s", (privacy.seal(f"vacancy:{key}", payload), key)
        )

    # Keep existing RSA-encrypted survey answers and files byte-for-byte intact.
    for table, domain in (("cv_sessions", "cv"), ("cv_documents", "cv"), ("recent_requests", "rate")):
        name = sql.Identifier(table)
        for (raw,) in rows(db, sql.SQL("SELECT DISTINCT owner FROM {}").format(name)):
            db.execute(
                sql.SQL("UPDATE {} SET owner=%s WHERE owner=%s").format(name),
                (privacy.token(domain, user_id(raw)), raw),
            )

    db.execute("""
        ALTER TABLE cv_settings ALTER COLUMN wrapped_key SET NOT NULL, ALTER COLUMN key_fingerprint SET NOT NULL;
        ALTER TABLE consultations ALTER COLUMN active SET NOT NULL, ALTER COLUMN days SET NOT NULL;
        CREATE INDEX active_requests ON consultations (seq DESC) WHERE active;
        CREATE INDEX consultation_days ON consultations USING gin (days);
    """)
    for table in ("cv_sessions", "cv_documents", "recent_requests", "student_profiles", "consultations"):
        db.execute(
            sql.SQL("ALTER TABLE {} ADD CHECK (octet_length(owner)=32)").format(sql.Identifier(table))
        )

    # Reject accidental plaintext writes, including from obsolete clients.
    for table, field in (
        ("student_profiles", "payload"),
        ("consultations", "payload"),
        ("resumes", "content"),
        ("vacancies", "payload"),
        ("events", "payload"),
        ("events", "cover"),
        ("cv_settings", "config"),
    ):
        db.execute(
            sql.SQL("ALTER TABLE {} ADD CHECK (substring({} FROM 1 FOR {}) = {})").format(
                sql.Identifier(table),
                sql.Identifier(field),
                sql.Literal(len(HEADER)),
                sql.Literal(HEADER),
            )
        )

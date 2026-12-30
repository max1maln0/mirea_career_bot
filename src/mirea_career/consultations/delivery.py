"""Leased PostgreSQL jobs. Never hold a transaction across a network call."""
import time
from dataclasses import dataclass
from uuid import UUID

from .notice_cards import remember
from .notices import STAFF_CHOICES
from .reminders import enqueue
from .review import Calendar, choices


@dataclass(frozen=True)
class Job:
    id: int
    channel: str
    attempts: int
    request_id: UUID
    lease: int


def claim(database, staff_enabled=True, *, email=False):
    now = int(time.time())
    with database.pool.connection() as db:
        row = db.execute("""
            UPDATE link_outbox SET leased_until=%s
            WHERE id=(
                SELECT id FROM link_outbox
                WHERE due<=%s AND leased_until<=%s
                  AND (channel='email' OR starts_with(channel,'email:'))=%s
                  AND (%s OR NOT (
                    starts_with(channel,'staff:') OR starts_with(channel,'delivery:')
                    OR channel IN ('staff_reminder', 'missing_link', 'outcome')
                  ))
                ORDER BY CASE
                    WHEN channel IN ('update:cancel','staff:withdraw','missing_link','telegram')
                         OR starts_with(channel,'telegram:') THEN 0
                    WHEN channel='watch:init' THEN 2
                    ELSE 1 END,
                    due, (channel='watch') DESC, id
                LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            RETURNING id, channel, attempts, request_id, leased_until
        """, (now + 120, now, now, email, staff_enabled)).fetchone()
    return Job(*row) if row else None


def current(database, job):
    # Re-read after claiming: a cancellation, profile edit or replacement can
    # delete the job in the meantime. Only its current lease may send it.
    now = int(time.time())
    with database.pool.connection() as db:
        row = db.execute("""
            SELECT c.id, c.owner, c.payload,
                   EXISTS (SELECT 1 FROM link_outbox r WHERE r.request_id=c.id AND r.channel='reminder'
                           AND r.attempts=0 AND r.due>%s),
                   EXISTS (SELECT 1 FROM link_outbox r WHERE r.request_id=c.id AND r.channel='watch'
                           AND r.due<=%s)
            FROM link_outbox q JOIN consultations c ON c.id=q.request_id
            WHERE q.id=%s AND q.leased_until=%s AND q.leased_until>%s
        """, (now, now, job.id, job.lease, now)).fetchone()
        if not row:
            return
        item = database.privacy.item(*row[:3])
        item["_reminderPending"] = row[3]
        item["_datesElapsed"] = row[4]
        if job.channel in STAFF_CHOICES:
            slots = choices(item)
            calendar = Calendar(db, database.privacy, slots)
            item["_availableWindows"] = list(calendar.windows(item["id"], slots))
        return item


def finish(database, job, outcome, delay=0, followups=(), card=None):
    with (database.calendar_write() if followups or card else database.pool.connection()) as db:
        if delay:
            row = db.execute("""
                UPDATE link_outbox SET due=%s, attempts=attempts+1, leased_until=0
                WHERE id=%s AND leased_until=%s RETURNING request_id
            """, (int(time.time()) + delay, job.id, job.lease)).fetchone()
        else:
            row = db.execute("DELETE FROM link_outbox WHERE id=%s AND leased_until=%s RETURNING request_id",
                             (job.id, job.lease)).fetchone()
        if card:
            # Even a card sent during a cancellation must lose its join button.
            remember(db, database.privacy, card, superseded=not row)
        if row:
            for channel in followups:
                enqueue(db, {"id": row[0]}, channel)
        transport = "email" if job.channel.partition(":")[0] == "email" else "telegram"
        db.execute("""
            INSERT INTO delivery_counts (hour, transport, outcome)
            VALUES (date_trunc('hour', now()), %s, %s)
            ON CONFLICT (hour, transport, outcome) DO UPDATE SET amount=delivery_counts.amount+1
        """, (transport, outcome if row else "superseded"))


def cleanup_counts(database):
    with database.pool.connection() as db:
        db.execute("DELETE FROM delivery_counts WHERE hour < now() - interval '14 days'")

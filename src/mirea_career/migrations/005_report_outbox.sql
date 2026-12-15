-- Requests for staff reports are independent of individual consultations.
CREATE TABLE report_outbox (
    id uuid PRIMARY KEY,
    owner bytea NOT NULL CHECK (octet_length(owner) = 32),
    fingerprint bytea NOT NULL CHECK (octet_length(fingerprint) = 32),
    payload bytea,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','failed','stale','too_large')),
    attempts integer NOT NULL DEFAULT 0,
    due timestamptz NOT NULL DEFAULT now(),
    created timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'queued') = (payload IS NOT NULL))
);
CREATE UNIQUE INDEX one_pending_report ON report_outbox(owner, fingerprint) WHERE status = 'queued';
CREATE INDEX pending_reports ON report_outbox(due) WHERE status = 'queued';
CREATE INDEX report_expiry ON report_outbox(created);

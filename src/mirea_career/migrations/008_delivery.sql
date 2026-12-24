-- Job deadlines remain stable even while an instance is sending a message.
ALTER TABLE link_outbox ADD COLUMN leased_until bigint NOT NULL DEFAULT 0;

-- Hourly operational totals only: no user IDs, addresses, text or request IDs.
CREATE TABLE delivery_counts (
    hour timestamptz NOT NULL,
    transport text NOT NULL CHECK (transport IN ('telegram', 'email')),
    outcome text NOT NULL CHECK (outcome IN ('sent', 'retry', 'failed', 'skipped', 'superseded')),
    amount bigint NOT NULL DEFAULT 1,
    PRIMARY KEY (hour, transport, outcome)
);

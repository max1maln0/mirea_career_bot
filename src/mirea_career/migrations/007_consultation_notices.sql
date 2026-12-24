-- Store only encrypted Telegram references, never the message or meeting URL.
CREATE TABLE notice_cards (
    id uuid PRIMARY KEY,
    request_id uuid NOT NULL REFERENCES consultations(id) ON DELETE CASCADE,
    kind text NOT NULL,
    payload bytea NOT NULL,
    due bigint NOT NULL,
    attempts integer NOT NULL DEFAULT 0
);
CREATE INDEX notice_cards_due ON notice_cards(due);
CREATE INDEX notice_cards_request ON notice_cards(request_id, kind);

CREATE TABLE notice_digest (
    id integer PRIMARY KEY CHECK (id = 1),
    completed date,
    due bigint NOT NULL DEFAULT 0
);
INSERT INTO notice_digest (id) VALUES (1);

-- Bootstrap future deadlines once. Historical requests must not trigger a mass mailing.
INSERT INTO link_outbox (request_id, channel, due)
SELECT id, 'watch:init', extract(epoch from now())::bigint FROM consultations WHERE active;

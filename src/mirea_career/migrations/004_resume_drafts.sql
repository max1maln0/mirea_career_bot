-- Paused drafts are independent of the current Telegram keyboard and active survey.
CREATE TABLE cv_drafts (
    owner bytea NOT NULL CHECK (octet_length(owner) = 32),
    id uuid NOT NULL,
    state bytea NOT NULL,
    photo bytea,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, id)
);

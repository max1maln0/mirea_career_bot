-- The builder never joins student_profiles, consultation attachments or reports.
CREATE TABLE cv_sessions (
    owner bigint PRIMARY KEY,
    state bytea NOT NULL,
    photo bytea,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE cv_documents (
    owner bigint NOT NULL,
    id uuid NOT NULL,
    answers bytea NOT NULL,
    photo bytea,
    pdf bytea NOT NULL,
    docx bytea NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, id)
);
CREATE TABLE cv_settings (
    id integer PRIMARY KEY CHECK (id = 1),
    key_fingerprint bytea CHECK (octet_length(key_fingerprint) = 32),
    config jsonb NOT NULL DEFAULT '{}',
    started bigint NOT NULL DEFAULT 0,
    completed bigint NOT NULL DEFAULT 0
);
INSERT INTO cv_settings (id) VALUES (1);

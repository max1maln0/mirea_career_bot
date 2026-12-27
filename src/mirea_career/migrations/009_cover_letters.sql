-- Additive only. Existing profiles, appointments and CVs stay unchanged.
CREATE TABLE letter_documents (
    owner bytea NOT NULL,
    id uuid NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    payload bytea NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, id)
);

-- Optional details for applications to employers, separate from consultation data.
CREATE TABLE letter_profiles (
    owner bytea PRIMARY KEY,
    version integer NOT NULL CHECK (version > 0),
    payload bytea
);

CREATE TABLE letter_sessions (
    owner bytea PRIMARY KEY,
    state bytea NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE INDEX letter_sessions_expiry ON letter_sessions (expires_at);

-- Shared by the API and the bot. Never store prompts or Telegram IDs in counters.
CREATE TABLE letter_usage (
    owner bytea NOT NULL,
    bucket timestamptz NOT NULL,
    hits integer NOT NULL,
    PRIMARY KEY (owner, bucket)
);
CREATE INDEX letter_usage_expiry ON letter_usage (bucket);

-- Shared by the bot and Mini App. The provider ID is a configuration fingerprint.
CREATE TABLE letter_provider_backoff (
    provider_id text PRIMARY KEY,
    retry_at timestamptz NOT NULL
);

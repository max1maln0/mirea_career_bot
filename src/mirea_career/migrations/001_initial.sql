CREATE TABLE consultations (
    id uuid PRIMARY KEY,
    owner bigint NOT NULL,
    payload jsonb NOT NULL,
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE
);
CREATE INDEX by_owner ON consultations(owner, seq DESC);
CREATE INDEX by_meeting_day ON consultations ((payload #>> '{meeting,date}'));
CREATE INDEX by_proposal_day ON consultations ((payload #>> '{proposal,date}'));
CREATE INDEX active_requests ON consultations (seq DESC) WHERE payload ->> 'outcome' IS NULL;

CREATE TABLE resumes (
    request_id uuid PRIMARY KEY REFERENCES consultations(id) ON DELETE CASCADE,
    content bytea NOT NULL
);
CREATE TABLE link_outbox (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id uuid NOT NULL REFERENCES consultations(id) ON DELETE CASCADE,
    channel text NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    due bigint NOT NULL DEFAULT 0,
    UNIQUE(request_id, channel)
);
CREATE INDEX outbox_due ON link_outbox(due, id);
CREATE TABLE student_profiles (owner bigint PRIMARY KEY, payload jsonb NOT NULL);
CREATE TABLE closures (
    day date PRIMARY KEY,
    version text NOT NULL,
    periods jsonb NOT NULL
);
CREATE TABLE recent_requests (owner bigint NOT NULL, created bigint NOT NULL);
CREATE INDEX by_created ON recent_requests(created);
CREATE INDEX by_sender ON recent_requests(owner);

CREATE TABLE events (
    id uuid PRIMARY KEY,
    starts timestamp NOT NULL,
    published boolean NOT NULL,
    version integer NOT NULL,
    payload jsonb NOT NULL,
    cover bytea
);
CREATE INDEX event_calendar ON events(starts, id);
CREATE TABLE vacancies (
    id uuid PRIMARY KEY,
    payload jsonb NOT NULL,
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE
);

-- The single consultant's calendar and inbox share one revision and one write lock.
CREATE TABLE inbox_state (
    id integer PRIMARY KEY CHECK(id=1),
    revision uuid NOT NULL DEFAULT gen_random_uuid()
);
INSERT INTO inbox_state (id) VALUES (1);

CREATE FUNCTION refresh_inbox() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE inbox_state SET revision=gen_random_uuid() WHERE id=1;
    RETURN NULL;
END;
$$;
CREATE TRIGGER consultations_changed AFTER INSERT OR UPDATE OR DELETE ON consultations
    FOR EACH STATEMENT EXECUTE FUNCTION refresh_inbox();
CREATE TRIGGER closures_changed AFTER INSERT OR UPDATE OR DELETE ON closures
    FOR EACH STATEMENT EXECUTE FUNCTION refresh_inbox();

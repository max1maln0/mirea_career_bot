-- Database.migrate converts these rows before committing this schema.
-- Eight-byte int8send values are temporary and cannot collide with 32-byte tokens.
DROP INDEX by_meeting_day;
DROP INDEX by_proposal_day;
DROP INDEX active_requests;
ALTER TABLE consultations
    ALTER COLUMN owner TYPE bytea USING int8send(owner),
    ALTER COLUMN payload TYPE bytea USING convert_to(payload::text, 'UTF8'),
    ADD COLUMN active boolean,
    ADD COLUMN days bytea[];
ALTER TABLE student_profiles
    ALTER COLUMN owner TYPE bytea USING int8send(owner),
    ALTER COLUMN payload TYPE bytea USING convert_to(payload::text, 'UTF8');
ALTER TABLE events ALTER COLUMN payload TYPE bytea USING convert_to(payload::text, 'UTF8');
ALTER TABLE vacancies ALTER COLUMN payload TYPE bytea USING convert_to(payload::text, 'UTF8');
ALTER TABLE recent_requests ALTER COLUMN owner TYPE bytea USING int8send(owner);
ALTER TABLE cv_sessions ALTER COLUMN owner TYPE bytea USING int8send(owner);
ALTER TABLE cv_documents ALTER COLUMN owner TYPE bytea USING int8send(owner);
ALTER TABLE cv_settings
    ADD COLUMN wrapped_key bytea,
    ALTER COLUMN config DROP DEFAULT,
    ALTER COLUMN config TYPE bytea USING convert_to(config::text, 'UTF8');

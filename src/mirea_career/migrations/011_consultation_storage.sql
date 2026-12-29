-- Existing encrypted PDFs stay in place, including those above the new budget.
-- Match calendar_write's lock order. No writes may slip between counting and
-- installing the trigger, including from the previous API during rollout.
ALTER TABLE inbox_state ADD COLUMN attachment_bytes bigint NOT NULL DEFAULT 0
    CHECK (attachment_bytes >= 0);
LOCK TABLE resumes IN SHARE ROW EXCLUSIVE MODE;
UPDATE inbox_state SET attachment_bytes = (SELECT COALESCE(sum(octet_length(content)), 0) FROM resumes)
WHERE id = 1;

-- Count committed ciphertext, including imports and cascading removals.
CREATE FUNCTION track_attachment_bytes() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'TRUNCATE' THEN
        UPDATE inbox_state SET attachment_bytes = 0 WHERE id = 1;
    ELSE
        UPDATE inbox_state SET attachment_bytes = attachment_bytes
            + COALESCE(octet_length(NEW.content), 0)
            - COALESCE(octet_length(OLD.content), 0)
        WHERE id = 1;
    END IF;
    RETURN NULL;
END;
$$;
CREATE TRIGGER attachment_size_changed AFTER INSERT OR UPDATE OF content OR DELETE ON resumes
    FOR EACH ROW EXECUTE FUNCTION track_attachment_bytes();
CREATE TRIGGER attachments_cleared AFTER TRUNCATE ON resumes
    FOR EACH STATEMENT EXECUTE FUNCTION track_attachment_bytes();

-- Existing drafts and archived records stay private until explicitly published.
ALTER TABLE vacancies ADD COLUMN published_at timestamptz;
CREATE INDEX published_vacancies ON vacancies (published_at DESC, seq DESC)
    WHERE published_at IS NOT NULL;

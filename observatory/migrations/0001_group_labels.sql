-- Apply explicitly to an archive with foreign-key checking enabled.
-- On an error, the caller must roll back the transaction.
BEGIN IMMEDIATE;

ALTER TABLE events ADD COLUMN label_title TEXT;
ALTER TABLE events ADD COLUMN label_article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL;
ALTER TABLE events ADD COLUMN label_tags TEXT NOT NULL DEFAULT '[]' CHECK (
    CASE WHEN json_valid(label_tags)
        THEN json_type(label_tags) = 'array' AND json_array_length(label_tags) = 0
        ELSE 0
    END
);
ALTER TABLE events ADD COLUMN label_method TEXT;
ALTER TABLE events ADD COLUMN label_version TEXT;
ALTER TABLE events ADD COLUMN label_title_score REAL CHECK (label_title_score BETWEEN -1 AND 1);
ALTER TABLE events ADD COLUMN label_tags_score REAL CHECK (label_tags_score IS NULL);
ALTER TABLE events ADD COLUMN label_updated_at TEXT;

ALTER TABLE topics ADD COLUMN label_title TEXT;
ALTER TABLE topics ADD COLUMN label_article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL;
ALTER TABLE topics ADD COLUMN label_tags TEXT NOT NULL DEFAULT '[]' CHECK (
    CASE WHEN json_valid(label_tags) THEN
        json_type(label_tags) = 'array'
        AND json_array_length(label_tags) IN (0, 2, 3, 4)
        AND (json_array_length(label_tags) = 0 OR (
            json_type(label_tags, '$[0]') IS 'text' AND json_type(label_tags, '$[1]') IS 'text'
        ))
        AND (json_array_length(label_tags) < 3 OR json_type(label_tags, '$[2]') IS 'text')
        AND (json_array_length(label_tags) < 4 OR json_type(label_tags, '$[3]') IS 'text')
    ELSE 0 END
);
ALTER TABLE topics ADD COLUMN label_method TEXT;
ALTER TABLE topics ADD COLUMN label_version TEXT;
ALTER TABLE topics ADD COLUMN label_title_score REAL CHECK (label_title_score BETWEEN -1 AND 1);
ALTER TABLE topics ADD COLUMN label_tags_score REAL CHECK (label_tags_score BETWEEN 0 AND 1);
ALTER TABLE topics ADD COLUMN label_updated_at TEXT;

COMMIT;

-- Apply after 0001_group_labels.sql with foreign-key checking enabled.
BEGIN IMMEDIATE;

ALTER TABLE topics ADD COLUMN label_tag_keys TEXT NOT NULL DEFAULT '[]';

CREATE TABLE pending_event_labels (
    group_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    last_article_id INTEGER NOT NULL
);

CREATE TABLE pending_topic_labels (
    group_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE,
    last_article_id INTEGER NOT NULL
);

CREATE TABLE label_term_embeddings (
    model TEXT NOT NULL REFERENCES embedding_models(id),
    term TEXT NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (model, term)
) WITHOUT ROWID;

-- Existing groups can receive an initial label after the worker is enabled.
INSERT INTO pending_event_labels
SELECT e.id, MAX(m.article_id)
FROM events e JOIN memberships m ON m.event_id = e.id AND m.version = e.version
WHERE e.label_method IS NULL
GROUP BY e.id;

INSERT INTO pending_topic_labels
SELECT t.id, MAX(m.article_id)
FROM topics t JOIN events e ON e.topic_id = t.id AND e.version = t.version
JOIN memberships m ON m.event_id = e.id AND m.version = t.version
WHERE t.label_method IS NULL
GROUP BY t.id;

INSERT INTO archive_state (key, value) VALUES ('group_label_schema', '2');

COMMIT;

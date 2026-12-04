-- Replace only the topic tag constraint and preserve the existing topic IDs and references.
BEGIN IMMEDIATE;

CREATE TEMP TABLE saved_topic_tags (id INTEGER PRIMARY KEY, tags TEXT NOT NULL);
INSERT INTO saved_topic_tags
SELECT t.id, (SELECT json_group_array(value) FROM json_each(t.label_tags) WHERE trim(value) <> '')
FROM topics t WHERE json_array_length(t.label_tags) > 0;

ALTER TABLE topics DROP COLUMN label_tags;
ALTER TABLE topics ADD COLUMN label_tags TEXT NOT NULL DEFAULT '["Topic to review"]' CHECK (
    CASE WHEN json_valid(label_tags) THEN
        json_type(label_tags) = 'array'
        AND json_array_length(label_tags) BETWEEN 1 AND 4
        AND json_type(label_tags, '$[0]') IS 'text' AND trim(json_extract(label_tags, '$[0]')) <> ''
        AND (json_array_length(label_tags) < 2 OR (
            json_type(label_tags, '$[1]') IS 'text' AND trim(json_extract(label_tags, '$[1]')) <> ''
        ))
        AND (json_array_length(label_tags) < 3 OR (
            json_type(label_tags, '$[2]') IS 'text' AND trim(json_extract(label_tags, '$[2]')) <> ''
        ))
        AND (json_array_length(label_tags) < 4 OR (
            json_type(label_tags, '$[3]') IS 'text' AND trim(json_extract(label_tags, '$[3]')) <> ''
        ))
    ELSE 0 END
);
UPDATE topics
SET label_tags = (SELECT tags FROM saved_topic_tags WHERE id = topics.id)
WHERE id IN (SELECT id FROM saved_topic_tags WHERE tags <> '[]');
UPDATE topics
SET label_tag_keys = '[]', label_tags_score = NULL
WHERE label_tags = '["Topic to review"]';
DROP TABLE saved_topic_tags;

UPDATE archive_state SET value = '3' WHERE key = 'group_label_schema';
COMMIT;

import sqlite3
import unittest
from pathlib import Path

OBSERVATORY = Path(__file__).resolve().parents[1] / "observatory"
MIGRATION = OBSERVATORY / "migrations" / "0001_group_labels.sql"


class LabelMigrationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript((OBSERVATORY / "schema.sql").read_text(encoding="utf-8"))
        self.db.executescript("""
            INSERT INTO publishers VALUES (1, 'Sample News', 'sample.test');
            INSERT INTO articles (
                id, canonical_url, url, publisher_id, title, description, language, published_at, publication_day
            ) VALUES (
                1, 'https://sample.test/1', 'https://sample.test/1', 1,
                'A synthetic title for the first article', '', 'en', '2026-11-04', '2026-11-04'
            );
            INSERT INTO clustering_versions (id, parameters, created_at) VALUES ('v1', '{}', '2026-11-04');
            INSERT INTO topics VALUES (1, 'v1', 'en', 'Original topic', 'a', 'b', X'00', X'00');
            INSERT INTO events VALUES (1, 'v1', 1, 1, 'en', 'Original event', 'a', 'b', X'00', X'00');
            INSERT INTO memberships VALUES (1, 'v1', 1, 1);
        """)

    def migrate(self):
        with self.db:
            self.db.executescript(MIGRATION.read_text(encoding="utf-8"))

    def test_preserves_legacy_rows_and_checks_article_reference(self):
        self.migrate()
        for table, label in (("events", "Original event"), ("topics", "Original topic")):
            row = self.db.execute(f"""
                SELECT label, label_title, label_article_id, label_tags, label_method, label_version,
                    label_title_score, label_tags_score, label_updated_at FROM {table}
            """).fetchone()
            self.assertEqual(row, (label, None, None, "[]", None, None, None, None, None))
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(f"UPDATE {table} SET label_article_id = 91")
            self.db.execute(f"UPDATE {table} SET label_article_id = 1")
        self.assertEqual(self.db.execute("SELECT * FROM memberships").fetchone(), (1, "v1", 1, 1.0))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.db.execute("DELETE FROM memberships")
        self.db.execute("DELETE FROM articles WHERE id = 1")
        for table in ("events", "topics"):
            self.assertIsNone(self.db.execute(f"SELECT label_article_id FROM {table}").fetchone()[0])

    def test_enforces_tag_kind_and_score(self):
        self.migrate()
        for valid in ('[]', '["Mars", "Lander"]', '["one", "two", "three", "four"]'):
            self.db.execute("UPDATE topics SET label_tags = ?, label_tags_score = 0.75", (valid,))
        for invalid in ('[', '{}', 'null', '["Mars"]', '["Mars", 1]', '[1,2,3]', '["a","b","c","d","e"]'):
            with self.subTest(value=invalid), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("UPDATE topics SET label_tags = ?", (invalid,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE events SET label_tags = '[\"Mars\", \"Lander\"]'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE events SET label_title_score = 2")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE topics SET label_tags_score = -1")

    def test_concept_tags_accept_one_and_preserve_saved_tags_and_membership(self):
        self.migrate()
        self.db.executescript((MIGRATION.parent / "0002_label_runtime.sql").read_text(encoding="utf-8"))
        with self.db:
            self.db.execute("UPDATE topics SET label_tags = '[\"Mars\", \"Lander\"]', label_tags_score = 0.75")
            self.db.execute("""
                INSERT INTO topics (id, version, language, label, first_at, last_at, anchor, vector_sum)
                SELECT 2, version, language, label, first_at, last_at, anchor, vector_sum FROM topics WHERE id = 1
            """)
        self.db.executescript((MIGRATION.parent / "0003_topic_concept_tags.sql").read_text(encoding="utf-8"))
        self.assertEqual(
            self.db.execute("SELECT label_tags, label_tags_score FROM topics ORDER BY id").fetchall(),
            [('[\"Mars\",\"Lander\"]', 0.75), ('[\"Topic to review\"]', None)],
        )
        self.db.execute("UPDATE topics SET label_tags = '[\"Spacecraft\"]' WHERE id = 2")
        for invalid in ("[]", "[null]", '[\"  \"]', '[\"a\",\"b\",\"c\",\"d\",\"e\"]'):
            with self.subTest(value=invalid), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("UPDATE topics SET label_tags = ?", (invalid,))
        self.assertEqual(self.db.execute("SELECT label_tags FROM events").fetchone()[0], "[]")
        self.assertEqual(self.db.execute("SELECT * FROM memberships").fetchone(), (1, "v1", 1, 1.0))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_rolls_back_all_new_columns_on_failure(self):
        self.db.execute("ALTER TABLE topics ADD COLUMN label_title TEXT")
        with self.assertRaises(sqlite3.OperationalError):
            self.migrate()
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(events)")}
        self.assertNotIn("label_title", columns)
        self.assertEqual(self.db.execute("SELECT label FROM events").fetchone(), ("Original event",))

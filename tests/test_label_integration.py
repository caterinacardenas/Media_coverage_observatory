import json
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from observatory.archive import Archive, label_runtime_ready
from observatory.clustering import ClusteringSettings, ClusterWorker, EmbeddingError
from observatory.demo import DEMO_TOPIC_THRESHOLD, DemoEmbedder, STORIES, build_demo
from observatory.label_worker import GroupLabeler
from observatory.models import CollectionResult, ROME, Window, utc_now
from observatory.topic_concepts import UNRESOLVED_TOPIC_TAG
from observatory.web import create_app


class TemporaryTermFailure(DemoEmbedder):
    fail_terms = False

    def embed(self, texts):
        if self.fail_terms and any("\n" not in text for text in texts):
            raise EmbeddingError("Temporary term embedding failure")
        return super().embed(texts)


class LabelIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import spacy

            cls.nlp = spacy.load("en_core_web_sm", exclude=["parser"])
        except (ImportError, OSError) as error:
            raise unittest.SkipTest("Install the experimental spaCy dependencies") from error

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.archive = Archive(Path(temporary.name) / "demo.sqlite3")
        self.archive.initialize()
        self.now = utc_now()
        anchor = self.now.astimezone(ROME).date() - timedelta(days=1)
        self.archive.prepare("demo", demo_day=anchor.isoformat())
        self.results = list(build_demo(anchor, self.now))
        for result in self.results:
            self.archive.stage(result)
        self.embedder = TemporaryTermFailure()
        self.settings = ClusteringSettings(topic_threshold=DEMO_TOPIC_THRESHOLD)
        self.labeler = GroupLabeler(self.archive, self.embedder, self.nlp, clock=lambda: self.now)
        self.worker = ClusterWorker(self.archive, self.settings, self.embedder, labels=self.labeler)

    def test_migrated_demo_shows_central_titles_topic_tags_and_source_links(self):
        original = ClusterWorker(self.archive, self.settings, self.embedder)
        self.assertGreater(original.process(), 0)
        self.archive.migrate_group_labels()
        self.archive.migrate_group_labels()
        self.assertEqual(self.worker.process(), 0)
        with self.archive.transaction() as db:
            self.assertTrue(label_runtime_ready(db))
            topic = db.execute("SELECT * FROM topics WHERE label = ?", (STORIES[0][1],)).fetchone()
            self.assertEqual(topic["label_title"], STORIES[1][1])
            tags = json.loads(topic["label_tags"])
            self.assertTrue(1 <= len(tags) <= 4)
            self.assertNotEqual(tags, [UNRESOLVED_TOPIC_TAG])
            source = db.execute("SELECT url FROM articles WHERE id = ?", (topic["label_article_id"],)).fetchone()["url"]
            event = db.execute(
                "SELECT * FROM events WHERE topic_id = ? AND label = ?", (topic["id"], STORIES[1][1]),
            ).fetchone()
            self.assertEqual(json.loads(event["label_tags"]), [])
            for table in ("events", "topics"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table} WHERE label_method IS NULL").fetchone()[0], 0)
        client = create_app(self.archive).test_client()
        topic_page = client.get(f"/topics/{topic['id']}").get_data(as_text=True)
        # Titolo breve (tag) in evidenza, titolo completo subito sotto e nel tooltip.
        self.assertIn(f'<h1 title="{STORIES[1][1]}">{" · ".join(tags[:3])}</h1>', topic_page)
        self.assertIn(f'<p class="subtitle">{STORIES[1][1]} · <a href="{source}" target="_blank" rel="noopener noreferrer">source article', topic_page)
        event_page = client.get(f"/events/{event['id']}").get_data(as_text=True)
        self.assertIn(f"<h1>{event['label_title']}</h1>", event_page)
        self.assertNotIn(f'<p class="subtitle">{" · ".join(tags)}</p>', event_page)
        self.assertIn(STORIES[1][1], client.get("/").get_data(as_text=True))

    def test_existing_unresolved_topic_is_retried_without_new_ingest(self):
        self.archive.migrate_group_labels()
        self.worker.process()
        with self.archive.transaction(write=True) as db:
            row = db.execute("SELECT id, label_article_id FROM topics WHERE label = ?", (STORIES[0][1],)).fetchone()
            db.execute(
                "UPDATE topics SET label_tags = ?, label_tag_keys = '[]', label_version = 'legacy' WHERE id = ?",
                (json.dumps([UNRESOLVED_TOPIC_TAG]), row["id"]),
            )
        self.assertEqual(self.worker.process(), 0)
        with self.archive.transaction() as db:
            topic = db.execute("SELECT * FROM topics WHERE id = ?", (row["id"],)).fetchone()
            self.assertNotEqual(json.loads(topic["label_tags"]), [UNRESOLVED_TOPIC_TAG])
            self.assertEqual(topic["label_article_id"], row["label_article_id"])

    def test_generic_titles_leave_a_review_tag_and_are_not_retried_each_cycle(self):
        self.archive.migrate_group_labels()
        self.worker.process()
        with self.archive.transaction(write=True) as db:
            topic_id = db.execute("SELECT id FROM topics WHERE label = ?", (STORIES[0][1],)).fetchone()[0]
            db.execute("""
                UPDATE articles SET title = 'Latest news update'
                WHERE id IN (SELECT m.article_id FROM memberships m JOIN events e ON e.id = m.event_id
                             WHERE e.topic_id = ?)
            """, (topic_id,))
            db.execute("UPDATE topics SET label_tags = ?, label_version = 'legacy' WHERE id = ?",
                       (json.dumps([UNRESOLVED_TOPIC_TAG]), topic_id))
        self.worker.process()
        with self.archive.transaction() as db:
            topic = db.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
            self.assertEqual(json.loads(topic["label_tags"]), [UNRESOLVED_TOPIC_TAG])
            self.assertIsNone(topic["label_tags_score"])
            self.assertEqual(topic["label_version"], self.labeler.version)
        self.now += timedelta(minutes=30)
        self.worker.process()
        with self.archive.transaction() as db:
            self.assertEqual(
                db.execute("SELECT label_updated_at FROM topics WHERE id = ?", (topic_id,)).fetchone()[0],
                topic["label_updated_at"],
            )

    def test_label_jobs_resume_after_failure_and_recalculate_only_changed_groups(self):
        self.archive.migrate_group_labels()
        self.embedder.fail_terms = True
        with self.assertRaises(EmbeddingError):
            self.worker.process()
        with self.archive.transaction() as db:
            self.assertGreater(db.execute("SELECT COUNT(*) FROM memberships").fetchone()[0], 0)
            self.assertGreater(db.execute("SELECT COUNT(*) FROM pending_topic_labels").fetchone()[0], 0)
        self.embedder.fail_terms = False
        self.assertEqual(self.worker.process(), 0)

        def stamps():
            with self.archive.transaction() as db:
                return {
                    (table, row["id"]): row["label_updated_at"]
                    for table in ("events", "topics")
                    for row in db.execute(f"SELECT id, label_updated_at FROM {table}")
                }

        before = stamps()
        self.now += timedelta(minutes=30)
        self.assertEqual(self.worker.process(), 0)
        self.assertEqual(stamps(), before)

        story = next(item for item in self.results[-1].articles if item.description == STORIES[1][2])
        later = replace(
            story, external_id="extra-demo-article", url=story.url + "-extra",
            canonical_url=story.canonical_url + "-extra", published_at=story.published_at + timedelta(minutes=1),
        )
        result = CollectionResult("Demonstration corpus", {}, Window.for_day(later.published_at.date()), self.now)
        result.articles.append(later)
        self.archive.stage(result)
        self.assertEqual(self.worker.process(), 1)
        after = stamps()
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual(sorted(table for (table, key), value in before.items()
                                if after[table, key] != value), ["events", "topics"])

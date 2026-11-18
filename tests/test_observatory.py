"""Verifiche sui confini temporali, sull'idempotenza e sui conteggi delle viste."""

import io
import json
import re
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from observatory.archive import Archive, get_state
from observatory.clustering import ClusterWorker, ClusteringSettings, EmbeddingError, Ollama
from observatory.models import Article, CollectionResult, ScopeResult, Window, utc_now, utc_text
from observatory.reports import archive_summary, chart_data, coverage_by_day, event_day
from observatory.sources import GNews, Sampling
from observatory.web import create_app

DAY = date(2025, 11, 18)


def payload(uid, title, *, outlet="one", published_at=None, url=None):
    published_at = published_at or Window.for_day(DAY).start + timedelta(hours=10)
    return {
        "id": uid, "title": title, "description": None,
        "url": url or f"https://{outlet}.example/{uid}",
        "publishedAt": utc_text(published_at),
        "source": {"name": outlet.title(), "url": f"https://{outlet}.example"},
    }


class TestEmbedder:
    cache_key = '["fixture","vectors-v1"]'
    vectors = {
        "Harbor trial": [0.89, 0.45, 0, 0],
        "Harbor opening": [0.89, 0, 0.45, 0],
        "Research grant": [0, 0, 0, 1],
    }

    def __init__(self):
        self.calls = []
        self.available = True

    def embed(self, texts):
        self.calls.extend(texts)
        if not self.available:
            raise EmbeddingError("Unavailable in test")
        return [self.vectors[text] for text in texts]


class SourceTests(unittest.TestCase):
    def test_gnews_auth_pagination_and_normalization(self):
        source = GNews("fixture-key", Sampling(categories=("general",), page_size=1, pages=2))
        window = Window.for_day(DAY)
        responses = [
            {"totalArticles": 3, "articles": [payload("1", "Harbor trial")]},
            {"totalArticles": 3, "articles": [payload("2", "Research grant", published_at=window.end)]},
        ]
        with patch("observatory.sources.urlopen", side_effect=[
            io.BytesIO(json.dumps(response).encode("utf-8")) for response in responses
        ]) as opener:
            result = source.collect(window)
        self.assertEqual(result.status, "partial")
        self.assertEqual(len(result.articles), 1)
        self.assertEqual(result.articles[0].language, "en")
        self.assertEqual(result.articles[0].description, "")
        self.assertEqual(result.scopes[0].skipped, 1)
        self.assertTrue(result.scopes[0].limited)
        for page, call in enumerate(opener.call_args_list, 1):
            request = call.args[0]
            parameters = parse_qs(urlsplit(request.full_url).query)
            self.assertEqual(parameters["page"], [str(page)])
            self.assertEqual(parameters["to"], [(window.end - timedelta(milliseconds=1)).isoformat(timespec="milliseconds")])
            self.assertEqual(request.get_header("X-api-key"), "fixture-key")
            self.assertNotIn("fixture-key", request.full_url)

    def test_quota_failure_stops_other_scopes(self):
        source = GNews("fixture-key", Sampling(categories=("general", "world")))
        error = HTTPError("https://gnews.io", 429, "Too Many Requests", {}, io.BytesIO())
        with patch("observatory.sources.urlopen", side_effect=error) as opener:
            result = source.collect(Window.for_day(DAY))
        self.assertEqual(opener.call_count, 1)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.scopes[1].requests, 0)

    def test_day_length_follows_rome(self):
        spring, autumn = (Window.for_day(day) for day in (date(2025, 3, 30), date(2025, 10, 26)))
        self.assertEqual(spring.end - spring.start, timedelta(hours=23))
        self.assertEqual(autumn.end - autumn.start, timedelta(hours=25))

    def test_ollama_batches_titles_and_descriptions(self):
        output = {"embeddings": [[0.1, 0.9], [0.8, 0.3]]}
        with patch.dict("os.environ", {
            "OBS_OLLAMA_URL": "http://127.0.0.1:54321/",
            "OBS_EMBEDDING_MODEL": "fixture-model",
        }), patch("observatory.clustering.urlopen", return_value=io.BytesIO(json.dumps(output).encode())) as opener:
            vector_batch = Ollama().embed(["Title\nDescription", "Title only"])
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:54321/api/embed")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {
            "model": "fixture-model", "input": ["Title\nDescription", "Title only"], "truncate": True,
        })
        self.assertEqual(vector_batch, output["embeddings"])


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as temporary_file:
            path = Path(temporary_file.name)
        self.addCleanup(path.unlink, missing_ok=True)
        self.archive = Archive(path)
        self.archive.initialize()
        self.archive.prepare("news")
        self.embedder = TestEmbedder()
        self.settings = ClusteringSettings()
        self.worker = ClusterWorker(self.archive, self.settings, self.embedder)

    def stage(self, items, *, window=None, source="GNews", scope=None):
        articles = [Article.normalize(item, "en") for item in items]
        return self.archive.stage(CollectionResult(
            source, {"endpoint": "fixture"}, window or Window.for_day(DAY), utc_now(),
            articles, [scope or ScopeResult("test", received=len(items))],
        ))

    def test_deduplication_and_two_clustering_levels(self):
        initial = [
            payload("1", "Harbor trial"),
            payload("1-copy", "Harbor trial", url="https://one.example/1?utm_source=x#top"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Harbor opening"),
            payload("4", "Research grant"),
        ]
        self.assertEqual(self.stage(initial)[1], 4)
        self.assertEqual(self.stage(initial)[1], 0)
        self.assertEqual(self.stage(initial[:1], source="Second dataset")[1], 0)
        self.assertEqual(self.worker.process(), 4)
        self.assertEqual(self.worker.process(), 0)
        self.assertEqual(len(self.embedder.calls), 4)
        with self.archive.transaction() as connection:
            events, stats, _, _ = event_day(connection, self.worker.version, DAY, None, 1)
            self.assertEqual((stats["articles"], stats["outlets"], stats["events"]), (4, 2, 3))
            self.assertEqual((events[0]["label"], events[0]["articles"]), ("Harbor trial", 2))
            rows = connection.execute("SELECT label, topic_id FROM events").fetchall()
            topic_ids = {row["label"]: row["topic_id"] for row in rows}
            self.assertEqual(topic_ids["Harbor trial"], topic_ids["Harbor opening"])
            self.assertNotEqual(topic_ids["Harbor trial"], topic_ids["Research grant"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM article_origins").fetchone()[0], 5)

    def test_recovers_staged_and_late_articles(self):
        self.stage([payload("1", "Harbor trial")])
        self.embedder.available = False
        with self.assertRaises(EmbeddingError):
            self.worker.process()
        with self.archive.transaction() as connection:
            self.assertIsNone(archive_summary(connection)["last_success"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0], 1)
        self.embedder.available = True
        self.assertEqual(self.worker.process(), 1)
        previous_day = Window.for_day(DAY - timedelta(days=1))
        self.stage([payload("2", "Harbor trial", published_at=previous_day.start)], window=previous_day)
        self.assertEqual(self.worker.process(), 1)
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 1)
            self.assertIsNotNone(archive_summary(connection)["last_success"])

    def test_rebuild_caches_embeddings_and_keeps_old_links(self):
        self.stage([payload("1", "Harbor trial"), payload("2", "Harbor opening")])
        self.worker.process()
        with self.archive.transaction() as connection:
            old_event = connection.execute("SELECT id FROM events LIMIT 1").fetchone()[0]
        rebuilt = ClusterWorker(self.archive, replace(self.settings, event_threshold=0.75), self.embedder)
        with self.assertRaises(ValueError):
            rebuilt.verify_active()
        self.assertEqual(rebuilt.process(rebuild=True), 2)
        self.assertEqual(len(self.embedder.calls), 2)
        with self.archive.transaction() as connection:
            self.assertEqual(get_state(connection, "active_clustering"), rebuilt.version)
            self.assertEqual(connection.execute(
                "SELECT COUNT(*) FROM events WHERE version = ?", (rebuilt.version,)
            ).fetchone()[0], 1)
        self.assertEqual(create_app(self.archive).test_client().get(f"/events/{old_event}").status_code, 200)

    def test_covered_zero_and_acquisition_gap_are_distinct(self):
        midnight = Window.for_day(DAY).start
        midday = midnight + timedelta(hours=12)
        tomorrow = Window.for_day(DAY + timedelta(days=1))
        self.stage([], window=Window(midnight, midday))
        self.stage([], window=Window(midday, tomorrow.start))
        self.stage([], window=tomorrow, scope=ScopeResult("error", error="Simulated quota failure"))
        self.worker.process()
        with self.archive.transaction() as connection:
            days = coverage_by_day(connection, DAY, DAY + timedelta(days=1))
        chart = chart_data(days, [{"id": 1, "label": "Event", "totals": {}}])
        self.assertEqual([day["status"] for day in days], ["covered", "missing"])
        self.assertEqual(chart["series"][0]["points"], [0, None])

    def test_dashboard_counts_match_archive_and_original_links(self):
        self.stage([
            payload("1", "Harbor trial"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Research grant"),
        ])
        self.worker.process()
        with self.archive.transaction() as connection:
            event = connection.execute("SELECT id, topic_id FROM events WHERE label = 'Harbor trial'").fetchone()
            outlet = connection.execute("SELECT id FROM publishers WHERE name = 'Two'").fetchone()[0]
        client = create_app(self.archive).test_client()
        query = f"?day={DAY}&start={DAY}&end={DAY}&outlet={outlet}"
        home = client.get("/" + query)
        self.assertEqual(home.status_code, 200)
        data = re.search(rb'<script type="application/json">(.*?)</script>', home.data).group(1)
        self.assertEqual(json.loads(data)["series"][0]["points"], [1])
        response = client.get(f"/events/{event['id']}" + query)
        self.assertIn(b'https://two.example/2', response.data)
        self.assertNotIn(b'https://one.example/1', response.data)
        self.assertIn(b'Coverage peaks', client.get(f"/topics/{event['topic_id']}" + query).data)
        self.assertIn(b'Article dates in the archive', client.get("/coverage" + query).data)
        self.assertEqual(client.get("/?start=invalid").status_code, 400)
        self.assertEqual(client.get("/events/9999").status_code, 404)


if __name__ == "__main__":
    unittest.main()

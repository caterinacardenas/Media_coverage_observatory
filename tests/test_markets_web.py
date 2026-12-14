"""Checks that the optional market pages can be previewed without external data."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from observatory.archive import Archive
from observatory.markets.demo import build_demo
from observatory.markets.web import results_path
from observatory.web import create_app


class MarketsWebTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = Archive(self.root / "news.sqlite3")
        self.archive.initialize()

    def application(self, path=""):
        with patch.dict("os.environ", {"OBS_MARKETS_DB_PATH": str(path)}):
            return create_app(self.archive)

    def test_feature_hidden_without_markets_database(self):
        client = self.application().test_client()
        self.assertEqual(client.get("/healthz").status_code, 200)
        self.assertEqual(client.get("/markets").status_code, 404)
        self.assertEqual(client.get("/markets/NSTAR").status_code, 404)
        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertNotIn(b'href="/markets"', home.data)

    def test_overview_and_company_render_with_synthetic_data(self):
        with patch("observatory.sources.urlopen") as network:
            markets = build_demo(self.root / "markets-demo.sqlite3")
            build_demo(markets)
        network.assert_not_called()
        client = self.application(markets).test_client()
        before = markets.read_bytes()
        home = client.get("/")
        self.assertIn(b'href="/markets"', home.data)
        overview = client.get("/markets")
        self.assertEqual(overview.status_code, 200)
        for label in (b"Example data", b"When a company is in the news", b"The four questions", b"How we measure",
                      b"When each company made news, day by day",
                      b"The four answers", b"View the numbers",
                      b"What it cannot tell", b'id="markets-data"', b"answer-H4"):
            self.assertIn(label, overview.data)
        self.assertNotIn(b"All categories", overview.data)
        data = overview.data.decode()
        payload = json.loads(data.split('id="markets-data">', 1)[1].split("</script>", 1)[0])
        self.assertTrue(payload["points"])
        self.assertEqual(len(payload["event"]["difference"]), 2)
        detail = client.get("/markets/NSTAR")
        self.assertEqual(detail.status_code, 200)
        for label in (b"Northstar Computing", b"Day by day", b"Headlines", b"Next 5", b"No data",
                      b'data-legend="company-scatter"', b'id="company-data"'):
            self.assertIn(label, detail.data)
        self.assertNotIn(b"Latest headlines", detail.data)
        day = client.get("/markets/NSTAR?day=2026-10-07&page=2")
        self.assertEqual(day.status_code, 200)
        self.assertIn(b"Showing 6\xe2\x80\x9310 of 25 stored headlines", day.data)
        fragment = client.get("/markets/NSTAR?day=2026-10-07&fragment=articles")
        self.assertEqual(fragment.status_code, 200)
        self.assertNotIn(b"<html", fragment.data)
        self.assertIn(b"Previous day", fragment.data)
        self.assertEqual(client.get("/markets/NSTAR?day=2026-10-10").status_code, 404)
        self.assertEqual(client.get("/markets/NSTAR?day=tomorrow").status_code, 400)
        self.assertEqual(client.get("/markets/NSTAR?day=2026-10-07&page=9").status_code, 404)
        self.assertEqual(client.get("/markets/UNKNOWN").status_code, 404)
        self.assertEqual(markets.read_bytes(), before)

    def test_result_label_updates_and_missing_file_has_pending_state(self):
        markets = build_demo(self.root / "markets-demo.sqlite3")
        client = self.application(markets).test_client()
        path = results_path(markets)
        results = json.loads(path.read_text())
        self.assertNotIn(b"Official result as of", client.get("/markets").data)
        self.assertFalse(markets.with_suffix(".official.json").exists())
        results["mode"] = "study"
        path.write_text(json.dumps(results))
        self.assertIn(b"Official result as of", client.get("/markets").data)
        results["status"] = "provisional"
        path.write_text(json.dumps(results))
        self.assertIn(b"Official result as of", client.get("/markets").data)
        path.unlink()
        self.assertIn(b"Results pending", client.get("/markets").data)

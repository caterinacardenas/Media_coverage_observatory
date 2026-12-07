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
        for label in (b"Example data", b"Which happened first?", b"Four questions, four answers", b"On big news days",
                      b"Show estimates, uncertainty and sample sizes", b"H4"):
            self.assertIn(label, overview.data)
        detail = client.get("/markets/NSTAR")
        self.assertEqual(detail.status_code, 200)
        for label in (b"Northstar Computing", b"How did the shares move?", b"A reading of 105 means a 5% rise",
                      b"Latest headlines", b"Missing", b"0 articles"):
            self.assertIn(label, detail.data)
        self.assertEqual(client.get("/markets/UNKNOWN").status_code, 404)
        self.assertEqual(markets.read_bytes(), before)

    def test_result_label_updates_and_missing_file_has_pending_state(self):
        markets = build_demo(self.root / "markets-demo.sqlite3")
        client = self.application(markets).test_client()
        path = results_path(markets)
        results = json.loads(path.read_text())
        results["mode"] = "study"
        path.write_text(json.dumps(results))
        self.assertIn(b"Official result as of", client.get("/markets").data)
        results["status"] = "provisional"
        path.write_text(json.dumps(results))
        self.assertIn(b"Provisional, updated daily", client.get("/markets").data)
        path.unlink()
        self.assertIn(b"Results pending", client.get("/markets").data)

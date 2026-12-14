"""Offline checks for prices, results dates, the daily update and the H1–H4 analysis."""

import io
import json
import math
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from random import Random
from unittest.mock import patch
from urllib.error import HTTPError

import numpy as np

from observatory.archive import Archive
from observatory.markets import stats
from observatory.markets.analysis import abnormal, analyze, publish
from observatory.markets.calendar import NYSE_CLOSED_2026, news_window
from observatory.markets.report import report
from observatory.markets.prices import collect_earnings, collect_prices, parse_earnings, session_day
from observatory.markets.store import MarketsStore
from observatory.models import days_between, stable_json, utc_text
from observatory.web import create_app

COMPANIES = {
    "AAA": {"query": '"Alpha Corp"', "name": "Alpha Corp", "symbol": "AAA"},
    "BBB": {"query": '"Beta Inc"', "name": "Beta Inc", "symbol": "BBB"},
    "CCC": {"query": '"Gamma Ltd"', "name": "Gamma Ltd", "symbol": "CCC"},
}
SESSIONS = [day for day in days_between(date(2026, 9, 1), date(2026, 12, 3))
            if day.weekday() < 5 and day not in NYSE_CLOSED_2026]


def payload(values, symbol="AAA"):
    return io.BytesIO(json.dumps({
        "meta": {"symbol": symbol, "exchange_timezone": "America/New_York"},
        "values": [{"datetime": day.isoformat(), "close": str(close)} for day, close in values],
    }).encode())


def build_store(path, *, coupled=True, seed=7):
    """Sessions, news counts and prices in which big news days come with bigger moves."""
    store = MarketsStore(path)
    store.initialize()
    rng = Random(seed)
    history = SESSIONS[21:]
    with store.transaction(write=True) as connection:
        connection.executemany("INSERT INTO sessions VALUES (?, 0)", ((day.isoformat(),) for day in SESSIONS))
        connection.execute("INSERT INTO study_period VALUES (1, ?, ?, ?, ?)",
                           (SESSIONS[1].isoformat(), SESSIONS[20].isoformat(),
                            history[0].isoformat(), history[-1].isoformat()))
        attempt = connection.execute(
            """INSERT INTO api_attempts (provider, batch, request_key, utc_day, started_at, status)
               VALUES ('test', 'test', 'prices', '2026-12-04', '2026-12-04T00:00:00+00:00', 'ok')""").lastrowid
        spy = 100.0
        closes = {ticker: 50.0 for ticker in COMPANIES}
        for index, day in enumerate(SESSIONS):
            market = rng.gauss(0, 0.008)
            spy *= math.exp(market)
            connection.execute("INSERT INTO prices VALUES ('SPY', ?, ?, ?)", (day.isoformat(), spy, attempt))
            for number, (ticker, company) in enumerate(COMPANIES.items()):
                big = index > 22 and rng.random() < 0.12
                total = rng.randrange(30, 60) * (4 if big else 1)
                move = rng.gauss(0, 0.004) + ((0.04 if rng.random() < 0.5 else -0.04) if big and coupled else 0)
                closes[ticker] *= math.exp(market + move)
                connection.execute("INSERT INTO prices VALUES (?, ?, ?, ?)",
                                   (ticker, day.isoformat(), closes[ticker], attempt))
                if index == 0:
                    continue
                window = news_window(SESSIONS[index - 1], day)
                window_attempt = connection.execute(
                    """INSERT INTO api_attempts (provider, batch, request_key, utc_day, started_at, status)
                       VALUES ('gnews', 'test', ?, '2026-12-04', '2026-12-04T00:00:00+00:00', 'ok')""",
                    (stable_json([ticker, day.isoformat(), company["query"]]),)).lastrowid
                missing = index == 40 and number == 0
                connection.execute(
                    "INSERT INTO news_windows VALUES (?, ?, ?, ?, ?, 24, ?, 25, 10, ?, 1, ?)",
                    (ticker, day.isoformat(), company["query"], utc_text(window.start), utc_text(window.end),
                     None if missing else total, "missing" if missing else "observed", window_attempt))
                connection.execute(
                    "INSERT INTO articles VALUES (?, ?, ?, ?, '', 'Example Wire', 'example.com', ?)",
                    (window_attempt, f"https://example.com/{ticker}/{day}", f"https://example.com/{ticker}/{day}",
                     f"{company['name']} headline {day}", utc_text(window.end)))
        connection.execute("INSERT INTO earnings VALUES ('AAA', '0001', '2026-10-28T20:30:00+00:00', ?)",
                           (SESSIONS[40].isoformat(),))
    return store


class VariableTests(unittest.TestCase):
    def test_abnormal_coverage_uses_only_past_days(self):
        values = np.array([1.0, 2.0] * 10 + [5.0, 100.0])
        z = abnormal(values)
        self.assertTrue(np.isnan(z[:15]).all())
        changed = values.copy()
        changed[-1] = -100.0
        self.assertEqual(abnormal(changed)[20], z[20])
        self.assertGreater(z[20], 2)

    def test_ranks_and_spearman_handle_ties(self):
        self.assertEqual(list(stats.ranks([3, 1, 3, 2])), [3.5, 1.0, 3.5, 2.0])
        self.assertAlmostEqual(stats.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(stats.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)

    def test_benjamini_hochberg(self):
        q, significant = stats.benjamini_hochberg([0.01, 0.04, 0.03, math.nan])
        self.assertAlmostEqual(q[0], 0.03)
        self.assertEqual(list(significant), [True, True, True, False])


class ResultsDateTests(unittest.TestCase):
    def test_after_close_filing_goes_to_next_session(self):
        filings = parse_earnings({"filings": {"recent": {
            "form": ["8-K", "10-Q", "8-K"], "items": ["2.02,9.01", "", "5.02"],
            "acceptanceDateTime": ["2026-10-29T20:30:35.000Z", "2026-10-30T12:00:00.000Z",
                                   "2026-10-29T12:00:00.000Z"],
            "accessionNumber": ["a", "b", "c"],
        }}})
        self.assertEqual([accession for accession, _ in filings], ["a"])
        sessions = [date(2026, 10, 29), date(2026, 10, 30), date(2026, 11, 2)]
        self.assertEqual(session_day(filings[0][1], sessions), date(2026, 10, 30))
        before_close = datetime(2026, 10, 29, 19, 59, tzinfo=timezone.utc)  # 15:59 in New York
        self.assertEqual(session_day(before_close, sessions), date(2026, 10, 29))
        friday_evening = datetime(2026, 10, 30, 21, 0, tzinfo=timezone.utc)
        self.assertEqual(session_day(friday_evening, sessions), date(2026, 11, 2))


class CollectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_prices_extend_sessions_and_retry_failures(self):
        store = build_store(self.root / "markets.sqlite3")
        now = datetime(2026, 12, 4, 23, tzinfo=timezone.utc)
        days = SESSIONS + [date(2026, 12, 4)]
        calls = []

        def fake(request, timeout):
            symbol = request.full_url.split("symbol=")[1].split("&")[0]
            calls.append(symbol)
            self.assertIn("adjust=all", request.full_url)
            if symbol == "BBB" and calls.count("BBB") == 1:
                return io.BytesIO(json.dumps({"status": "error", "code": 500}).encode())
            return payload([(day, 10 + index) for index, day in enumerate(days)], symbol)

        with patch("observatory.markets.prices.urlopen", side_effect=fake):
            first = collect_prices(store, "key", COMPANIES, now=now, sleep=lambda _: None)
            second = collect_prices(store, "key", COMPANIES, now=now, sleep=lambda _: None)
        self.assertEqual(first, {"ok": 3, "failed": 1, "skipped": 0, "new_sessions": 1, "sessions_without_spy": []})
        self.assertEqual(second["ok"], 1)
        self.assertEqual(second["skipped"], 3)
        with store.transaction() as connection:
            self.assertEqual(connection.execute("SELECT max(day) FROM sessions").fetchone()[0], "2026-12-04")
            self.assertEqual(connection.execute(
                "SELECT close FROM prices WHERE ticker = 'BBB' AND day = '2026-12-04'").fetchone()[0], 10 + len(SESSIONS))

        # Extending the calendar changes the first session: prices are fetched again and an
        # added day without an SPY close is reported.
        from observatory.markets.calendar import extend_calendar
        added = extend_calendar(store, 2)
        days = [added[1]] + days
        with patch("observatory.markets.prices.urlopen", side_effect=fake):
            third = collect_prices(store, "key", COMPANIES, now=now, sleep=lambda _: None)
        self.assertEqual(third["ok"], 4)
        self.assertEqual(third["sessions_without_spy"], [added[0].isoformat()])

    def test_results_dates_need_a_contact_and_map_to_sessions(self):
        store = build_store(self.root / "markets.sqlite3")
        responses = {
            "company_tickers": {"0": {"ticker": "AAA", "cik_str": 1}, "1": {"ticker": "BBB", "cik_str": 2}},
            "CIK0000000001": {"filings": {"recent": {
                "form": ["8-K"], "items": ["2.02"], "acceptanceDateTime": ["2026-11-05T21:30:00.000Z"],
                "accessionNumber": ["x"]}}},
        }

        def fake(request, timeout):
            self.assertEqual(request.get_header("User-agent"), "Study contact@example.org")
            for key, value in responses.items():
                if key in request.full_url:
                    return io.BytesIO(json.dumps(value).encode())
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)

        with patch("observatory.markets.prices.urlopen", side_effect=fake):
            summary = collect_earnings(store, "Study contact@example.org", COMPANIES,
                                       now=datetime(2026, 12, 4, 23, tzinfo=timezone.utc), sleep=lambda _: None)
        self.assertEqual(summary, {"ok": 1, "failed": 2, "skipped": 0})
        with store.transaction() as connection:
            self.assertEqual(connection.execute("SELECT day FROM earnings WHERE accession = 'x'").fetchone()[0],
                             "2026-11-06")


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_coupled_data_supports_h1(self):
        store = build_store(self.root / "markets.sqlite3")
        results, _ = analyze(store, COMPANIES, repetitions=200)
        h1 = results["hypotheses"][0]
        self.assertEqual(h1["id"], "H1")
        self.assertGreater(h1["interval"][0], 0)
        self.assertEqual(results["status"], "official")
        self.assertEqual(results["windows"]["missing"], 1)
        self.assertEqual(results["days"], len(SESSIONS) - 21)
        self.assertGreater(results["peaks"], 5)
        self.assertGreaterEqual(results["peaks_with_earnings"], results["peaks"])
        self.assertEqual(len(results["lag"]["series"]), 4)
        self.assertEqual([company["ticker"] for company in results["companies"]], ["AAA", "BBB", "CCC"])
        json.dumps(results, allow_nan=False)

    def test_independent_data_leaves_h1_unclear(self):
        store = build_store(self.root / "markets.sqlite3", coupled=False, seed=2)
        results, _ = analyze(store, COMPANIES, repetitions=200)
        low, high = results["hypotheses"][0]["interval"]
        self.assertLess(low, 0)
        self.assertGreater(high, 0)

    def test_rolling_official_result_and_page(self):
        path = self.root / "markets.sqlite3"
        store = build_store(path)
        cutoff = SESSIONS[-1]
        previous, _ = analyze(store, COMPANIES, cutoff=SESSIONS[-3], repetitions=100)
        path.with_suffix(".official.json").write_text(json.dumps(previous))
        results = publish(store, COMPANIES, repetitions=100)
        self.assertEqual(results["status"], "official")
        official = json.loads(path.with_suffix(".official.json").read_text())
        self.assertEqual(official["through"], cutoff.isoformat())
        snapshot = path.with_suffix(f".official.{SESSIONS[-3]}.json")
        self.assertEqual(json.loads(snapshot.read_text()), previous)
        later = publish(store, COMPANIES, repetitions=100)
        self.assertEqual(later["official_as_of"], cutoff.isoformat())
        self.assertEqual(json.loads(path.with_suffix(".official.json").read_text()), later)
        self.assertEqual(json.loads(snapshot.read_text()), previous)
        with store.transaction() as connection:
            first = connection.execute(
                "SELECT rebased_close FROM market_display WHERE ticker = 'SPY' ORDER BY day LIMIT 1").fetchone()[0]
        self.assertEqual(first, 100)

        archive = Archive(self.root / "news.sqlite3")
        archive.initialize()
        with patch.dict("os.environ", {"OBS_MARKETS_DB_PATH": str(path)}):
            client = create_app(archive).test_client()
        overview = client.get("/markets")
        self.assertEqual(overview.status_code, 200)
        self.assertIn(b"Official result as of", overview.data)
        self.assertNotIn(b"Example data", overview.data)
        with patch.dict("os.environ", {"OBS_MARKETS_DB_PATH": str(path)}):
            categories = create_app(archive, category_view=True).test_client()
        self.assertIn(b"All categories", categories.get("/").data)
        markets_page = categories.get("/markets")
        self.assertEqual(markets_page.status_code, 200)
        self.assertNotIn(b"All categories", markets_page.data)
        self.assertNotIn(b"All categories", categories.get("/markets/AAA").data)
        company = client.get("/markets/AAA")
        self.assertEqual(company.status_code, 200)
        for text in (b"Alpha Corp", b"SPY (start = 100)", b"No data", b"\xc2\xb7 results"):
            self.assertIn(text, company.data)


class ReportTests(unittest.TestCase):
    def test_variants_are_read_only(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "markets.sqlite3"
        store = build_store(path)
        companies = {"MSFT": COMPANIES["AAA"], "NKE": COMPANIES["BBB"], "NVDA": COMPANIES["CCC"]}
        before = path.read_bytes()
        output = report(store, {key: companies[key] for key in ("MSFT", "NKE")},
                        extra={"NVDA": companies["NVDA"]}, cutoff=SESSIONS[-1], repetitions=50)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(path.with_suffix(".official.json").exists())
        self.assertEqual(output["main"]["companies"], ["MSFT", "NKE"])
        self.assertEqual(output["without_msft"]["companies"], ["NKE"])
        self.assertEqual(output["threshold_15"]["companies"], ["NKE"])
        self.assertEqual(output["threshold_25"]["companies"], ["MSFT", "NKE", "NVDA"])
        self.assertEqual(output["main"]["status"], "official")
        # The fixture stores prices under AAA, BBB and CCC, so the renamed companies have none.
        self.assertEqual(output["main"]["without_prices"], ["MSFT", "NKE"])
        direct = report(store, COMPANIES, repetitions=50)
        self.assertEqual(direct["main"]["without_prices"], [])
        self.assertIsNone(direct["threshold_25"])
        self.assertEqual([item["id"] for item in output["main"]["hypotheses"]], ["H1", "H2", "H3", "H4"])
        self.assertIn("by_company", output["main"])
        self.assertNotIn("by_company", output["threshold_15"])
        json.dumps(output, allow_nan=False)


class ReviewRoundTests(unittest.TestCase):
    def test_second_round_has_its_own_budget_and_reuses_windows(self):
        from argparse import Namespace

        from observatory.markets import cli

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        store = build_store(root / "markets.sqlite3")
        companies = root / "companies.json"
        companies.write_text(json.dumps([{"ticker": ticker, "query": company["query"]}
                                         for ticker, company in COMPANIES.items()]))
        args = Namespace(command="markets-review", companies=companies, output=root / "round-2",
                         max_requests=1, plan=False, round=2)
        with patch.dict("os.environ", {"OBS_MARKETS_DB_PATH": str(store.path)}), \
                patch("observatory.sources.urlopen") as network, patch("builtins.print"):
            self.assertEqual(cli.run(args, lambda: "key"), 0)
        network.assert_not_called()  # Every preparation window already exists for these queries.
        self.assertTrue((root / "round-2" / "review.csv").is_file())
        self.assertEqual(store.usage("gnews", "review:round-2", "2026-12-04"), ((len(SESSIONS) - 1) * 3, 0))


class PeriodTests(unittest.TestCase):
    def test_one_month_history_moves_preparation_next_to_it(self):
        from observatory.markets.calendar import shorten_period
        from observatory.markets.cli import gnews_daily_cap
        from observatory.markets.news import study_windows

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = build_store(Path(directory.name) / "markets.sqlite3")
        period = shorten_period(store, 21)
        self.assertEqual(period["history_end"], SESSIONS[-1].isoformat())
        self.assertEqual(period["history_start"], SESSIONS[-21].isoformat())
        self.assertEqual(period["prep_end"], SESSIONS[-22].isoformat())
        self.assertEqual(period["prep_start"], SESSIONS[-41].isoformat())
        self.assertEqual(len(study_windows(store)), 20)
        self.assertEqual(len(study_windows(store, historical=True)), 21)
        with self.assertRaises(ValueError):
            shorten_period(store, len(SESSIONS))
        results, _ = analyze(store, COMPANIES, repetitions=50)
        self.assertEqual(results["days"], 21)
        with patch.dict("os.environ", {"OBS_MARKETS_GNEWS_DAILY_CAP": "500"}):
            self.assertEqual(gnews_daily_cap(), 500)
        with patch.dict("os.environ", {"OBS_MARKETS_GNEWS_DAILY_CAP": "900"}), self.assertRaises(ValueError):
            gnews_daily_cap()

    def test_longer_history_extends_the_calendar_backwards(self):
        from observatory.markets.calendar import shorten_period
        from observatory.markets.news import study_windows

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = build_store(Path(directory.name) / "markets.sqlite3")
        with self.assertRaises(ValueError):
            shorten_period(store, len(SESSIONS))
        period = shorten_period(store, len(SESSIONS), extend=True)
        with store.transaction() as connection:
            days = [date.fromisoformat(row[0]) for row in connection.execute("SELECT day FROM sessions ORDER BY day")]
        self.assertEqual(period["history_start"], SESSIONS[0].isoformat())
        self.assertEqual(period["prep_end"], date(2026, 8, 31).isoformat())
        self.assertEqual(len(days), len(SESSIONS) + 21)
        self.assertTrue(all(day.weekday() < 5 for day in days))
        historical = study_windows(store, historical=True)
        self.assertEqual(len(historical), len(SESSIONS))
        self.assertEqual(len(historical | study_windows(store)), len(SESSIONS) + 20)
        # Labor Day stays closed in the added stretch and in the stored one.
        self.assertNotIn(date(2026, 9, 7), days)


class RetryTests(unittest.TestCase):
    def test_retries_respect_requests_made_without_them(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = MarketsStore(Path(directory.name) / "markets.sqlite3")
        store.initialize()
        now = datetime(2026, 12, 10, tzinfo=timezone.utc)
        done = store.reserve("gnews", "review", "done_key", now, daily_cap=10, batch_cap=10)
        failed = store.reserve("gnews", "review", "failed_key", now, daily_cap=10, batch_cap=10)
        with store.transaction(write=True) as connection:
            store.finish(connection, done, now)
            store.finish(connection, failed, now, "HTTP 500")
        self.assertIsNone(store.reserve_retry("gnews", "backfill", "done_key", now, daily_cap=10, batch_cap=10))
        self.assertIsNotNone(store.reserve_retry("gnews", "backfill", "failed_key", now, daily_cap=10, batch_cap=10))
        self.assertIsNone(store.reserve_retry("gnews", "backfill", "failed_key", now, daily_cap=10, batch_cap=10))


if __name__ == "__main__":
    unittest.main()

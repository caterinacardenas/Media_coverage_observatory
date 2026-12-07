"""Offline checks for the market calendar, GNews sampling and request caps."""

import csv
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from observatory.markets.calendar import NYSE_CLOSED_2026, collect_calendar, news_window, study_dates
from observatory.markets.news import BACKFILL_BATCH, REVIEW_BATCH, collect_news, export_review, review_rows, study_windows
from observatory.markets.store import BudgetExhausted, MarketsStore
from observatory.models import days_between, utc_text

TODAY = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)
DECEMBER_3 = date(2026, 12, 3)


def spy_days():
    return [day for day in days_between(date(2026, 7, 1), DECEMBER_3)
            if day.weekday() < 5 and day not in NYSE_CLOSED_2026]


def response(payload):
    return io.BytesIO(json.dumps(payload).encode())


class CalendarTests(unittest.TestCase):
    def test_weekend_across_daylight_saving_changes(self):
        for start, end, hours in (
            (date(2026, 3, 6), date(2026, 3, 9), 71),
            (date(2026, 10, 30), date(2026, 11, 2), 73),
        ):
            with self.subTest(start=start):
                window = news_window(start, end)
                self.assertEqual(window.start.hour, 16)
                self.assertEqual(window.end.hour, 16)
                self.assertEqual((window.end.timestamp() - window.start.timestamp()) / 3600, hours)

    def test_thanksgiving_and_early_close(self):
        window = news_window(date(2026, 11, 25), date(2026, 11, 27))
        self.assertEqual(window.end.hour, 16)
        self.assertEqual((window.end.timestamp() - window.start.timestamp()) / 3600, 48)

    def test_study_dates_and_missing_session_detection(self):
        relevant, period = study_dates(spy_days(), DECEMBER_3)
        self.assertEqual(period, (date(2026, 9, 4), date(2026, 10, 2), date(2026, 10, 5), DECEMBER_3))
        self.assertEqual(relevant[0], date(2026, 9, 3))
        self.assertEqual(len(relevant), 64)
        missing = [day for day in spy_days() if day != date(2026, 11, 4)]
        with self.assertRaisesRegex(ValueError, "differs from"):
            study_dates(missing, DECEMBER_3)


class CollectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out_dir = Path(temp.name)
        self.store = MarketsStore(self.out_dir / "test.sqlite3")
        self.store.initialize()

    def seed_calendar(self, days=None):
        data = {
            "status": "ok",
            "meta": {"symbol": "SPY", "exchange_timezone": "America/New_York"},
            "values": [{"datetime": day.isoformat(), "close": "999.99"} for day in (days or spy_days())],
        }
        with patch("observatory.markets.calendar.urlopen", return_value=response(data)) as opener:
            collect_calendar(self.store, "fixture-secret", max_requests=1, now=TODAY)
            collect_calendar(self.store, "fixture-secret", max_requests=1, now=TODAY)
        return opener

    def test_calendar_request_is_registered_and_reused(self):
        opener = self.seed_calendar()
        opener.assert_called_once()
        request = opener.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "apikey fixture-secret")
        self.assertNotIn("fixture-secret", request.full_url)
        with self.store.transaction() as connection:
            row = connection.execute("SELECT status FROM api_attempts").fetchone()
            self.assertEqual(row["status"], "ok")
            row = connection.execute("SELECT early_close FROM sessions WHERE day = '2026-11-27'").fetchone()
            self.assertEqual(row["early_close"], 1)
        self.assertNotIn(b"999.99", self.store.path.read_bytes())

    def test_refuses_unrelated_sqlite_archive(self):
        unrelated = self.out_dir / "unrelated.sqlite3"
        connection = sqlite3.connect(unrelated)
        connection.execute("CREATE TABLE unrelated (id INTEGER)")
        connection.close()
        original = unrelated.read_bytes()
        with self.assertRaisesRegex(ValueError, "dedicated"):
            MarketsStore(unrelated).initialize()
        self.assertEqual(unrelated.read_bytes(), original)

    def test_backfill_has_separate_windows_and_shared_quota(self):
        self.seed_calendar()
        preparation = study_windows(self.store)
        history = study_windows(self.store, historical=True)
        self.assertEqual(len(preparation), 20)
        self.assertEqual(len(history), 43)
        self.assertEqual(next(iter(history)), DECEMBER_3)
        self.assertFalse(preparation.keys() & history.keys())
        first = history[date(2026, 10, 5)]
        self.assertEqual(first.start.date(), date(2026, 10, 2))
        self.store.reserve("gnews", REVIEW_BATCH, "prep", TODAY, daily_cap=2, batch_cap=600)
        windows = dict(list(history.items())[:2])
        with patch("observatory.sources.urlopen", return_value=response({"totalArticles": 0, "articles": []})) as opener, patch(
            "observatory.markets.news.utc_now", return_value=TODAY,
        ), patch("observatory.markets.news.sleep"):
            collect_news(self.store, "fixture-secret", {"TCO": '"Test"'}, windows,
                         batch=BACKFILL_BATCH, daily_cap=2, batch_cap=2)
        opener.assert_called_once()
        self.assertEqual(self.store.usage("gnews", BACKFILL_BATCH, TODAY.date().isoformat()), (2, 1))

    def test_shared_daily_quota_and_unresolved_attempt(self):
        for number in range(79):
            self.store.reserve("gnews", "backfill", f"window-{number}", TODAY, daily_cap=80, batch_cap=80)
        self.assertIsNotNone(self.store.reserve("gnews", REVIEW_BATCH, "request-a", TODAY,
                                               daily_cap=80, batch_cap=600))
        with self.assertRaises(BudgetExhausted):
            self.store.reserve("gnews", "live", "request-b", TODAY, daily_cap=80, batch_cap=600)
        day_after = TODAY + timedelta(days=1)
        self.assertIsNone(self.store.reserve("gnews", REVIEW_BATCH, "request-a", day_after,
                                            daily_cap=80, batch_cap=600))
        self.assertIsNotNone(self.store.reserve("gnews", "live", "request-b", day_after,
                                               daily_cap=80, batch_cap=600))

    def test_gnews_query_truncation_and_csv(self):
        self.seed_calendar()
        day, window = next(iter(study_windows(self.store).items()))
        queries = {"TCO": '"Test Company"'}
        data = {
            "totalArticles": 45,
            "articles": [{
                "title": "=Synthetic test", "description": "Fixture", "url": "https://example.test/one",
                "publishedAt": utc_text(window.start + timedelta(minutes=5)),
                "source": {"name": "Example", "url": "https://example.test"},
            }],
        }
        with patch("observatory.sources.urlopen", return_value=response(data)) as opener, patch(
            "observatory.markets.news.utc_now", return_value=TODAY,
        ), patch("observatory.markets.news.sleep"):
            collect_news(self.store, "fixture-secret", queries, {day: window}, batch=REVIEW_BATCH, daily_cap=80, batch_cap=600)
            collect_news(self.store, "fixture-secret", queries, {day: window}, batch=REVIEW_BATCH, daily_cap=80, batch_cap=600)
        opener.assert_called_once()
        query = parse_qs(urlsplit(opener.call_args.args[0].full_url).query)
        self.assertEqual(query["in"], ["title,description"])
        self.assertEqual(query["lang"], ["en"])
        self.assertEqual(query["sortby"], ["publishedAt"])
        self.assertEqual(query["page"], ["1"])
        self.assertEqual(query["max"], ["25"])
        rows = review_rows(self.store, queries, {day: window})
        self.assertEqual((rows[0]["status"], rows[0]["total_articles"], rows[0]["page_truncated"]), ("partial", 45, 1))
        export_review(self.store, queries, 1, rows, self.out_dir)
        with (self.out_dir / "review.csv").open(newline="") as sample:
            self.assertEqual(next(csv.DictReader(sample))["title"], "'=Synthetic test")
        with (self.out_dir / "review-volume.csv").open(newline="") as volume:
            row = next(csv.DictReader(volume))
            self.assertEqual(row["zero_coverage_days"], "0")
            self.assertEqual(row["distinct_coverage_counts"], "1")
        (self.out_dir / "review.csv").write_text("manual annotation")
        export_review(self.store, queries, 1, rows, self.out_dir)
        self.assertEqual((self.out_dir / "review.csv").read_text(), "manual annotation")

    def test_quota_error_survives_restart(self):
        self.seed_calendar()
        day, window = next(iter(study_windows(self.store).items()))
        error = HTTPError("https://gnews.io", 403, "Quota", {}, io.BytesIO())
        queries = {"TCO": '"Test"', "ORC": '"Other"'}
        with patch("observatory.sources.urlopen", side_effect=error) as opener, patch(
            "observatory.markets.news.utc_now", return_value=TODAY,
        ), patch("observatory.markets.news.sleep"):
            collect_news(self.store, "fixture-secret", queries, {day: window}, batch=REVIEW_BATCH, daily_cap=80, batch_cap=600)
            collect_news(self.store, "fixture-secret", queries, {day: window}, batch=REVIEW_BATCH, daily_cap=80, batch_cap=600)
        opener.assert_called_once()
        self.assertEqual(self.store.usage("gnews", REVIEW_BATCH, TODAY.date().isoformat()), (1, 1))
        rows = review_rows(self.store, queries, {day: window})
        self.assertEqual((rows[0]["status"], rows[0]["total_articles"]), ("missing", None))

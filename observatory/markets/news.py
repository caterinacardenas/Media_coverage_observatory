"""One GNews Search request per company and study session."""

import csv
import io
import json
import logging
import random
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import median
from time import monotonic, sleep

from ..models import stable_json, utc_now, utc_text
from ..sources import GNews, Sampling
from .calendar import news_window
from .store import BudgetExhausted

LOG = logging.getLogger("observatory.markets")
REVIEW_BATCH = "review:initial"
BACKFILL_BATCH = "backfill:historical"
LIVE_BATCH = "live:daily"
REVIEW_SEED = 20261204


class CompanyNews(GNews):
    def _page(self, parameters):
        return super()._page({**parameters, "in": "title,description"})


def load_queries(path):
    try:
        companies = json.loads(path.read_text(encoding="utf-8"))
        queries = {item["ticker"]: item["query"] for item in companies}
        valid = len(queries) == len(companies) and all(
            isinstance(ticker, str) and ticker and isinstance(query, str) and 0 < len(query) <= 200
            for ticker, query in queries.items()
        )
    except (KeyError, TypeError, ValueError):
        raise ValueError("Invalid review company list") from None
    if not valid or not queries:
        raise ValueError("Review company list requires unique tickers and queries of up to 200 characters")
    return queries



def load_companies(path):
    """Ticker → query, display name and price symbol. Name and symbol are optional in the file."""
    queries = load_queries(path)
    companies = json.loads(path.read_text(encoding="utf-8"))
    result = {}
    for item in companies:
        name, symbol = item.get("name") or item["ticker"], item.get("symbol") or item["ticker"]
        if not all(isinstance(value, str) and 0 < len(value) <= 120 for value in (name, symbol)):
            raise ValueError("Company names and symbols must be short text")
        result[item["ticker"]] = {"query": queries[item["ticker"]], "name": name, "symbol": symbol}
    return result


def live_windows(store):
    """Windows for the sessions after the historical period, oldest first."""
    period = store.period()
    if period is None:
        raise ValueError("Acquire and verify the SPY calendar before collecting news windows")
    with store.transaction() as connection:
        days = [date.fromisoformat(row["day"]) for row in connection.execute(
            "SELECT day FROM sessions WHERE day >= ? ORDER BY day", (period["history_end"],),
        )]
    return dict((day, news_window(previous, day)) for previous, day in zip(days, days[1:]))

def study_windows(store, *, historical=False):
    period = store.period()
    if period is None:
        raise ValueError("Acquire and verify the SPY calendar before collecting news windows")
    first, last = ("history_start", "history_end") if historical else ("prep_start", "prep_end")
    with store.transaction() as connection:
        days = [
            date.fromisoformat(row["day"]) for row in connection.execute(
                """SELECT day FROM sessions WHERE day BETWEEN
                     (SELECT max(day) FROM sessions WHERE day < ?) AND ?
                   ORDER BY day""",
                (period[first], period[last]),
            )
        ]
    return dict(reversed([(day, news_window(previous, day)) for previous, day in zip(days, days[1:])]))


def request_error(scope):
    if scope.error:
        if scope.error.startswith("HTTP "):
            return " ".join(scope.error.split()[:2])
        if scope.error == "Plan restrictions were reported for this window":
            return "Plan restrictions"
        return "Invalid or unavailable GNews response"
    return None


def collect_window(store, key, ticker, query, day, window, attempt_id):
    sampling = Sampling(language="en", query=query, page_size=25, pages=1)
    result = CompanyNews(key, sampling).collect(window)
    scope = result.scopes[0]
    error = request_error(scope)
    total = scope.reported if error is None else None
    truncated = total is not None and total > scope.received
    if error is not None and not result.articles:
        status = "missing"
    elif error is not None or scope.skipped or total is None or scope.limited:
        status = "partial"
    else:
        status = "observed"
    start, end = utc_text(window.start), utc_text(window.end)
    duration = (window.end.timestamp() - window.start.timestamp()) / 3600
    with store.transaction(write=True) as connection:
        connection.execute(
            """INSERT INTO news_windows (
                ticker, day, query, window_start, window_end, duration_hours,
                total_articles, received, unique_outlets, status, page_truncated, attempt_id
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (ticker, day, query) DO UPDATE SET
                 total_articles = excluded.total_articles, received = excluded.received,
                 unique_outlets = excluded.unique_outlets, status = excluded.status,
                 page_truncated = excluded.page_truncated, attempt_id = excluded.attempt_id""",
            (ticker, day.isoformat(), query, start, end, duration, total, scope.received,
             len({article.domain for article in result.articles}), status, truncated, attempt_id),
        )
        connection.executemany(
            """INSERT INTO articles (
                attempt_id, canonical_url, url, title, description, publisher, domain, published_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            ((attempt_id, article.canonical_url, article.url, article.title, article.description,
              article.publisher, article.domain, utc_text(article.published_at)) for article in result.articles),
        )
        store.finish(connection, attempt_id, utc_now(), error)
    return status, error


def collect_news(store, key, queries, windows, *, batch, daily_cap, batch_cap, retries=None):
    this_run = Counter()
    next_request = 0.0
    for day, window in windows.items():
        for ticker, query in queries.items():
            if (delay := next_request - monotonic()) > 0:
                sleep(delay)
            try:
                request_key = stable_json([ticker, day.isoformat(), query])
                if retries is None:
                    attempt_id = store.reserve("gnews", batch, request_key, utc_now(),
                                               daily_cap=daily_cap, batch_cap=batch_cap)
                else:
                    attempt_id = store.reserve_retry("gnews", batch, request_key, utc_now(),
                                                     daily_cap=daily_cap, batch_cap=batch_cap, retries=retries)
            except BudgetExhausted as error:
                LOG.info("%s", error)
                return this_run
            if attempt_id is None:
                continue
            next_request = monotonic() + 2
            status, error = collect_window(store, key, ticker, query, day, window, attempt_id)
            this_run[status] += 1
            if error:
                LOG.warning("%s %s: %s", ticker, day, error)
            if error in {"HTTP 400", "HTTP 401", "HTTP 403", "HTTP 429", "Plan restrictions"}:
                LOG.warning("Stopped after a GNews filter, account, plan or quota error")
                return this_run
    return this_run


def review_rows(store, queries, windows):
    with store.transaction() as connection:
        rows = connection.execute(
            "SELECT * FROM news_windows WHERE day BETWEEN ? AND ? ORDER BY ticker, day",
            (min(windows).isoformat(), max(windows).isoformat()),
        ).fetchall()
    return [row for row in rows if queries.get(row["ticker"]) == row["query"]]


def spreadsheet_text(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def export_review(store, queries, days, rows, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    by_ticker = {ticker: [] for ticker in queries}
    for row in rows:
        by_ticker[row["ticker"]].append(row)

    sample = io.StringIO(newline="")
    volume = io.StringIO(newline="")
    with store.transaction() as database:
        samples = csv.writer(sample)
        samples.writerow(("ticker", "trading_day", "published_at_utc", "outlet", "title", "description", "url", "pertinent"))
        volumes = csv.writer(volume)
        # Volume is descriptive. Sparse coverage can still have meaningful spikes.
        volumes.writerow(("ticker", "usable_days", "median_total_articles", "sample_size",
                          "zero_coverage_days", "distinct_coverage_counts"))
        for ticker, company_rows in by_ticker.items():
            totals = [row["total_articles"] for row in company_rows if row["total_articles"] is not None]
            articles = {}
            for row in company_rows:
                if row["total_articles"] is None:
                    continue
                for article in database.execute(
                    "SELECT * FROM articles WHERE attempt_id = ? ORDER BY canonical_url", (row["attempt_id"],),
                ):
                    articles.setdefault(article["canonical_url"], (row["day"], article))
            sample_size = min(20, len(articles))
            chosen = random.Random(f"{REVIEW_SEED}:{ticker}").sample(list(articles.values()), sample_size)
            for day, article in chosen:
                samples.writerow((ticker, day, article["published_at"], spreadsheet_text(article["publisher"]),
                                  spreadsheet_text(article["title"]), spreadsheet_text(article["description"]),
                                  article["url"], ""))
            volumes.writerow((ticker, len(totals), median(totals) if len(totals) == days else "",
                              sample_size, totals.count(0), len(set(totals))))
    for path, buffer in ((out_dir / "review.csv", sample), (out_dir / "review-volume.csv", volume)):
        try:
            with path.open("x", encoding="utf-8", newline="") as output:
                output.write(buffer.getvalue())
        except FileExistsError:
            continue  # Preserve manual labels when the collection is rerun.

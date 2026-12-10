"""Optional market-study commands, independent of the observatory worker."""

import json
import logging
import os
from collections import Counter
from datetime import date
from pathlib import Path

from ..models import utc_now, utc_text
from .calendar import collect_calendar, shorten_period
from .news import (BACKFILL_BATCH, LIVE_BATCH, REVIEW_BATCH, collect_news, export_review, live_windows,
                   load_companies, load_queries, review_rows, study_windows)
from .store import MarketsStore

MAX_REVIEW_REQUESTS = 600
GNEWS_DAILY_CAP = 80
MAX_GNEWS_DAILY_CAP = 600
MAX_COMPANIES = 30
LIVE_RETRIES = 3
LOG = logging.getLogger("observatory.markets")
COMMANDS = {"markets-demo", "markets-calendar", "markets-period", "markets-review", "markets-backfill",
            "markets-daily", "markets-analyze", "markets-report",
            "markets-prices"}


def add_commands(commands):
    demo = commands.add_parser("markets-demo", help="Build a separate synthetic markets archive")
    demo.add_argument("--output", type=Path, default=Path("var/markets/demo.sqlite3"))

    calendar = commands.add_parser("markets-calendar", help="Acquire the initial SPY session calendar")
    calendar.add_argument("--max-requests", type=int, choices=(1,), required=True)

    review = commands.add_parser("markets-review", help="Prepare samples for manual relevance review")
    review.add_argument("--companies", type=Path, default=Path("var/markets/candidates.json"))
    review.add_argument("--output", type=Path, default=Path("var/markets"))
    review.add_argument("--max-requests", type=int, default=0, help="Total approved attempts for the initial review")
    review.add_argument("--plan", action="store_true", help="Show progress without requesting news")
    review.add_argument("--round", type=int, choices=(1, 2), default=1,
                        help="Review round: 2 rechecks the corrected searches with its own request budget")

    backfill = commands.add_parser("markets-backfill", help="Collect historical news, most recent sessions first")
    backfill.add_argument("--companies", type=Path, required=True, help="Company queries for the approved batch")
    backfill.add_argument("--latest-sessions", type=int, required=True, help="Number of historical sessions to include")
    backfill.add_argument("--max-requests", type=int, default=0, help="Total approved historical attempts so far")
    backfill.add_argument("--plan", action="store_true", help="Show progress without requesting news")
    backfill.add_argument("--with-preparation", action="store_true",
                          help="Also collect the 20 baseline sessions before the historical period")

    period = commands.add_parser("markets-period", help="Shorten the study to the latest historical sessions")
    period.add_argument("--history-sessions", type=int, required=True,
                        help="Sessions to analyse, ending at the current last historical session")
    period.add_argument("--extend-calendar", action="store_true",
                        help="Add the earlier sessions this needs from the 2026 NYSE calendar")

    daily = commands.add_parser("markets-daily", help="Update news, prices and results after the US close")
    daily.add_argument("--companies", type=Path, required=True, help="Company list fixed in the protocol")
    daily.add_argument("--skip-news", action="store_true", help="Only refresh prices, results dates and results")

    analyze = commands.add_parser("markets-analyze", help="Recompute the results from stored data, offline")
    analyze.add_argument("--companies", type=Path, required=True, help="Company list fixed in the protocol")

    prices = commands.add_parser("markets-prices",
                                 help="Only refresh prices and results dates, without news or results")
    prices.add_argument("--companies", type=Path, required=True,
                        help="Companies whose prices are needed, for example the sensitivity variants")

    report = commands.add_parser("markets-report", help="Print the official result and its declared variants, offline")
    report.add_argument("--companies", type=Path, required=True, help="Company list fixed in the protocol")
    report.add_argument("--extra-companies", type=Path,
                        help="Second-round candidates, for the variant that also includes NVDA and WMT")
    report.add_argument("--output", type=Path, help="Write the JSON here instead of printing it")


def run(args, gnews_key):
    if args.command == "markets-demo":
        from .demo import build_demo

        print(f"Synthetic markets archive: {build_demo(args.output)}")
        return 0

    path = os.getenv("OBS_MARKETS_DB_PATH")
    if not path:
        raise ValueError("Set OBS_MARKETS_DB_PATH to the dedicated SQLite archive")
    store = MarketsStore(path)
    store.initialize()
    if args.command == "markets-period":
        period = shorten_period(store, args.history_sessions, extend=args.extend_calendar)
        print(json.dumps({key: period[key] for key in ("prep_start", "prep_end", "history_start", "history_end")}))
        return 0
    if args.command in {"markets-daily", "markets-analyze"}:
        return update(store, args, gnews_key)
    if args.command == "markets-prices":
        from .prices import collect_earnings, collect_prices

        companies = load_companies(args.companies)
        key = twelve_data_key()
        if not key:
            raise ValueError("Set TWELVE_DATA_API_KEY or TWELVE_DATA_API_KEY_FILE before requesting prices")
        output = {"prices": collect_prices(store, key, companies)}
        agent = os.getenv("SEC_USER_AGENT", "").strip()
        if agent:
            output["results_dates"] = collect_earnings(store, agent, companies)
        print(json.dumps(output))
        return 0
    if args.command == "markets-report":
        from .report import report

        extra = load_companies(args.extra_companies) if args.extra_companies else None
        text = json.dumps(report(store, load_companies(args.companies), extra=extra, cutoff=official_date()), indent=1)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
            print(f"Report data: {args.output}")
        else:
            print(text)
        return 0
    if args.command == "markets-calendar":
        key = twelve_data_key()
        if not key and store.period() is None:
            raise ValueError("Set TWELVE_DATA_API_KEY or TWELVE_DATA_API_KEY_FILE before requesting the SPY calendar")
        period = collect_calendar(store, key, max_requests=args.max_requests)
        print(json.dumps({key: value for key, value in dict(period).items() if key != "singleton"}))
        return 0

    queries = load_queries(args.companies)
    historical = args.command == "markets-backfill"
    batch = BACKFILL_BATCH if historical else (REVIEW_BATCH if args.round == 1 else f"review:round-{args.round}")
    windows = study_windows(store, historical=historical)
    if historical and args.with_preparation:
        # Most recent first: the historical sessions, then the baseline before them.
        windows |= study_windows(store)
    if len(queries) > MAX_COMPANIES:
        raise ValueError("The study is limited to 30 Dow Jones companies")
    max_batch_requests = MAX_COMPANIES * len(windows) if historical else MAX_REVIEW_REQUESTS
    if historical:
        if not 1 <= args.latest_sessions <= len(windows):
            raise ValueError("Limit the backfill to sessions within the historical period")
        windows = dict(list(windows.items())[:args.latest_sessions])
    expected = len(queries) * len(windows)
    if not historical and expected > MAX_REVIEW_REQUESTS:
        raise ValueError("The initial review may cover at most 600 company-session windows")
    if not args.plan:
        if not 1 <= args.max_requests <= max_batch_requests:
            raise ValueError("Provide the approved attempt limit with --max-requests")
        collected = collect_news(store, gnews_key(), queries, windows, batch=batch,
                                 daily_cap=gnews_daily_cap(), batch_cap=args.max_requests,
                                 retries=LIVE_RETRIES if historical else None)
    else:
        collected = {}
    rows = review_rows(store, queries, windows)
    statuses = Counter(row["status"] for row in rows)
    usable = sum(row["total_articles"] is not None for row in rows)
    day = utc_text(utc_now())[:10]
    today, attempts = store.usage("gnews", batch, day)
    attempt_field = "backfill_requests" if historical else "review_requests"
    print(json.dumps({
        "utc_day": day, "requested_today": today, "available_today": max(0, gnews_daily_cap() - today),
        attempt_field: attempts, "expected_windows": expected, "this_run": collected,
        "observed": statuses["observed"], "partial": statuses["partial"], "failed": statuses["missing"],
        "uncollected": expected - len(rows), "usable_totals": usable,
    }))
    if not historical and not args.plan and len(rows) == expected:
        export_review(store, queries, len(windows), rows, args.output)
    return 0


def official_date():
    value = os.getenv("OBS_MARKETS_OFFICIAL_DATE", "").strip()
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        raise ValueError("Set OBS_MARKETS_OFFICIAL_DATE as YYYY-MM-DD") from None


def update(store, args, gnews_key):
    from .analysis import publish
    from .prices import collect_earnings, collect_prices

    companies = load_companies(args.companies)
    if len(companies) > MAX_COMPANIES:
        raise ValueError("The study is limited to 30 Dow Jones companies")
    cutoff = official_date()
    report = {}
    if args.command == "markets-daily":
        key = twelve_data_key()
        if not key:
            raise ValueError("Set TWELVE_DATA_API_KEY or TWELVE_DATA_API_KEY_FILE before the daily update")
        report["prices"] = collect_prices(store, key, companies)
        if not args.skip_news:
            windows = live_windows(store)
            queries = {ticker: company["query"] for ticker, company in companies.items()}
            report["news"] = collect_news(store, gnews_key(), queries, windows, batch=LIVE_BATCH,
                                          daily_cap=gnews_daily_cap(), batch_cap=10**9, retries=LIVE_RETRIES)
            report["live_sessions"] = len(windows)
        agent = os.getenv("SEC_USER_AGENT", "").strip()
        if agent:
            report["results_dates"] = collect_earnings(store, agent, companies)
        else:
            LOG.warning("SEC_USER_AGENT is not set: results dates were not refreshed")
    day = utc_text(utc_now())[:10]
    report["gnews_requests_today"], _ = store.usage("gnews", LIVE_BATCH, day)
    report["gnews_available_today"] = max(0, gnews_daily_cap() - report["gnews_requests_today"])
    report["twelve_data_requests_today"], _ = store.usage("twelve-data", "", day)
    results = publish(store, companies, cutoff=cutoff)
    report.update(status=results["status"], through=results["through"], days=results["days"],
                  windows=results["windows"], peaks=results["peaks"])
    print(json.dumps(report))
    return 0


def gnews_daily_cap():
    """Study requests per UTC day. Raise it only while the live worker runs less often."""
    value = os.getenv("OBS_MARKETS_GNEWS_DAILY_CAP", "").strip()
    if not value:
        return GNEWS_DAILY_CAP
    try:
        cap = int(value)
    except ValueError:
        cap = 0
    if not 1 <= cap <= MAX_GNEWS_DAILY_CAP:
        raise ValueError(f"Set OBS_MARKETS_GNEWS_DAILY_CAP between 1 and {MAX_GNEWS_DAILY_CAP}")
    return cap


def twelve_data_key():
    key = os.getenv("TWELVE_DATA_API_KEY", "").strip()
    path = os.getenv("TWELVE_DATA_API_KEY_FILE", "").strip()
    if not key and path:
        try:
            key = Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            raise ValueError("Unable to read TWELVE_DATA_API_KEY_FILE") from None  # The path stays out of logs.
    return key

"""Fictional companies, prices, news counts and headlines for a local preview of the markets pages.

The synthetic archive goes through the same analysis as the study (`analysis.publish`), so every
chart of the preview is computed exactly as it would be with real data.
"""

import json
import math
from datetime import date, timedelta
from pathlib import Path
from random import Random

from ..models import days_between, utc_text
from .calendar import NYSE_CLOSED_2026, NYSE_EARLY_CLOSE_2026, news_window
from .store import APPLICATION_ID, MarketsStore

# Ticker, name, usual articles per day, beta, daily volatility (%), headline subjects.
COMPANIES = (
    ("NSTAR", "Northstar Computing", 160, 1.2, 1.5, ("data center partnership", "chip testing program",
                                                      "developer conference", "cloud contract")),
    ("ARBR", "Arbor Retail", 70, 0.8, 1.1, ("collection points", "new operations lead", "winter delivery plans",
                                            "store openings")),
    ("MRCA", "Mercury Aerospace", 95, 1.1, 1.6, ("engine trials", "maintenance agreement", "assembly facility",
                                                  "delivery schedule")),
    ("HBRD", "Harbor Grid", 35, 0.7, 1.0, ("storage project", "network upgrade", "investment schedule",
                                           "grid connection")),
    ("LUMN", "Lumen Foods", 50, 0.6, 1.0, ("menu change", "supplier agreement", "restaurant openings",
                                           "price review")),
    ("TRVL", "Trailway Apparel", 45, 1.0, 1.4, ("running shoe launch", "factory audit", "sports sponsorship",
                                                "online store")),
)
VERBS = ("announces", "expands", "reviews", "confirms", "delays", "updates", "outlines", "faces questions over")
OUTLETS = ("Market Lantern", "Daily Ledger", "Industry Post", "The Business Pier", "Evening Wire", "Street Notes",
           "Capital Review", "Harbor Times")

PREPARATION = date(2026, 8, 11)
START = date(2026, 9, 9)
THROUGH = date(2026, 12, 8)


def trading_days():
    return [day for day in days_between(PREPARATION, THROUGH) if day.weekday() < 5 and day not in NYSE_CLOSED_2026]


def check_demo_database(connection):
    if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise ValueError("Choose a separate output path for the synthetic markets archive")
    sources = {row["provider"] for row in connection.execute("SELECT DISTINCT provider FROM api_attempts")}
    sessions = connection.execute("SELECT 1 FROM sessions LIMIT 1").fetchone()
    if sources - {"demo"} or (sessions and not sources):
        raise ValueError("Choose a separate output path for the synthetic markets archive")
    return bool(sessions)


def attempt(connection, key, stamp):
    return connection.execute(
        """INSERT INTO api_attempts (provider, batch, request_key, utc_day, started_at, finished_at, status)
           VALUES ('demo', 'demo', ?, ?, ?, ?, 'ok')""",
        (key, stamp[:10], stamp, stamp),
    ).lastrowid


def seed(connection, days, rng):
    connection.executemany("INSERT INTO sessions VALUES (?, ?)",
                           ((day.isoformat(), day in NYSE_EARLY_CLOSE_2026) for day in days))
    connection.execute("INSERT INTO study_period VALUES (1, ?, ?, ?, ?)", (
        days[0].isoformat(), days[days.index(START) - 1].isoformat(), START.isoformat(), THROUGH.isoformat()))
    market = [0.0] + [rng.gauss(0.0004, 0.008) for _ in days[1:]]
    stamp = utc_text(news_window(days[-2], days[-1]).end)
    prices = attempt(connection, "prices", stamp)
    close = 600.0
    for day, change in zip(days, market):
        close *= math.exp(change)
        connection.execute("INSERT INTO prices VALUES ('SPY', ?, ?, ?)", (day.isoformat(), round(close, 2), prices))
    for number, (ticker, _, usual, beta, volatility, subjects) in enumerate(COMPANIES):
        results_day = days[days.index(START) + 20 + 4 * number]
        connection.execute("INSERT INTO earnings VALUES (?, ?, ?, ?)",
                           (ticker, f"demo-{ticker}", utc_text(news_window(days[0], results_day).end), results_day.isoformat()))
        close, previous, shock = 100.0, None, 0.0
        for index, day in enumerate(days):
            window = news_window(previous or day - timedelta(days=1), day)
            previous = day
            surprise = rng.random()
            articles = usual * math.exp(rng.gauss(0, 0.3)) * (1.25 if day.weekday() == 0 else 1)
            move = rng.gauss(0, volatility / 100)
            if day == results_day:
                articles *= 4
                move += rng.choice((-1, 1)) * 0.05
            elif surprise < 0.035:
                # A big news day: sometimes the shares moved the day before.
                articles *= rng.uniform(2.5, 4)
                shock = rng.choice((-1, 1)) * rng.uniform(0.01, 0.03)
            elif shock and surprise < 0.5:
                move += shock / 2
                shock = 0.0
            close *= math.exp(beta * market[index] + move)
            missing = index in (25 + number, 61 + 2 * number)
            if not missing:
                connection.execute("INSERT INTO prices VALUES (?, ?, ?, ?)",
                                   (ticker, day.isoformat(), round(close, 2), prices))
            total = int(articles)
            if index == 47 + number:
                continue  # A news window that failed: no data, never zero.
            request = attempt(connection, f"{ticker}:{day}", utc_text(window.end))
            received = min(total, 25)
            outlets = min(received, len(OUTLETS))
            connection.execute(
                "INSERT INTO news_windows VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ticker, day.isoformat(), ticker, utc_text(window.start), utc_text(window.end),
                 (window.end - window.start).total_seconds() / 3600, total, received, outlets,
                 "partial" if total > received else "observed", int(total > received), request),
            )
            name = next(item[1] for item in COMPANIES if item[0] == ticker)
            span = (window.end - window.start).total_seconds()
            for rank in range(received):
                if day == results_day and rank % 2 == 0:
                    title = f"{name} publishes quarterly results"
                else:
                    title = f"{name} {VERBS[(index + rank) % len(VERBS)]} {subjects[(index * 3 + rank) % len(subjects)]}"
                url = f"https://market-news.example/{ticker.lower()}/{day.isoformat()}/{rank + 1}"
                published = utc_text(window.end - timedelta(seconds=span * (rank + 1) / (received + 2)))
                outlet = OUTLETS[(index + rank) % len(OUTLETS)]
                connection.execute("INSERT INTO articles VALUES (?, ?, ?, ?, '', ?, ?, ?)",
                                   (request, url, url, f"{title} ({rank + 1})" if rank > 7 else title, outlet,
                                    outlet.lower().replace(" ", "-"), published))


def build_demo(path, *, repetitions=300):
    from . import analysis

    store = MarketsStore(Path(path))
    if store.path.is_file() and store.path.stat().st_size:
        with store.transaction() as connection:
            check_demo_database(connection)
    store.initialize()
    with store.transaction(write=True) as connection:
        if not check_demo_database(connection):
            seed(connection, trading_days(), Random(20261211))
    companies = {ticker: {"query": ticker, "name": name, "symbol": ticker} for ticker, name, *_ in COMPANIES}
    results = analysis.publish(store, companies, cutoff=THROUGH, now=None, repetitions=repetitions)
    results["mode"] = "demo"
    analysis.write_json(store.path.with_suffix(".results.json"), results)
    return store.path

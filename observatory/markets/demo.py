"""Deterministic charts and fictional market observations for a local preview."""

import json
from datetime import date, timedelta
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from ..models import days_between, utc_text
from .calendar import NYSE_CLOSED_2026, NYSE_EARLY_CLOSE_2026, news_window
from .store import APPLICATION_ID, MarketsStore

COMPANIES = (
    ("NSTAR", "Northstar Computing", 0.32, (
        "Northstar Computing expands its data center partnership",
        "Northstar outlines a new chip testing program",
        "Northstar opens its developer conference",
        "Northstar Computing publishes quarterly results",
    )),
    ("ARBR", "Arbor Retail", 0.24, (
        "Arbor Retail adds collection points in three cities",
        "Arbor Retail appoints a new operations lead",
        "Arbor Retail shares its winter delivery plans",
        "Arbor Retail publishes quarterly results",
    )),
    ("MRCA", "Mercury Aerospace", 0.10, (
        "Mercury Aerospace starts overnight engine trials",
        "Mercury Aerospace signs a maintenance agreement",
        "Mercury Aerospace opens an assembly facility",
        "Mercury Aerospace publishes quarterly results",
    )),
    ("HBRD", "Harbor Grid", 0.15, (
        "Harbor Grid brings a storage project online",
        "Harbor Grid begins a network upgrade",
        "Harbor Grid confirms its investment schedule",
        "Harbor Grid publishes quarterly results",
    )),
)

START = date(2026, 10, 5)
THROUGH = date(2026, 12, 3)


def demo_chart(series, unit="", reference=0, center="Same day"):
    offsets = ("2 before", "1 before", center, "1 after", "2 after")
    return {
        "labels": [{"text": text, "offset": offset} for offset, text in zip(range(-2, 3), offsets)],
        "unit": unit, "reference": reference, "series": series,
    }


def demo_series(label, values, margins, color, *, dashed=False, signed=False):
    return {
        "label": label, "color": color, "dashed": dashed, "signed": signed,
        "points": [[value, round(value - margin, 2), round(value + margin, 2)]
                   for value, margin in zip(values, margins)],
    }


def demo_results(days):
    lag = demo_chart([
        demo_series("All trading days", [0.02, 0.19, 0.29, 0.08, -0.02], [0.14, 0.13, 0.12, 0.15, 0.14], 0),
        demo_series("Leaving out results announcements", [-0.01, 0.16, 0.24, 0.06, -0.03],
                    [0.14, 0.15, 0.12, 0.14, 0.13], 1, dashed=True),
        demo_series("All trading days", [-0.06, 0.01, 0.04, -0.04, -0.09],
                    [0.12, 0.12, 0.14, 0.12, 0.12], 0, signed=True),
        demo_series("Leaving out results announcements", [-0.09, -0.01, 0.02, -0.05, -0.11],
                    [0.13, 0.12, 0.15, 0.12, 0.12], 1, dashed=True, signed=True),
    ])
    baseline = [
        demo_series("Around usual news days", [0.83, 0.82, 0.81, 0.84, 0.86], [0.13] * 5, 1, dashed=True),
        demo_series("Around usual news days", [0.01, -0.02, 0.01, 0.03, -0.03], [0.16] * 5, 1,
                    dashed=True, signed=True),
    ]
    event = demo_chart([
        demo_series("Around big news days", [0.93, 1.18, 1.61, 0.98, 0.92], [0.22, 0.23, 0.28, 0.24, 0.23], 0),
        demo_series("Around big news days", [0.05, -0.10, 0.11, 0.08, -0.09], [0.24] * 5, 0, signed=True),
        *baseline,
    ], "%", center="News day")
    event_all = demo_chart([
        demo_series("Around big news days", [0.91, 1.27, 1.78, 1.12, 0.94], [0.26, 0.27, 0.32, 0.30, 0.22], 0),
        demo_series("Around big news days", [0.04, -0.15, 0.14, 0.10, -0.09], [0.28] * 5, 0, signed=True),
        *baseline,
    ], "%", center="News day")
    return {
        "mode": "demo", "status": "official", "official_as_of": THROUGH.isoformat(),
        "start": START.isoformat(), "through": THROUGH.isoformat(), "days": len(days),
        "peaks": 12, "peaks_with_earnings": 16,
        "answer": (
            "In this example, days with more news than usual tended to have bigger share price moves, even after "
            "accounting for the wider market. The pattern was weaker when we left out days around company results."
        ),
        "lag": lag, "event": event, "event_all": event_all,
        "hypotheses": [
            {"id": "H1", "label": "Same-day magnitude", "estimate": 0.29, "interval": [0.17, 0.41],
             "n": 164, "conclusion": "Days with more news tended to have bigger price moves, after accounting for the market."},
            {"id": "H2", "label": "Coverage comes first", "estimate": 0.08, "interval": [-0.07, 0.23],
             "n": 160, "conclusion": "It’s unclear whether extra news goes with bigger moves the next day."},
            {"id": "H3", "label": "The move comes first", "estimate": 0.19, "interval": [0.06, 0.32],
             "n": 160, "conclusion": "Bigger moves tended to be followed by more news the next day."},
            {"id": "H4", "label": "Direction of the move", "estimate": 0.03, "interval": [-0.12, 0.18],
             "n": 164, "conclusion": "It’s unclear whether shares did better or worse than the market on big news days."},
        ],
        "companies": [{"ticker": ticker, "name": name, "query": ticker, "estimate": estimate,
                       "interval": [round(estimate - 0.21, 2), round(estimate + 0.21, 2)], "n": 41,
                       "answer": (
                           "In this example, the stock tended to make bigger moves on days with more news than usual, "
                           "after accounting for the wider market." if estimate > 0.21 else
                           "In this example, the estimates are too uncertain to tell whether days with more news "
                           "also had bigger price moves."
                       )}
                      for ticker, name, estimate, _ in COMPANIES],
    }


def seed_company(connection, company, company_index, days, spy, rng):
    ticker, _, _, headlines = company
    close = 100.0
    earnings_index = 28 - 3 * company_index
    peaks = (8 + company_index, 22 + company_index, 37 - company_index)
    missing = (13 + company_index, 31 + company_index)
    previous = date(2026, 10, 2)
    for index, day in enumerate(days):
        window = news_window(previous, day)
        previous = day
        start, end = utc_text(window.start), utc_text(window.end)
        hours = (window.end.timestamp() - window.start.timestamp()) / 3600
        peak = index in peaks
        earnings = index == earnings_index
        if index:
            close += spy[index] - spy[index - 1] + rng.uniform(-0.65, 0.65)
            if peak:
                close += rng.choice((-2.25, 2.8))
        connection.execute("INSERT INTO market_display VALUES (?, ?, ?, ?, ?)",
                           (ticker, day.isoformat(), None if index in missing else round(close, 2), peak, earnings))
        if index in missing:
            continue
        total = 31 + rng.randrange(18) if peak else (24 if earnings else rng.randrange(2, 16))
        if index == 5:
            total = 0
        stamp = utc_text(window.start + timedelta(minutes=45))
        attempt = connection.execute(
            """INSERT INTO api_attempts (provider, batch, request_key, utc_day, started_at, finished_at, status)
               VALUES ('demo', 'demo', ?, ?, ?, ?, 'ok')""",
            (f"{ticker}:{day}", stamp[:10], stamp, stamp),
        ).lastrowid
        received = min(total, 25)
        connection.execute(
            "INSERT INTO news_windows VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ticker, day.isoformat(), ticker, start, end, hours, total, received,
             min(received, 4), "partial" if total > received else "observed", total > received, attempt),
        )
        for rank in range(received):
            outlet = ("Market Lantern", "Daily Ledger", "Industry Post", "The Business Pier")[rank % 4]
            headline = headlines[-1] if earnings else headlines[(index + rank) % 3]
            url = f"https://market-news.example/{ticker.lower()}/{day.isoformat()}/{rank + 1}"
            published = utc_text(window.start + timedelta(minutes=45 + 17 * rank))
            connection.execute("INSERT INTO articles VALUES (?, ?, ?, ?, '', ?, ?, ?)",
                               (attempt, url, url, headline, outlet, outlet.lower().replace(" ", "-"), published))


def check_demo_database(connection):
    if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise ValueError("Choose a separate output path for the synthetic markets archive")
    sources = {row["provider"] for row in connection.execute("SELECT DISTINCT provider FROM api_attempts")}
    sessions = connection.execute("SELECT 1 FROM sessions LIMIT 1").fetchone()
    if sources - {"demo"} or (sessions and not sources):
        raise ValueError("Choose a separate output path for the synthetic markets archive")
    return bool(sessions)


def build_demo(path):
    store = MarketsStore(Path(path))
    if store.path.is_file() and store.path.stat().st_size:
        with store.transaction() as connection:
            check_demo_database(connection)
    store.initialize()
    days = [day for day in days_between(START, THROUGH) if day.weekday() < 5 and day not in NYSE_CLOSED_2026]
    rng = Random(20261203)
    with store.transaction(write=True) as connection:
        if not check_demo_database(connection):
            connection.executemany("INSERT INTO sessions VALUES (?, ?)",
                                   ((day.isoformat(), day in NYSE_EARLY_CLOSE_2026) for day in days))
            spy = [100.0]
            for _ in days[1:]:
                spy.append(round(spy[-1] + rng.uniform(-0.48, 0.60), 2))
            connection.executemany("INSERT INTO market_display VALUES ('SPY', ?, ?, 0, 0)",
                                   ((day.isoformat(), value) for day, value in zip(days, spy)))
            for index, company in enumerate(COMPANIES):
                seed_company(connection, company, index, days, spy, rng)
    output = store.path.with_suffix(".results.json")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as temporary:
        json.dump(demo_results(days), temporary, indent=2)
        temporary.write("\n")
    Path(temporary.name).replace(output)
    return store.path

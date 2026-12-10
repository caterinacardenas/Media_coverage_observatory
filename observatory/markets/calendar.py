"""Build the study calendar from SPY session dates, saving only the dates."""

import json
from calendar import monthrange
from datetime import date, datetime, time, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from ..models import Window, days_between, utc_now
from .store import BudgetExhausted

NEW_YORK = ZoneInfo("America/New_York")
REGULAR_CLOSE = time(16)
# Cross-check for the initial collection period. The session list itself comes from SPY.
# NYSE publishes half days separately: https://www.nyse.com/trade/hours-calendars
NYSE_CLOSED_2026 = {
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
    date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
    date(2026, 11, 26), date(2026, 12, 25),
}
NYSE_EARLY_CLOSE_2026 = {date(2026, 11, 27), date(2026, 12, 24)}


def news_window(previous_day, day):
    return Window(datetime.combine(previous_day, REGULAR_CLOSE, NEW_YORK),
                  datetime.combine(day, REGULAR_CLOSE, NEW_YORK))


def two_months_before(day):
    month = 12 * day.year + day.month - 3
    year, month = divmod(month, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def last_closed_session(now):
    local = now.astimezone(NEW_YORK)
    day = local.date()
    if local.time() < REGULAR_CLOSE:
        day -= timedelta(days=1)
    while day.weekday() > 4 or day in NYSE_CLOSED_2026:
        day -= timedelta(days=1)
    return day


def study_dates(days, last):
    first = two_months_before(last) + timedelta(days=1)
    if not days or days[-1] != last:
        raise ValueError("SPY calendar is missing the last closed session")
    leading = [day for day in days if day < first]
    historic = [day for day in days if day >= first]
    if len(leading) < 21 or not historic:
        raise ValueError("SPY calendar is missing preparation sessions")
    relevant = days[days.index(leading[-21]):]
    if all(day.year == 2026 for day in (relevant[0], last)):
        expected = [day for day in days_between(relevant[0], last)
                    if day.weekday() < 5 and day not in NYSE_CLOSED_2026]
        if relevant != expected:
            raise ValueError("SPY calendar differs from the published NYSE sessions")
    return relevant, (leading[-20], leading[-1], historic[0], historic[-1])


def fetch_spy_dates(key, start, end):
    parameters = urlencode({
        "symbol": "SPY", "mic_code": "ARCX", "interval": "1day",
        "start_date": start.isoformat(), "end_date": (end + timedelta(days=1)).isoformat(),
        "order": "asc", "timezone": "America/New_York",
    })
    request = Request(f"https://api.twelvedata.com/time_series?{parameters}")
    request.add_unredirected_header("Authorization", f"apikey {key}")
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.load(response)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ValueError(f"Twelve Data HTTP {status}") from None
    except (URLError, OSError, UnicodeError, ValueError):
        raise ValueError("Twelve Data request failed or returned invalid JSON") from None
    if isinstance(payload, dict) and payload.get("status") == "error":
        code = payload.get("code")
        suffix = f" ({code})" if type(code) is int else ""
        raise ValueError(f"Twelve Data returned an API error{suffix}")
    try:
        if payload["meta"]["symbol"] != "SPY" or payload["meta"]["exchange_timezone"] != str(NEW_YORK):
            raise ValueError("Unexpected SPY metadata")
        days = {date.fromisoformat(row["datetime"]) for row in payload["values"]}
    except (KeyError, TypeError, ValueError):
        raise ValueError("Invalid daily SPY calendar response") from None
    return sorted(day for day in days if start <= day <= end)


def collect_calendar(store, key, *, max_requests, now=None):
    if (period := store.period()) is not None:
        return period
    now = now or utc_now()
    last = last_closed_session(now)
    try:
        attempt = store.reserve("twelve-data", "calendar", "SPY:initial-calendar", now,
                                daily_cap=8, batch_cap=max_requests)
    except BudgetExhausted as error:
        raise ValueError(str(error)) from None
    if attempt is None:
        raise ValueError("Calendar request is already registered. Verify its outcome before a new request")
    try:
        start = two_months_before(last) - timedelta(days=45)
        days, period = study_dates(fetch_spy_dates(key, start, last), last)
    except ValueError as error:
        with store.transaction(write=True) as connection:
            store.finish(connection, attempt, utc_now(), str(error))
        raise
    with store.transaction(write=True) as connection:
        connection.executemany("INSERT INTO sessions VALUES (?, ?)",
                               ((day.isoformat(), day in NYSE_EARLY_CLOSE_2026) for day in days))
        connection.execute("INSERT INTO study_period VALUES (1, ?, ?, ?, ?)",
                           tuple(day.isoformat() for day in period))
        store.finish(connection, attempt, utc_now())
    return store.period()


def extend_calendar(store, sessions):
    """Add `sessions` trading days before the earliest stored one, from the 2026 NYSE calendar.

    SPY prices, refreshed by the next update, confirm each added day: a day without an SPY
    close is reported by `collect_prices`.
    """
    with store.transaction() as connection:
        first = date.fromisoformat(connection.execute("SELECT min(day) FROM sessions").fetchone()[0])
    added, day = [], first
    while len(added) < sessions:
        day -= timedelta(days=1)
        if day.year != 2026:
            raise ValueError("The NYSE holiday list only covers 2026")
        if day.weekday() < 5 and day not in NYSE_CLOSED_2026:
            added.append(day)
    with store.transaction(write=True) as connection:
        connection.executemany("INSERT INTO sessions VALUES (?, ?)",
                               ((day.isoformat(), day in NYSE_EARLY_CLOSE_2026) for day in added))
    return sorted(added)


def shorten_period(store, history_sessions, preparation_sessions=20, *, extend=False):
    """Set the historical period to the last `history_sessions` sessions up to its current end
    and move the preparation period to the sessions right before them, so the 20-day baseline
    stays contiguous. With `extend`, missing earlier sessions are added to the calendar."""
    period = store.period()
    if period is None:
        raise ValueError("Acquire the SPY calendar before changing the study period")
    with store.transaction() as connection:
        days = [row[0] for row in connection.execute(
            "SELECT day FROM sessions WHERE day <= ? ORDER BY day", (period["history_end"],))]
    missing = history_sessions + preparation_sessions + 1 - len(days)
    if extend and missing > 0:
        days = sorted([day.isoformat() for day in extend_calendar(store, missing)] + days)
    # One extra session before the preparation period opens its first news window.
    if not 1 <= history_sessions <= len(days) - preparation_sessions - 1:
        raise ValueError("Not enough stored sessions for this history length")
    history = days[-history_sessions:]
    preparation = days[-history_sessions - preparation_sessions:-history_sessions]
    with store.transaction(write=True) as connection:
        connection.execute(
            "UPDATE study_period SET prep_start = ?, prep_end = ?, history_start = ?, history_end = ?",
            (preparation[0], preparation[-1], history[0], history[-1]),
        )
    return store.period()

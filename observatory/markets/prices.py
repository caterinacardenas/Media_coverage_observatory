"""Adjusted daily closes from Twelve Data and results dates from SEC EDGAR."""

import json
import logging
import time
from datetime import date, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..models import UTC, utc_now, utc_text
from .calendar import NEW_YORK, NYSE_EARLY_CLOSE_2026, REGULAR_CLOSE, last_closed_session
from .store import BudgetExhausted

LOG = logging.getLogger("observatory.markets")
PRICES_BATCH = "prices:daily"
EARNINGS_BATCH = "earnings:daily"
TWELVE_DATA_DAILY_CAP = 200
TWELVE_DATA_PAUSE = 8.0  # The free plan allows 8 requests per minute.
SEC_DAILY_CAP = 200
SEC_TICKERS = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
RETRIES = 3
STOP_ERRORS = {"HTTP 401", "HTTP 403", "HTTP 429", "API error (401)", "API error (403)", "API error (429)"}


class ProviderError(ValueError):
    pass


def get_json(request):
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"HTTP {status}") from None
    except (URLError, OSError, UnicodeError, ValueError):
        raise ProviderError("Request failed or returned invalid JSON") from None


def fetch_adjusted(key, symbol, start, end):
    """Daily closes adjusted for splits and dividends, keyed by New York trading day."""
    parameters = {
        "symbol": symbol, "interval": "1day", "adjust": "all", "order": "asc", "outputsize": 5000,
        "start_date": start.isoformat(), "end_date": (end + timedelta(days=1)).isoformat(),
        "timezone": "America/New_York",
    }
    if symbol == "SPY":
        parameters["mic_code"] = "ARCX"
    request = Request(f"https://api.twelvedata.com/time_series?{urlencode(parameters)}")
    request.add_unredirected_header("Authorization", f"apikey {key}")
    payload = get_json(request)
    if isinstance(payload, dict) and payload.get("status") == "error":
        code = payload.get("code")
        raise ProviderError(f"API error ({code})" if type(code) is int else "API error")
    try:
        if payload["meta"]["exchange_timezone"] != str(NEW_YORK):
            raise ValueError
        closes = {}
        for row in payload["values"]:
            day, close = date.fromisoformat(row["datetime"][:10]), float(row["close"])
            if close > 0 and start <= day <= end:
                closes[day] = close
    except (KeyError, TypeError, ValueError):
        raise ProviderError("Invalid daily price response") from None
    return dict(sorted(closes.items()))


def session_day(moment, sessions):
    """The first session whose 16:00 New York close is at or after the moment."""
    local = moment.astimezone(NEW_YORK)
    for day in sessions:
        if datetime.combine(day, REGULAR_CLOSE, NEW_YORK) >= local:
            return day
    return None


def collect_prices(store, key, companies, *, now=None, pause=TWELVE_DATA_PAUSE, sleep=time.sleep):
    """Refresh SPY first (it also extends the session calendar), then every company."""
    now = now or utc_now()
    last = last_closed_session(now)
    with store.transaction() as connection:
        first = connection.execute("SELECT min(day) FROM sessions").fetchone()[0]
    if first is None:
        raise ValueError("Acquire the SPY calendar before collecting prices")
    first = date.fromisoformat(first)
    symbols = {"SPY": "SPY"} | {ticker: company["symbol"] for ticker, company in companies.items()}
    summary = {"ok": 0, "failed": 0, "skipped": 0, "new_sessions": 0}
    waited = False
    for ticker, symbol in symbols.items():
        try:
            # The first session is part of the key, so extending the calendar refreshes the prices.
            attempt = store.reserve_retry("twelve-data", PRICES_BATCH, f"prices:{symbol}:{first}:{last}", now,
                                          daily_cap=TWELVE_DATA_DAILY_CAP, batch_cap=10**9, retries=RETRIES)
        except BudgetExhausted as error:
            LOG.info("%s", error)
            break
        if attempt is None:
            summary["skipped"] += 1
            continue
        if waited:
            sleep(pause)
        waited = True
        try:
            closes = fetch_adjusted(key, symbol, first, last)
            if ticker == "SPY" and (not closes or max(closes) != last):
                raise ProviderError("SPY prices are missing the last closed session")
        except ProviderError as error:
            with store.transaction(write=True) as connection:
                store.finish(connection, attempt, utc_now(), str(error))
            summary["failed"] += 1
            LOG.warning("%s prices: %s", ticker, error)
            if str(error) in STOP_ERRORS or ticker == "SPY":
                break
            continue
        with store.transaction(write=True) as connection:
            if ticker == "SPY":
                known = connection.execute("SELECT max(day) FROM sessions").fetchone()[0]
                new = [day for day in closes if day.isoformat() > known]
                connection.executemany("INSERT INTO sessions VALUES (?, ?)",
                                       ((day.isoformat(), day in NYSE_EARLY_CLOSE_2026) for day in new))
                summary["new_sessions"] = len(new)
                # Sessions added from the holiday list must match the days SPY actually traded.
                unconfirmed = [row[0] for row in connection.execute("SELECT day FROM sessions ORDER BY day")
                               if date.fromisoformat(row[0]) <= last and date.fromisoformat(row[0]) not in closes]
                summary["sessions_without_spy"] = unconfirmed
                if unconfirmed:
                    LOG.warning("Sessions without an SPY close: %s", ", ".join(unconfirmed))
            sessions = {row[0] for row in connection.execute("SELECT day FROM sessions")}
            connection.execute("DELETE FROM prices WHERE ticker = ?", (ticker,))
            connection.executemany(
                "INSERT INTO prices VALUES (?, ?, ?, ?)",
                ((ticker, day.isoformat(), close, attempt) for day, close in closes.items()
                 if day.isoformat() in sessions),
            )
            store.finish(connection, attempt, utc_now())
        summary["ok"] += 1
    return summary


def parse_earnings(payload):
    """8-K filings with Item 2.02. acceptanceDateTime is UTC (Apple's 16:30 New York releases
    appear as 20:30Z in summer and 21:30Z in winter)."""
    try:
        recent = payload["filings"]["recent"]
        rows = zip(recent["form"], recent["items"], recent["acceptanceDateTime"], recent["accessionNumber"])
    except (KeyError, TypeError):
        raise ProviderError("Invalid SEC submissions response") from None
    filings = []
    for form, items, accepted, accession in rows:
        if form not in {"8-K", "8-K/A"} or "2.02" not in str(items).split(","):
            continue
        try:
            moment = datetime.fromisoformat(str(accepted).replace("Z", "+00:00"))
        except ValueError:
            continue
        filings.append((str(accession), moment if moment.tzinfo else moment.replace(tzinfo=UTC)))
    return filings


def collect_earnings(store, user_agent, companies, *, now=None, pause=0.2, sleep=time.sleep):
    """Refresh results dates once per closed session. SEC asks for a contact in the User-Agent."""
    now = now or utc_now()
    last = last_closed_session(now)
    headers = {"User-Agent": user_agent, "Accept": "application/json"}
    summary = {"ok": 0, "failed": 0, "skipped": 0}
    ciks = None
    with store.transaction() as connection:
        sessions = [date.fromisoformat(row[0]) for row in connection.execute("SELECT day FROM sessions ORDER BY day")]
    for ticker in companies:
        try:
            # Results dates change rarely: refresh them once per ISO week.
            year, week, _ = last.isocalendar()
            first = sessions[0].isoformat() if sessions else ""
            attempt = store.reserve_retry("sec", EARNINGS_BATCH, f"earnings:{ticker}:{year}-W{week:02d}:{first}", now,
                                          daily_cap=SEC_DAILY_CAP, batch_cap=10**9, retries=RETRIES)
        except BudgetExhausted as error:
            LOG.info("%s", error)
            break
        if attempt is None:
            summary["skipped"] += 1
            continue
        try:
            if ciks is None:
                sleep(pause)
                ciks = {str(row["ticker"]).upper(): int(row["cik_str"])
                        for row in get_json(Request(SEC_TICKERS, headers=headers)).values()}
            if ticker.upper() not in ciks:
                raise ProviderError("No SEC company number for this ticker")
            sleep(pause)
            filings = parse_earnings(get_json(Request(SEC_SUBMISSIONS.format(cik=ciks[ticker.upper()]),
                                                      headers=headers)))
        except (ProviderError, AttributeError, KeyError, TypeError, ValueError) as error:
            message = str(error) if isinstance(error, ProviderError) else "Invalid SEC response"
            with store.transaction(write=True) as connection:
                store.finish(connection, attempt, utc_now(), message)
            summary["failed"] += 1
            LOG.warning("%s results dates: %s", ticker, message)
            if message in STOP_ERRORS:
                break
            continue
        with store.transaction(write=True) as connection:
            for accession, moment in filings:
                # The first stored session only anchors returns; its own window is unknown.
                if moment.astimezone(NEW_YORK) < datetime.combine(sessions[0], REGULAR_CLOSE, NEW_YORK):
                    continue
                day = session_day(moment, sessions[1:])
                if day is not None:
                    connection.execute(
                        "INSERT OR REPLACE INTO earnings VALUES (?, ?, ?, ?)",
                        (ticker, accession, utc_text(moment), day.isoformat()),
                    )
            store.finish(connection, attempt, utc_now())
        summary["ok"] += 1
    return summary

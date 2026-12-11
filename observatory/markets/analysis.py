"""Variables, hypotheses H1–H4, event study and regression, as fixed in the protocol.

Coverage C = log(1 + totalArticles). Abnormal coverage compares C with the 20 previous trading
days only, so no future value enters a day's score. Lag k pairs the abnormal coverage of day t
with the price variable of day t + k: positive k means the move comes after the news.
"""

import json
import math
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from ..models import utc_now, utc_text
from . import stats

BASELINE_DAYS = 20
MIN_BASELINE = 15
PEAK = 2.0
USUAL = 1.0
OFFSETS = (-2, -1, 0, 1, 2)
OFFSET_TEXT = ("2 before", "1 before", "Same day", "1 after", "2 after")
REPETITIONS = 1000
LIMITS = (
    "GNews returns a sample of English-language news, not all coverage.",
    "totalArticles is an estimate reported by GNews for each search.",
    "Company searches use names and tickers and can miss stories or include unrelated ones.",
    "Weekend and holiday news falls into the next trading day's window, which is longer.",
    "The period is short, so results for single companies are only indicative.",
    "This study measures association, not causation, and it does not predict prices.",
)


def abnormal(values, window=BASELINE_DAYS, minimum=MIN_BASELINE):
    """(x_t − mean of the previous `window` days) / their standard deviation, past values only."""
    values = np.asarray(values, dtype=float)
    result = np.full(len(values), np.nan)
    for t in range(len(values)):
        past = values[max(0, t - window):t]
        past = past[~np.isnan(past)]
        if np.isnan(values[t]) or len(past) < minimum:
            continue
        deviation = past.std(ddof=1)
        if deviation > 0:
            result[t] = (values[t] - past.mean()) / deviation
    return result


def log_returns(closes):
    closes = np.asarray(closes, dtype=float)
    result = np.full(len(closes), np.nan)
    result[1:] = np.log(closes[1:] / closes[:-1])
    return result


class Panel:
    """Series aligned on the stored SPY sessions, one row per company."""

    def __init__(self, connection, companies, start, through):
        self.calendar = [date.fromisoformat(row[0]) for row in connection.execute(
            "SELECT day FROM sessions WHERE day <= ? ORDER BY day", (through.isoformat(),))]
        index = {day: position for position, day in enumerate(self.calendar)}
        self.tickers = list(companies)
        rows = {ticker: position for position, ticker in enumerate(self.tickers)}
        shape = (len(self.tickers), len(self.calendar))
        self.articles = np.full(shape, np.nan)
        outlets = np.full(shape, np.nan)
        self.windows = {"observed": 0, "partial": 0, "missing": 0}
        for row in connection.execute("SELECT * FROM news_windows"):
            day = date.fromisoformat(row["day"])
            company = companies.get(row["ticker"])
            if company is None or company["query"] != row["query"] or day not in index:
                continue
            if self.calendar[0] < day and start <= day:
                self.windows[row["status"]] += 1
            if row["total_articles"] is not None:
                self.articles[rows[row["ticker"]], index[day]] = row["total_articles"]
                outlets[rows[row["ticker"]], index[day]] = row["unique_outlets"]
        closes = np.full((len(self.tickers) + 1, len(self.calendar)), np.nan)
        symbols = dict(rows, SPY=len(self.tickers))
        for row in connection.execute("SELECT ticker, day, close FROM prices"):
            day = date.fromisoformat(row["day"])
            if row["ticker"] in symbols and day in index:
                closes[symbols[row["ticker"]], index[day]] = row["close"]
        self.closes, self.market = closes[:-1], closes[-1]
        self.ar = np.vstack([log_returns(row) for row in self.closes]) - log_returns(self.market) \
            if self.tickers else np.empty(shape)
        self.z = np.vstack([abnormal(np.log1p(row)) for row in self.articles]) if self.tickers else np.empty(shape)
        self.z_outlets = np.vstack([abnormal(np.log1p(row)) for row in outlets]) if self.tickers else np.empty(shape)
        self.announcements = np.zeros(shape, dtype=bool)
        for row in connection.execute("SELECT ticker, day FROM earnings"):
            day = date.fromisoformat(row["day"])
            if row["ticker"] in rows and day in index:
                self.announcements[rows[row["ticker"]], index[day]] = True
        # The results day and the next trading day.
        self.earnings = self.announcements.copy()
        self.earnings[:, 1:] |= self.announcements[:, :-1]
        self.first = next((t for t, day in enumerate(self.calendar) if day >= start), len(self.calendar))
        self.last = len(self.calendar) - 1
        self.days = list(range(self.first, self.last + 1))

    def pairs(self, y, lag, *, exclude_earnings=False, x=None):
        x = self.z if x is None else x
        xs, ys, days = [], [], []
        for company in range(len(self.tickers)):
            for t in self.days:
                u = t + lag
                if not self.first <= u <= self.last:
                    continue
                if exclude_earnings and (self.earnings[company, t] or self.earnings[company, u]):
                    continue
                if np.isnan(x[company, t]) or np.isnan(y[company, u]):
                    continue
                xs.append(x[company, t])
                ys.append(y[company, u])
                days.append(min(t, u) - self.first)
        return np.array(xs), np.array(ys), np.array(days, dtype=int)

    def peaks(self, *, exclude_earnings):
        return [(company, t) for company in range(len(self.tickers)) for t in self.days
                if not np.isnan(self.z[company, t]) and self.z[company, t] > PEAK
                and not (exclude_earnings and self.earnings[company, t])]

    def usual(self, *, exclude_earnings):
        return [(company, t) for company in range(len(self.tickers)) for t in self.days
                if not np.isnan(self.z[company, t]) and abs(self.z[company, t]) <= USUAL
                and not (exclude_earnings and self.earnings[company, t])]


def correlation(panel, y, lag, *, exclude_earnings=False, x=None, repetitions=REPETITIONS):
    xs, ys, days = panel.pairs(y, lag, exclude_earnings=exclude_earnings, x=x)
    estimate = stats.spearman(xs, ys)
    draws = stats.bootstrap(lambda rows: stats.spearman(xs[rows], ys[rows]), days, len(panel.days),
                            repetitions=repetitions) if len(xs) >= 3 else np.array([])
    return dict(stats.interval(estimate, draws), n=int(len(xs)))


def event_means(panel, events, series, offset, repetitions):
    values, days = [], []
    for company, t in events:
        u = t + offset
        if panel.first <= u <= panel.last and not np.isnan(series[company, u]):
            values.append(series[company, u])
            days.append(t - panel.first)
    values, days = np.array(values), np.array(days, dtype=int)
    estimate = float(values.mean()) if len(values) else math.nan
    draws = stats.bootstrap(lambda rows: float(values[rows].mean()), days, len(panel.days),
                            repetitions=repetitions) if len(values) >= 3 else np.array([])
    return dict(stats.interval(estimate, draws), n=int(len(values)))


def regression(panel):
    absolute = np.abs(panel.ar) * 100
    y, x, groups, clusters = [], [], [], []
    for company in range(len(panel.tickers)):
        for t in panel.days:
            if t == 0 or panel.earnings[company, t]:
                continue
            values = (absolute[company, t], panel.z[company, t], panel.z[company, t - 1])
            if any(np.isnan(value) for value in values):
                continue
            y.append(values[0])
            x.append(values[1:])
            groups.append(company)
            clusters.append(t)
    result = stats.clustered_ols(y, x, groups, clusters) if y else None
    if not result:
        return None
    same_day, previous_day, info = result
    return {"same_day": same_day, "previous_day": previous_day, **info}


def point(entry, scale=1.0):
    if entry is None or entry["estimate"] is None or math.isnan(entry["estimate"]):
        return None
    if math.isnan(entry["low"]):
        return [round(entry["estimate"] * scale, 2)]
    return [round(entry[key] * scale, 2) for key in ("estimate", "low", "high")]


def chart(series, unit="", reference=0, center="Same day"):
    texts = OFFSET_TEXT[:2] + (center,) + OFFSET_TEXT[3:]
    return {"labels": [{"text": text, "offset": offset} for offset, text in zip(OFFSETS, texts)],
            "unit": unit, "reference": reference, "series": series}


def series(label, entries, color, *, dashed=False, signed=False, scale=1.0):
    return {"label": label, "color": color, "dashed": dashed, "signed": signed,
            "points": [point(entry, scale) for entry in entries],
            "n": [entry["n"] if entry else 0 for entry in entries]}


def verdict(entry, positive, negative, unclear):
    if entry["low"] is None or math.isnan(entry["low"]):
        return "There is not enough data yet to answer."
    if entry["low"] > 0:
        return positive
    if entry["high"] < 0:
        return negative
    return unclear


def event_difference(panel, peaks, usual, series, offset, repetitions):
    """Mean on big news days minus mean on usual days, both resampled with the same blocks of days."""
    values, groups, days = [], [], []
    for group, events in ((1, peaks), (0, usual)):
        for company, t in events:
            u = t + offset
            if panel.first <= u <= panel.last and not np.isnan(series[company, u]):
                values.append(series[company, u])
                groups.append(group)
                days.append(t - panel.first)
    values, groups, days = np.array(values), np.array(groups), np.array(days, dtype=int)

    def difference(rows):
        chosen, flags = values[rows], groups[rows]
        if not flags.any() or flags.all():
            return math.nan
        return float(chosen[flags == 1].mean() - chosen[flags == 0].mean())

    everything = np.arange(len(values))
    estimate = difference(everything) if len(values) else math.nan
    draws = stats.bootstrap(difference, days, len(panel.days), repetitions=repetitions) \
        if (groups == 1).sum() >= 3 else np.array([])
    return dict(stats.interval(estimate, draws), n=int((groups == 1).sum()))


def event_values(panel, peaks):
    """Every big news day with the gap from the market (signed, %) two days before to two days after."""
    rows = []
    for company, t in peaks:
        gaps = []
        for offset in OFFSETS:
            u = t + offset
            value = panel.ar[company, u] if panel.first <= u <= panel.last else math.nan
            gaps.append(None if np.isnan(value) else round(float(value) * 100, 2))
        rows.append({"ticker": panel.tickers[company], "day": panel.calendar[t].isoformat(),
                     "results": bool(panel.earnings[company, t]), "gaps": gaps})
    return rows


def event_chart(panel, *, exclude_earnings, repetitions):
    absolute = np.abs(panel.ar)
    peaks, usual = panel.peaks(exclude_earnings=exclude_earnings), panel.usual(exclude_earnings=exclude_earnings)
    means = {
        (name, measure): [event_means(panel, events, values, offset, repetitions) for offset in OFFSETS]
        for name, events in (("peaks", peaks), ("usual", usual))
        for measure, values in (("abs", absolute), ("signed", panel.ar))
    }
    differences = {measure: [event_difference(panel, peaks, usual, values, offset, repetitions) for offset in OFFSETS]
                   for measure, values in (("abs", absolute), ("signed", panel.ar))}
    result = chart([
        series("Around big news days", means["peaks", "abs"], 0, scale=100),
        series("Around usual news days", means["usual", "abs"], 1, dashed=True, scale=100),
        series("Around big news days", means["peaks", "signed"], 0, signed=True, scale=100),
        series("Around usual news days", means["usual", "signed"], 1, dashed=True, signed=True, scale=100),
    ], "%", center="News day")
    result["difference"] = [
        series("Big news days minus usual days", differences["abs"], 0, scale=100),
        series("Big news days minus usual days", differences["signed"], 0, signed=True, scale=100),
    ]
    result["events"] = event_values(panel, peaks)
    result["usual_days"] = len(usual)
    return len(peaks), means, result


def thirds(xs, ys):
    """Average gap from the market (%) on the third of days with the most news and on the third with the least."""
    size = len(xs) // 3
    if size < 3:
        return None
    order = np.argsort(xs, kind="mergesort")
    quiet, busy = ys[order[:size]], ys[order[-size:]]
    return {"days": int(size), "busy": round(float(busy.mean()) * 100, 2), "quiet": round(float(quiet.mean()) * 100, 2)}


def day_points(panel):
    """One row per company and study day for the scatter plots and the company pages."""
    rows = []
    for company, ticker in enumerate(panel.tickers):
        for t in panel.days:
            z, ar, articles = panel.z[company, t], panel.ar[company, t], panel.articles[company, t]
            rows.append({
                "ticker": ticker, "day": panel.calendar[t].isoformat(),
                "articles": None if np.isnan(articles) else int(articles),
                "z": None if np.isnan(z) else round(float(z), 2),
                "gap": None if np.isnan(ar) else round(float(ar) * 100, 2),
                "results": bool(panel.earnings[company, t]),
                "announcement": bool(panel.announcements[company, t]),
                "peak": bool(not np.isnan(z) and z > PEAK),
            })
    return rows


def company_rows(panel, companies, repetitions):
    absolute = np.abs(panel.ar)
    rows = []
    for row, ticker in enumerate(panel.tickers):
        xs, ys, days = [], [], []
        for t in panel.days:
            if not np.isnan(panel.z[row, t]) and not np.isnan(absolute[row, t]):
                xs.append(panel.z[row, t])
                ys.append(absolute[row, t])
                days.append(t - panel.first)
        xs, ys, days = np.array(xs), np.array(ys), np.array(days, dtype=int)
        estimate = stats.spearman(xs, ys)
        draws = stats.bootstrap(lambda chosen: stats.spearman(xs[chosen], ys[chosen]), days, len(panel.days),
                                repetitions=repetitions) if len(xs) >= 3 else np.array([])
        rows.append(dict(stats.interval(estimate, draws), n=int(len(xs)), ticker=ticker,
                         name=companies[ticker]["name"], query=companies[ticker]["query"],
                         thirds=thirds(xs, ys)))
    q, significant = stats.benjamini_hochberg([row["p"] for row in rows])
    for row, value, flag in zip(rows, q, significant):
        row["q"] = float(value)
        row["significant"] = bool(flag)
        row["interval"] = None if math.isnan(row["low"]) else [round(row["low"], 2), round(row["high"], 2)]
        row["estimate"] = None if math.isnan(row["estimate"]) else round(row["estimate"], 2)
        row["answer"] = verdict(
            row,
            "The stock tended to make bigger moves on days with more news than usual, after accounting for the "
            "wider market.",
            "The stock tended to make smaller moves on days with more news than usual.",
            "The estimates are too uncertain to tell whether days with more news also had bigger price moves.",
        )
    return sorted(rows, key=lambda row: row["ticker"])


def answer_text(h1, h1_clean, h3):
    if h1["low"] is None or math.isnan(h1["low"]):
        return "There is not enough data yet to answer the question."
    if h1["low"] > 0:
        text = ("Days with more news than usual tended to have bigger share price moves, even after accounting for "
                "the wider market.")
        if h1_clean["low"] is not None and not math.isnan(h1_clean["low"]) and h1_clean["low"] > 0:
            text += " The pattern holds when we leave out days around company results."
        else:
            text += " Without the days around company results, the pattern is no longer clear."
    elif h1["high"] < 0:
        text = "Days with more news than usual tended to have smaller share price moves than usual."
    else:
        text = ("So far, it is unclear whether days with more news than usual also had bigger share price moves, "
                "after accounting for the wider market.")
    if h3["low"] is not None and not math.isnan(h3["low"]) and h3["low"] > 0:
        text += " Big moves also tended to be followed by more news the next day."
    return text


def analyze(store, companies, *, cutoff=None, now=None, repetitions=REPETITIONS):
    """Aggregate results for the page. `cutoff` limits the data to the official reference date."""
    period = store.period()
    if period is None:
        raise ValueError("Acquire the SPY calendar before running the analysis")
    start = date.fromisoformat(period["history_start"])
    with store.transaction() as connection:
        latest = connection.execute(
            "SELECT max(day) FROM prices WHERE ticker = 'SPY' AND day <= ?",
            ((cutoff or date.max).isoformat(),),
        ).fetchone()[0]
        if latest is None or latest < start.isoformat():
            raise ValueError("Collect SPY prices for the historical period before running the analysis")
        through = date.fromisoformat(latest)
        panel = Panel(connection, companies, start, through)
    absolute = np.abs(panel.ar)
    lags = {
        (measure, clean): [correlation(panel, values, lag, exclude_earnings=clean, repetitions=repetitions)
                           for lag in OFFSETS]
        for measure, values in (("abs", absolute), ("signed", panel.ar)) for clean in (False, True)
    }
    h = {
        "H1": lags["abs", False][2], "H2": lags["abs", False][3],
        "H3": lags["abs", False][1], "H4": lags["signed", False][2],
    }
    q, _ = stats.benjamini_hochberg([h[key]["p"] for key in ("H1", "H2", "H3", "H4")])
    texts = {
        "H1": ("Same-day magnitude",
               "Days with more news tended to have bigger price moves, after accounting for the market.",
               "Days with more news tended to have smaller price moves than usual.",
               "It’s unclear whether days with more news also had bigger price moves."),
        "H2": ("Coverage comes first",
               "Extra news tended to be followed by bigger moves the next day.",
               "Extra news tended to be followed by calmer days.",
               "It’s unclear whether extra news goes with bigger moves the next day."),
        "H3": ("The move comes first",
               "Bigger moves tended to be followed by more news the next day.",
               "Bigger moves tended to be followed by less news the next day.",
               "It’s unclear whether bigger moves are followed by more news the next day."),
        "H4": ("Direction of the move",
               "Shares tended to do better than the market on days with more news.",
               "Shares tended to do worse than the market on days with more news.",
               "It’s unclear whether shares did better or worse than the market on days with more news."),
    }
    without = {"H1": lags["abs", True][2], "H2": lags["abs", True][3], "H3": lags["abs", True][1],
               "H4": lags["signed", True][2]}
    hypotheses = []
    for (key, entry), value in zip(h.items(), q):
        label, positive, negative, unclear = texts[key]
        hypotheses.append({
            "id": key, "label": label, "n": entry["n"], "p": entry["p"], "q": float(value),
            "estimate": None if math.isnan(entry["estimate"]) else round(entry["estimate"], 2),
            "interval": None if math.isnan(entry["low"]) else [round(entry["low"], 2), round(entry["high"], 2)],
            "without_earnings": point(without[key]),
            "conclusion": verdict(entry, positive, negative, unclear),
        })
    peaks, event_values, event = event_chart(panel, exclude_earnings=True, repetitions=repetitions)
    peaks_all, _, event_all = event_chart(panel, exclude_earnings=False, repetitions=repetitions)
    official = cutoff is not None and through == cutoff
    robustness = correlation(panel, absolute, 0, x=panel.z_outlets, repetitions=repetitions)
    results = {
        "mode": "study",
        "status": "official" if official else "provisional",
        "official_as_of": cutoff.isoformat() if cutoff else None,
        "computed_at": utc_text(now or utc_now()),
        "start": start.isoformat(), "through": through.isoformat(),
        "days": len(panel.days), "peaks": peaks, "peaks_with_earnings": peaks_all,
        "windows": panel.windows,
        "earnings_days": int(panel.announcements[:, panel.first:].sum()),
        "answer": answer_text(h["H1"], without["H1"], h["H3"]),
        "lag": chart([
            series("All trading days", lags["abs", False], 0),
            series("Leaving out results announcements", lags["abs", True], 1, dashed=True),
            series("All trading days", lags["signed", False], 0, signed=True),
            series("Leaving out results announcements", lags["signed", True], 1, dashed=True, signed=True),
        ]),
        "event": event, "event_all": event_all,
        "hypotheses": hypotheses,
        "regression": regression(panel),
        "robustness_unique_outlets": point(robustness) and {"same_day": point(robustness), "n": robustness["n"]},
        "companies": company_rows(panel, companies, max(200, repetitions // 2)),
        "points": day_points(panel),
        "thresholds": {"peak": PEAK, "usual": USUAL, "baseline_days": BASELINE_DAYS},
        "limits": list(LIMITS),
    }
    return clean(results), panel


def display_rows(panel):
    """Rebased closes (100 on the first study day), coverage peaks and results days for the page."""
    rows = []
    for ticker, closes, z, announcements in (
        *zip(panel.tickers, panel.closes, panel.z, panel.announcements),
        ("SPY", panel.market, None, None),
    ):
        base = next((closes[t] for t in panel.days if not np.isnan(closes[t])), math.nan)
        for t in panel.days:
            value = closes[t] / base * 100 if not (np.isnan(closes[t]) or math.isnan(base)) else None
            peak = bool(z is not None and not np.isnan(z[t]) and z[t] > PEAK)
            earnings = announcements is not None and bool(announcements[t])
            rows.append((ticker, panel.calendar[t].isoformat(), None if value is None else round(value, 2),
                         peak, earnings))
    return rows


def clean(value):
    """Strict JSON: NaN and infinities become null."""
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    if isinstance(value, (float, np.floating)):
        return None if not math.isfinite(float(value)) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def write_json(path, payload):
    path = Path(path)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
        json.dump(payload, temporary, indent=2)
        temporary.write("\n")
    Path(temporary.name).replace(path)


def publish(store, companies, *, cutoff=None, now=None, repetitions=REPETITIONS):
    """Recompute the results, refresh the display table and save the JSON read by the page.

    The official result is written once to `<db>.official.json` and never overwritten.
    """
    results, panel = analyze(store, companies, now=now, repetitions=repetitions)
    if cutoff is not None and results["through"] >= cutoff.isoformat():
        official_path = store.path.with_suffix(".official.json")
        if not official_path.exists():
            official, _ = analyze(store, companies, cutoff=cutoff, now=now, repetitions=repetitions)
            write_json(official_path, official)
        if results["through"] == cutoff.isoformat():
            results["status"] = "official"
    if cutoff is not None:
        results["official_as_of"] = cutoff.isoformat()
    with store.transaction(write=True) as connection:
        connection.execute("DELETE FROM market_display")
        connection.executemany("INSERT INTO market_display VALUES (?, ?, ?, ?, ?)", display_rows(panel))
    write_json(store.path.with_suffix(".results.json"), results)
    return results

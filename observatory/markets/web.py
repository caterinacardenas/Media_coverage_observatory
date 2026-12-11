"""Read-only views for the coverage and markets study."""

import json
import os
import sqlite3
from datetime import date

from flask import Blueprint, abort, render_template, request

from .store import MarketsStore

PAGE_SIZE = 5


def results_path(database):
    return database.with_suffix(".results.json")


def read_results(store):
    path = results_path(store.path)
    try:
        results = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        abort(503)
    if not isinstance(results, dict):
        abort(503)
    return results


def chart_data(results):
    """Only what the overview charts draw, so the page does not carry the whole results file twice."""
    keys = ("lag", "event", "event_all", "hypotheses", "points", "thresholds")
    data = {key: results.get(key) for key in keys}
    data["companies"] = [{key: company.get(key) for key in ("ticker", "name", "estimate", "interval", "n")}
                         for company in results.get("companies", [])]
    return data


def register_markets(app):
    app.jinja_env.globals["markets_enabled"] = bool(configured := os.getenv("OBS_MARKETS_DB_PATH"))
    if not configured:
        return
    store = MarketsStore(configured)
    routes = Blueprint("markets", __name__, url_prefix="/markets")

    @routes.get("")
    def overview():
        results = read_results(store)
        return render_template("markets.html", results=results, data=chart_data(results) if results else None,
                               params={}, summary={})

    @routes.get("/<ticker>")
    def company(ticker):
        results = read_results(store)
        companies = results["companies"] if results else []
        company = next((item for item in companies if item["ticker"] == ticker), None)
        if company is None:
            abort(404)
        try:
            days = company_days(store, company, results)
            selected = selected_day(days)
            page = selected_page(selected)
            articles = day_articles(store, company, selected["day"], page) if selected else []
        except sqlite3.Error:
            abort(503)
        context = dict(results=results, company=company, days=days, selected=selected, page=page,
                       articles=articles, page_size=PAGE_SIZE)
        if request.args.get("fragment") == "articles":
            return render_template("markets_day.html", **context)
        return render_template("markets_company.html", summary={}, params={}, **context)

    app.register_blueprint(routes)


def company_days(store, company, results):
    """One row per trading day: articles found, closes rebased to 100, gap from the market, flags."""
    points = {row["day"]: row for row in results.get("points", []) if row["ticker"] == company["ticker"]}
    with store.transaction() as connection:
        rows = connection.execute(
            """
            SELECT s.day, s.early_close, n.total_articles, n.received, n.status,
                   m.rebased_close, spy.rebased_close AS spy
            FROM sessions AS s
            LEFT JOIN news_windows AS n ON n.day = s.day AND n.ticker = ?1 AND n.query = ?2
            LEFT JOIN market_display AS m ON m.day = s.day AND m.ticker = ?1
            LEFT JOIN market_display AS spy ON spy.day = s.day AND spy.ticker = 'SPY'
            WHERE s.day BETWEEN ?3 AND ?4
            ORDER BY s.day
            """,
            (company["ticker"], company["query"], results["start"], results["through"]),
        ).fetchall()
    days = []
    for row in rows:
        point = points.get(row["day"], {})
        days.append({
            "day": row["day"], "articles": row["total_articles"], "stored": row["received"] or 0,
            "status": row["status"] or "missing", "close": row["rebased_close"], "spy": row["spy"],
            "gap": point.get("gap"), "z": point.get("z"), "peak": bool(point.get("peak")),
            "results": bool(point.get("results")), "announcement": bool(point.get("announcement")),
            "early_close": bool(row["early_close"]),
        })
    return days


def selected_day(days):
    """The day asked for in the address, otherwise the latest day with stored headlines."""
    wanted = request.args.get("day", "")
    try:
        wanted = date.fromisoformat(wanted).isoformat() if wanted else None
    except ValueError:
        abort(400)
    if wanted:
        match = next((day for day in days if day["day"] == wanted), None)
        if match is None:
            abort(404)
        return match
    return next((day for day in reversed(days) if day["stored"]), days[-1] if days else None)


def selected_page(day):
    pages = max(1, -(-day["stored"] // PAGE_SIZE)) if day else 1
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        abort(400)
    if not 1 <= page <= pages:
        abort(404)
    return {"number": page, "count": pages}


def day_articles(store, company, day, page):
    """Stored headlines of one news window, newest first, as GNews returned them (no deduplication)."""
    with store.transaction() as connection:
        return connection.execute(
            """
            SELECT a.title, a.url, a.publisher, a.published_at
            FROM news_windows AS n JOIN articles AS a ON a.attempt_id = n.attempt_id
            WHERE n.ticker = ? AND n.query = ? AND n.day = ?
            ORDER BY a.published_at DESC, a.canonical_url
            LIMIT ? OFFSET ?
            """,
            (company["ticker"], company["query"], day, PAGE_SIZE, (page["number"] - 1) * PAGE_SIZE),
        ).fetchall()

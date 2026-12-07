"""Read-only views for the coverage and markets study."""

import json
import os
import sqlite3

from flask import Blueprint, abort, render_template

from .store import MarketsStore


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


def split_chart(chart):
    if not chart:
        return None, None
    amount = [series for series in chart["series"] if not series.get("signed")]
    direction = [series for series in chart["series"] if series.get("signed")]
    return {**chart, "series": amount}, {**chart, "series": direction}


def register_markets(app):
    app.jinja_env.globals["markets_enabled"] = bool(configured := os.getenv("OBS_MARKETS_DB_PATH"))
    if not configured:
        return
    store = MarketsStore(configured)
    routes = Blueprint("markets", __name__, url_prefix="/markets")

    @routes.get("")
    def overview():
        results = read_results(store)
        charts = {key: split_chart(results.get(key)) for key in ("lag", "event", "event_all")} if results else {}
        return render_template("markets.html", results=results, charts=charts, params={}, summary={})

    @routes.get("/<ticker>")
    def company(ticker):
        results = read_results(store)
        companies = results["companies"] if results else []
        company = next((item for item in companies if item["ticker"] == ticker), None)
        if company is None:
            abort(404)
        try:
            rows, articles = company_data(store, company, results["start"], results["through"])
        except sqlite3.Error:
            abort(503)
        coverage, performance = company_charts(company, rows)
        return render_template(
            "markets_company.html", results=results, company=company, coverage=coverage,
            performance=performance, articles=articles, summary={}, params={},
        )

    app.register_blueprint(routes)


def company_data(store, company, start, end):
    params = (company["ticker"], company["query"], start, end)
    with store.transaction() as connection:
        rows = connection.execute(
            """
            SELECT s.day, s.early_close, n.total_articles, n.status, n.page_truncated,
                   m.rebased_close, m.peak, m.earnings, spy.rebased_close AS spy
            FROM sessions AS s
            LEFT JOIN news_windows AS n ON n.day = s.day AND n.ticker = ?1 AND n.query = ?2
            LEFT JOIN market_display AS m ON m.day = s.day AND m.ticker = ?1
            LEFT JOIN market_display AS spy ON spy.day = s.day AND spy.ticker = 'SPY'
            WHERE s.day BETWEEN ?3 AND ?4
            ORDER BY s.day
            """,
            params,
        ).fetchall()
        articles = connection.execute(
            """
            WITH headlines AS (
                SELECT a.title, a.url, a.publisher, a.published_at,
                       ROW_NUMBER() OVER (PARTITION BY a.title ORDER BY a.published_at DESC, a.canonical_url) AS position
                FROM news_windows AS n JOIN articles AS a ON a.attempt_id = n.attempt_id
                WHERE n.ticker = ? AND n.query = ? AND n.day BETWEEN ? AND ?
            )
            SELECT title, url, publisher, published_at FROM headlines
            WHERE position = 1 ORDER BY published_at DESC, title LIMIT 8
            """,
            params,
        ).fetchall()
    return rows, articles


def company_charts(company, rows):
    labels = [
        {"day": row["day"], "peak": bool(row["peak"]), "earnings": bool(row["earnings"]),
         "early_close": bool(row["early_close"]), "truncated": bool(row["page_truncated"])}
        for row in rows
    ]

    def points(field):
        return [[row[field]] if row[field] is not None else None for row in rows]

    coverage = {
        "labels": labels, "unit": " articles", "reference": 0, "missing_shading": True,
        "series": [{"label": "Articles found by GNews", "points": points("total_articles"), "color": 0, "bars": True}],
    }
    performance = None
    if any(row["rebased_close"] is not None or row["spy"] is not None for row in rows):
        performance = {
            "labels": labels, "unit": "", "reference": 100, "missing_shading": True,
            "series": [
                {"label": company["name"], "points": points("rebased_close"), "color": 0},
                {"label": "Wider market (SPY)", "points": points("spy"), "color": 1, "dashed": True},
            ],
        }
    return coverage, performance

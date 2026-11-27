"""Interfaccia web di sola lettura. I filtri sono parametri URL condivisibili."""

from datetime import date, timedelta

from flask import Flask, abort, render_template, request

from . import reports
from .models import ROME, parse_timestamp, utc_now

EARLIEST_DATE = date(1900, 1, 1)


class FilterError(ValueError):
    pass


def format_day(value, style="short"):
    if isinstance(value, str):
        value = date.fromisoformat(value)
    if style == "full":
        return f"{value:%A, %B} {value.day}, {value.year}"
    if style == "year":
        return f"{value:%b} {value.day}, {value.year}"
    return f"{value:%b} {value.day}"


def format_time(value):
    local = parse_timestamp(value).astimezone(ROME)
    return f"{format_day(local, 'year')} at {local:%H:%M}"


def date_filter(name, default, today):
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        chosen = date.fromisoformat(raw)
    except ValueError:
        raise FilterError("Use valid dates in YYYY-MM-DD format.") from None
    if not EARLIEST_DATE <= chosen <= today:
        raise FilterError("Choose a date up to today in Europe/Rome.")
    return chosen


def positive_arg(name, default=None):
    value = request.args.get(name)
    if value is None or value == "":
        return default
    try:
        integer = int(value)
    except ValueError:
        raise FilterError(f"Invalid {name.replace('_', ' ')}.") from None
    if integer < 1:
        raise FilterError(f"Invalid {name.replace('_', ' ')}.")
    return integer


def selection(summary, outlets, default_day=None, first=None):
    today = utc_now().astimezone(ROME).date()
    anchor = default_day or today
    if default_day is None and summary["demo_day"]:
        anchor = min(today, date.fromisoformat(summary["demo_day"]))
    day = date_filter("day", anchor, today)
    end = date_filter("end", anchor, today)
    start_default = end - timedelta(days=6)
    if first and first <= end:
        start_default = max(start_default, first)
    start = date_filter("start", start_default, today)
    if start > end:
        raise FilterError("Choose a start date on or before the end date.")
    outlet = positive_arg("outlet")
    if outlet is not None and all(row["id"] != outlet for row in outlets):
        raise FilterError("Choose an outlet from the archive.")
    return {"day": day, "start": start, "end": end, "outlet": outlet, "today": today}


def url_filters(filters):
    result = {field: filters[field].isoformat() for field in ("day", "start", "end")}
    if filters["outlet"] is not None:
        result["outlet"] = filters["outlet"]
    return result


def create_app(archive):
    app = Flask(__name__)
    app.jinja_env.filters["day_label"] = format_day
    app.jinja_env.filters["local_time"] = format_time
    app.jinja_env.filters["count"] = lambda value: f"{value:,}"

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.errorhandler(FilterError)
    def invalid_filter(error):
        return render_template("error.html", heading="Check your filters", message=str(error), summary={}, params={}), 400

    @app.errorhandler(404)
    def not_found(_error):
        return render_template(
            "error.html", heading="Page not found", message="This page is unavailable in the archive.",
            summary={}, params={},
        ), 404

    @app.get("/")
    def home():
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            version = summary["version"]
            outlets = reports.outlet_list(connection, version)
            filters = selection(summary, outlets)
            day, start, end, outlet = (filters[key] for key in ("day", "start", "end", "outlet"))
            events, stats, page, page_count = reports.event_day(
                connection, version, day, outlet, positive_arg("event_page", 1)
            )
            topics = reports.ranked_topics(connection, version, start, end, outlet)
            days = reports.coverage_by_day(connection, start, end)
            day_coverage = reports.coverage_by_day(connection, day, day)[0]
            timeline = reports.topic_timeline(connection, topics[:5], start, end, outlet)
        return render_template(
            "home.html", summary=summary, outlets=outlets, filters=filters, params=url_filters(filters),
            events=events, stats=stats, page=page, page_count=page_count, topics=topics,
            chart=reports.chart_data(days, timeline), day_coverage=day_coverage,
        )

    @app.get("/events/<int:event_id>")
    def event(event_id):
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            group = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if group is None:
                abort(404)
            group = reports.group_display(connection, group)
            topic_row = connection.execute("SELECT * FROM topics WHERE id = ?", (group["topic_id"],)).fetchone()
            related_topic = reports.group_display(connection, topic_row)
            first, last = (reports.local_day(group[key]) for key in ("first_at", "last_at"))
            outlets = reports.outlet_list(connection, group["version"])
            filters = selection(summary, outlets, last)
            info = reports.event_detail(
                connection, group, filters["day"], filters["outlet"], positive_arg("article_page", 1)
            )
            days = reports.coverage_by_day(connection, first, last)
            selected_day = reports.coverage_by_day(connection, filters["day"], filters["day"])[0]
        day_count = info["timeline"].get(filters["day"].isoformat())
        if day_count is None and selected_day["status"] == "covered":
            day_count = 0
        chart = reports.chart_data(days, [{"label": group["label"], "id": group["id"], "totals": info["timeline"]}])
        return render_template(
            "event.html", summary=summary, group=group, related_topic=related_topic, outlets=outlets,
            filters=filters, params=url_filters(filters), info=info, chart=chart,
            first=first, last=last, day_count=day_count,
        )

    @app.get("/topics/<int:topic_id>")
    def topic(topic_id):
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            group = connection.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
            if group is None:
                abort(404)
            group = reports.group_display(connection, group)
            first, last = (reports.local_day(group[key]) for key in ("first_at", "last_at"))
            outlets = reports.outlet_list(connection, group["version"])
            filters = selection(summary, outlets, last, first)
            start, end, outlet = (filters[key] for key in ("start", "end", "outlet"))
            info = reports.topic_detail(connection, group, start, end, outlet)
            days = reports.coverage_by_day(connection, start, end)
        return render_template(
            "topic.html", summary=summary, group=group, outlets=outlets,
            filters=filters, params=url_filters(filters), info=info,
            chart=reports.chart_data(days, info["series"]), all_days_covered=all(day["status"] == "covered" for day in days),
        )

    @app.get("/coverage")
    def coverage():
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            outlets = reports.outlet_list(connection, summary["version"])
            filters = selection(summary, outlets)
            methods = reports.collection_methods(connection)
            recent = reports.recent_runs(connection)
            days = reports.coverage_by_day(connection, filters["start"], filters["end"])
        return render_template(
            "coverage.html", summary=summary, filters=filters, params=url_filters(filters),
            methods=methods, recent=recent, days=days,
        )

    @app.get("/healthz")
    def health():
        with archive.transaction() as connection:
            connection.execute("SELECT key FROM archive_state LIMIT 1").fetchone()
        return {"status": "ok"}

    return app

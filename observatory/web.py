"""Interfaccia web di sola lettura. I filtri sono parametri URL condivisibili."""

from datetime import date, timedelta

from flask import Flask, abort, render_template, request, url_for

from . import reports
from .markets.web import register_markets
from .models import ROME, parse_timestamp, utc_now
from .sources import CATEGORIES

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


def selection(summary, outlets, default_day=None, first=None, *, category_view=False):
    today = utc_now().astimezone(ROME).date()
    anchor = default_day or today
    if default_day is None and summary["demo_day"]:
        anchor = min(today, date.fromisoformat(summary["demo_day"]))
    day = date_filter("day", anchor, today)
    end = date_filter("end", anchor, today)
    start_default = end - timedelta(days=reports.PRIMARY_TOPIC_WINDOW_DAYS - 1)
    if first and first <= end:
        start_default = max(start_default, first)
    start = date_filter("start", start_default, today)
    if start > end:
        raise FilterError("Choose a start date on or before the end date.")
    outlet = positive_arg("outlet")
    if outlet is not None and all(row["id"] != outlet for row in outlets):
        raise FilterError("Choose an outlet from the archive.")
    category = (request.args.get("category") or None) if category_view else None
    if category is not None and category not in CATEGORIES:
        raise FilterError("Choose a GNews category from the navigation.")
    return {"day": day, "start": start, "end": end, "outlet": outlet, "today": today, "category": category}


def url_filters(filters):
    result = {field: filters[field].isoformat() for field in ("day", "start", "end")}
    if filters["outlet"] is not None:
        result["outlet"] = filters["outlet"]
    if filters["category"] is not None:
        result["category"] = filters["category"]
    return result


def create_app(archive, *, category_view=False, topic_tags_only=False, daily_event_trends=False):
    app = Flask(__name__)
    app.jinja_env.globals["category_view"] = category_view
    app.jinja_env.globals["categories"] = CATEGORIES
    register_markets(app)
    app.jinja_env.filters["day_label"] = format_day
    app.jinja_env.filters["local_time"] = format_time
    app.jinja_env.filters["count"] = lambda value: f"{value:,}"

    def display_topic(topic):
        if topic_tags_only:
            return dict(topic, label=" · ".join(topic["tags"]), tags=(), source_url=None)
        return topic

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data: https:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    error_template = "legacy/error.html" if category_view else "error.html"

    @app.errorhandler(FilterError)
    def invalid_filter(error):
        return render_template(error_template, heading="Check your filters", message=str(error), summary={}, params={}), 400

    @app.errorhandler(404)
    def not_found(_error):
        return render_template(
            error_template, heading="Page not found", message="This page is unavailable in the archive.",
            summary={}, params={},
        ), 404

    if category_view:
        _register_legacy_views(app, archive, display_topic, daily_event_trends=daily_event_trends)
    else:
        from .dashboard import register_dashboard

        register_dashboard(app, archive)

    @app.get("/healthz")
    def health():
        with archive.transaction() as connection:
            connection.execute("SELECT key FROM archive_state LIMIT 1").fetchone()
        return {"status": "ok"}

    return app


def _register_legacy_views(app, archive, display_topic, *, daily_event_trends):
    """Viste della dashboard per categorie GNews, ancora sperimentale: restano come prima."""
    category_view = True

    @app.get("/")
    def home():
        fragment = request.args.get("fragment")
        if fragment not in {None, "topics", "events"}:
            abort(400)
        all_topics = request.args.get("topics") == "all"
        topic_page = positive_arg("topic_page", 1) if all_topics else 1
        event_page = positive_arg("event_page", 1)
        context = {}
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            version = summary["version"]
            outlets = reports.outlet_list(connection, version)
            filters = selection(summary, outlets, category_view=category_view)
            day, start, end, outlet = (filters[key] for key in ("day", "start", "end", "outlet"))
            category = filters["category"]
            if fragment != "topics":
                events, stats, event_page, event_page_count = reports.event_day(
                    connection, version, day, outlet, event_page, category=category,
                )
                context.update(
                    events=events, stats=stats, page=event_page, page_count=event_page_count,
                    day_coverage=reports.coverage_by_day(connection, day, day, category=category)[0],
                )
            if fragment != "events":
                leading_topics = reports.ranked_topics(connection, version, start, end, outlet, category=category)
                topic_total = leading_topics[0]["topic_total"] if leading_topics else 0
                topic_page_count = max(1, (topic_total + reports.TOPICS_PER_PAGE - 1) // reports.TOPICS_PER_PAGE)
                topic_page = min(topic_page, topic_page_count)
                topics = leading_topics if topic_page == 1 else reports.ranked_topics(
                    connection, version, start, end, outlet, page=topic_page, category=category,
                )
                context.update(
                    topics=[display_topic(topic) for topic in topics],
                    topic_total=topic_total, topic_page=topic_page, topic_page_count=topic_page_count,
                    topic_offset=(topic_page - 1) * reports.TOPICS_PER_PAGE,
                )
            if fragment is None:
                days = reports.coverage_by_day(connection, start, end, category=category)
                if category_view and daily_event_trends:
                    events_by_day = reports.leading_events_by_day(
                        connection, version, start, end, outlet, category=category,
                    )
                    chart_filters = url_filters(filters)
                    for chart_day in days:
                        event_params = chart_filters | {"day": chart_day["day"]}
                        chart_day["events"] = [
                            dict(event, url=url_for("event", event_id=event["id"], **event_params))
                            for event in events_by_day.get(chart_day["day"], ())
                        ]
                    context["chart"] = {
                        "kind": "daily-events", "days": days, "has_events": bool(events_by_day),
                        "selected_day": day.isoformat() if start <= day <= end else max(events_by_day, default=None),
                    }
                elif category_view:
                    series = reports.leading_event_timeline(
                        connection, version, start, end, outlet, category=category,
                    )
                    context["chart"] = reports.chart_data(days, series) | {"kind": "bar"}
                else:
                    featured = [display_topic(topic) for topic in leading_topics[:5]]
                    timeline = reports.topic_timeline(connection, featured, start, end, outlet)
                    context["chart"] = reports.chart_data(days, timeline)

        params = url_filters(filters)
        if all_topics:
            params["topics"] = "all"
            if topic_page > 1:
                params["topic_page"] = topic_page
        if event_page > 1:
            params["event_page"] = event_page
        if fragment != "events":
            params_for_topics = {key: value for key, value in params.items() if key not in {"topics", "topic_page"}}
            context["topic_options"] = {
                "top": url_for("home", **params_for_topics, _anchor="ranked-topics"),
                "all": url_for("home", **params_for_topics, topics="all", _anchor="ranked-topics"),
                "previous": url_for("home", **params_for_topics, topics="all", topic_page=topic_page - 1,
                                    _anchor="ranked-topics"),
                "next": url_for("home", **params_for_topics, topics="all", topic_page=topic_page + 1,
                                _anchor="ranked-topics"),
            }
        if fragment != "topics":
            params_for_events = {key: value for key, value in params.items() if key != "event_page"}
            context["event_options"] = {
                "previous": url_for("home", **params_for_events, event_page=event_page - 1, _anchor="daily-events"),
                "next": url_for("home", **params_for_events, event_page=event_page + 1, _anchor="daily-events"),
            }
        template = f"legacy/home_{fragment}.html" if fragment else "legacy/home.html"
        return render_template(template, summary=summary, outlets=outlets, filters=filters,
                               params=params, all_topics=all_topics, **context)

    @app.get("/events/<int:event_id>")
    def event(event_id):
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            group = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if group is None:
                abort(404)
            group = reports.group_display(connection, group)
            topic_row = connection.execute("SELECT * FROM topics WHERE id = ?", (group["topic_id"],)).fetchone()
            related_topic = display_topic(reports.group_display(connection, topic_row, topic=True))
            first, last = (reports.local_day(group[key]) for key in ("first_at", "last_at"))
            outlets = reports.outlet_list(connection, group["version"])
            filters = selection(summary, outlets, last, category_view=category_view)
            category = filters["category"]
            info = reports.event_detail(
                connection, group, filters["day"], filters["outlet"], positive_arg("article_page", 1),
                category=category,
            )
            days = reports.coverage_by_day(connection, first, last, category=category)
            selected_day = reports.coverage_by_day(
                connection, filters["day"], filters["day"], category=category,
            )[0]
        day_count = info["timeline"].get(filters["day"].isoformat())
        if day_count is None and selected_day["status"] == "covered":
            day_count = 0
        chart = reports.chart_data(days, [{"label": group["label"], "id": group["id"], "totals": info["timeline"]}])
        return render_template(
            "legacy/event.html", summary=summary, group=group, related_topic=related_topic, outlets=outlets,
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
            group = display_topic(reports.group_display(connection, group, topic=True))
            first, last = (reports.local_day(group[key]) for key in ("first_at", "last_at"))
            outlets = reports.outlet_list(connection, group["version"])
            filters = selection(summary, outlets, last, first, category_view=category_view)
            start, end, outlet = (filters[key] for key in ("start", "end", "outlet"))
            category = filters["category"]
            info = reports.topic_detail(connection, group, start, end, outlet, category=category)
            days = reports.coverage_by_day(connection, start, end, category=category)
        return render_template(
            "legacy/topic.html", summary=summary, group=group, outlets=outlets,
            filters=filters, params=url_filters(filters), info=info,
            chart=reports.chart_data(days, info["series"]), all_days_covered=all(day["status"] == "covered" for day in days),
        )

    @app.get("/coverage")
    def coverage():
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            outlets = reports.outlet_list(connection, summary["version"])
            filters = selection(summary, outlets, category_view=category_view)
            methods = reports.collection_methods(connection)
            recent = reports.recent_runs(connection)
            days = reports.coverage_by_day(
                connection, filters["start"], filters["end"], category=filters["category"],
            )
        return render_template(
            "legacy/coverage.html", summary=summary, filters=filters, params=url_filters(filters),
            methods=methods, recent=recent, days=days,
        )

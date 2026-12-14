"""Viste della dashboard principale.

Livelli e misure seguono la skill media-observatory-dataviz (open-decisions.md):
- un giorno si legge per eventi, ordinati per testate distinte e poi per articoli;
- un periodo si legge per topic, con articoli al giorno e il totale raccolto come contesto;
- i conteggi dei gruppi sono minimi ("at least"), i giorni senza dati restano vuoti.
"""

from datetime import date, timedelta

from flask import abort, redirect, render_template, request, url_for

from . import reports
from .event_fusion import fused_into
from .event_merges import merged_into as merged_into_story, story_events
from .models import ROME, parse_timestamp, utc_now
from .web import EARLIEST_DATE, FilterError, positive_arg, selection, url_filters

# Il worker tenta un'acquisizione ogni ora: oltre tre ore senza aggiornamenti riusciti
# la pagina avvisa che i dati potrebbero non essere aggiornati.
STALE_AFTER = timedelta(hours=3)
PERIOD_PRESETS = (7, 14, 30)


def _choice(name, allowed):
    value = request.args.get(name)
    if value is not None and value not in allowed:
        raise FilterError(f"Invalid {name.replace('_', ' ')}.")
    return value


def _day_arg(name, start, end):
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        chosen = date.fromisoformat(raw)
    except ValueError:
        raise FilterError("Use valid dates in YYYY-MM-DD format.") from None
    return chosen if start <= chosen <= end else None


def _home_period(filters):
    """Il periodo dei topic è indipendente dal giorno degli eventi: finisce su `end`.

    La lunghezza arriva da `days`; i link delle altre pagine portano start/end, e allora
    la lunghezza è quella di start/end. La panoramica non filtra per testata.
    """
    if request.args.get("days"):
        length = positive_arg("days")
    elif "start" in request.args:
        length = (filters["end"] - filters["start"]).days + 1
    else:
        length = reports.PRIMARY_TOPIC_WINDOW_DAYS
    end = filters["end"]
    if length > (end - EARLIEST_DATE).days + 1:
        raise FilterError("Choose a shorter topic period.")
    return dict(filters, start=end - timedelta(days=length - 1), outlet=None), length


def _home_params(filters, length, **changes):
    """Parametri dei link che restano sulla panoramica: giorno degli eventi, fine e lunghezza del periodo."""
    result = {"day": filters["day"].isoformat(), "end": filters["end"].isoformat(), "days": length}
    return result | changes


def _days(days, today):
    """Giorni per i grafici: stato di acquisizione, weekend e giorno in corso."""
    return [
        dict(day, weekend=date.fromisoformat(day["day"]).weekday() >= 5, today=day["day"] == today.isoformat())
        for day in days
    ]


def data_status(summary, days=None, start=None, end=None):
    """Stato dei dati mostrato in ogni pagina: fonte, archivio, aggiornamento e buchi del periodo."""
    last_success = summary.get("last_success")
    stale = last_success is None or utc_now() - parse_timestamp(last_success) > STALE_AFTER
    status = {"last_success": last_success, "stale": stale, "start": start, "end": end}
    if days is not None:
        status["missing"] = sum(day["status"] == "missing" for day in days)
        status["partial"] = sum(day["status"] == "partial" and not day.get("today") for day in days)
        status["today_partial"] = any(day.get("today") and day["status"] != "covered" for day in days)
    return status


def _clock(value):
    return f"{parse_timestamp(value).astimezone(ROME):%H:%M}" if value else None


def format_moment(value):
    local = parse_timestamp(value).astimezone(ROME)
    return f"{local:%b} {local.day}, {local:%H:%M}"


def register_dashboard(app, archive):
    app.jinja_env.filters["rome_clock"] = lambda value: f"{parse_timestamp(value).astimezone(ROME):%H:%M}"
    app.jinja_env.filters["rome_moment"] = format_moment
    app.jinja_env.globals["short_topic"] = reports.short_topic_name

    @app.get("/")
    def home():
        events_choice = _choice("events", {"10", "all"})
        limit = None if events_choice == "all" else int(events_choice or reports.DAY_EVENT_LIMITS[0])
        event_page = positive_arg("event_page", 1) if events_choice == "all" else 1
        all_topics = _choice("topics", {"all"}) == "all"
        topic_page = positive_arg("topic_page", 1) if all_topics else 1
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            version = summary["version"]
            outlets = reports.outlet_list(connection, version)
            filters, period_length = _home_period(selection(summary, outlets))
            day, start, end, outlet, today = (filters[key] for key in ("day", "start", "end", "outlet", "today"))
            day_status = _days(reports.coverage_by_day(connection, day, day), today)[0]
            overview = reports.day_overview(connection, version, day, outlet, limit=limit, page=event_page)
            days = _days(reports.coverage_by_day(connection, start, end), today)
            per_page = reports.PERIOD_TOPICS_PER_PAGE
            topics = reports.period_topics(connection, version, start, end, outlet, page=topic_page)
            leading = topics if topic_page == 1 else reports.period_topics(connection, version, start, end, outlet)
            topic_total = topics[0]["topic_total"] if topics else (leading[0]["topic_total"] if leading else 0)
            featured = leading[:reports.FEATURED_TOPICS]
            timeline = reports.topic_timeline(connection, featured, start, end, outlet)
            featured_tags = {topic["id"]: topic["tags"] for topic in featured}
            collected = reports.collected_by_day(connection, version, start, end, outlet)

        params = url_filters(filters)
        # Livello: topic. Misura: articoli al giorno (minimi), scala y condivisa fra i pannelli.
        totals = {topic["id"]: topic for topic in featured}
        chart = {
            "kind": "panels",
            "days": days,
            "series": [
                {
                    "id": item["id"],
                    "label": reports.short_topic_name(featured_tags[item["id"]], item["label"]),
                    "title": item["label"],
                    "url": url_for("topic", topic_id=item["id"], **params),
                    "points": reports.daily_points(days, item["totals"]),
                    "articles": totals[item["id"]]["articles"],
                    "outlets": totals[item["id"]]["outlets"],
                }
                for item in timeline
            ],
            "collected": reports.daily_points(days, collected),
            "updated": _clock(summary["last_success"]),
        }
        home_params = _home_params(filters, period_length)
        presets = [
            {
                "days": length,
                "current": length == period_length,
                "url": url_for("home", **dict(home_params, days=length), _anchor="period"),
            }
            for length in PERIOD_PRESETS
        ]
        topic_page_count = max(1, (topic_total + per_page - 1) // per_page)
        return render_template(
            "home.html", summary=summary, outlets=outlets, filters=filters, params=params, home_params=home_params,
            status=data_status(summary, days, start, end), day_status=day_status, overview=overview,
            events_choice=events_choice, limit=limit, chart=chart, topics=topics, topic_total=topic_total,
            all_topics=all_topics, topic_page=min(topic_page, topic_page_count), topic_page_count=topic_page_count,
            topic_offset=(topic_page - 1) * per_page, topic_max=leading[0]["outlets"] if leading else 0,
            featured_index={topic["id"]: index for index, topic in enumerate(featured)}, presets=presets, period_length=period_length,
            previous_day=day - timedelta(days=1), next_day=day + timedelta(days=1) if day < today else None,
            previous_end=end - timedelta(days=1), next_end=end + timedelta(days=1) if end < today else None,
            last_update=summary["last_success"],
        )

    @app.get("/topics/<int:topic_id>")
    def topic(topic_id):
        events_choice = _choice("events", {"all"})
        outlets_choice = _choice("outlets", {"all"})
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            row = connection.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
            if row is None:
                abort(404)
            group = reports.group_display(connection, row, topic=True)
            first, last = (reports.local_day(group[key]) for key in ("first_at", "last_at"))
            outlets = reports.outlet_list(connection, group["version"])
            filters = selection(summary, outlets, last, first)
            start, end, outlet, today = (filters[key] for key in ("start", "end", "outlet", "today"))
            info = reports.topic_period(connection, group, start, end, outlet)
            days = _days(reports.coverage_by_day(connection, start, end), today)
            collected = reports.collected_by_day(connection, group["version"], start, end, outlet)
            chosen = _day_arg("on", start, end)
            selected = chosen.isoformat() if chosen else reports.highest_day(days, info["totals"], today)
            day_events = reports.topic_day_events(connection, topic_id, date.fromisoformat(selected), outlet) \
                if selected else []
        params = url_filters(filters)
        selected_status = next((day for day in days if day["day"] == selected), None)
        # Livello: un topic. Misura: articoli al giorno (minimi), con il totale raccolto sotto.
        chart = {
            "kind": "columns",
            "days": days,
            "points": reports.daily_points(days, info["totals"]),
            "collected": reports.daily_points(days, collected),
            "selected": selected,
            "updated": _clock(summary["last_success"]),
            "urls": [
                url_for("topic", topic_id=topic_id, **dict(params, on=day["day"]), _anchor="day-events")
                for day in days
            ],
        }
        top_outlets, other_outlets = reports.split_outlets(info["publishers"])
        return render_template(
            "topic.html", summary=summary, group=group, outlets=outlets, filters=filters, params=params,
            status=data_status(summary, days, start, end), info=info, chart=chart, first=first, last=last,
            selected=date.fromisoformat(selected) if selected else None, selected_status=selected_status,
            selected_default=chosen is None, day_events=day_events,
            events_shown=info["events"] if events_choice == "all" else info["events"][:reports.TOPIC_EVENTS_SHOWN],
            show_all_outlets=outlets_choice == "all", top_outlets=top_outlets, other_outlets=other_outlets,
            outlet_count=len(info["publishers"]),
        )

    @app.get("/events/<int:event_id>")
    def event(event_id):
        sort = _choice("sort", set(reports.ARTICLE_SORTS)) or "newest"
        outlets_choice = _choice("outlets", {"all"})
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            row = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if row is None:
                # Un evento fuso a giorno chiuso vive dentro l'evento che lo ha assorbito.
                target = fused_into(connection, event_id)
                if target is None:
                    abort(404)
                return redirect(url_for("event", event_id=target, **request.args), code=301)
            group = reports.group_display(connection, row)
            topic_row = connection.execute("SELECT * FROM topics WHERE id = ?", (group["topic_id"],)).fetchone()
            related_topic = reports.group_display(connection, topic_row, topic=True)
            topic_events = connection.execute(
                "SELECT COUNT(*) FROM events WHERE topic_id = ?", (group["topic_id"],),
            ).fetchone()[0]
            # Eventi uniti a questo nella vista del giorno: la pagina li mostra insieme,
            # così i conteggi coincidono con la classifica del giorno.
            merged = story_events(connection, group["version"], event_id)
            merged_into = [dict(row) for row in merged_into_story(connection, group["version"], event_id)]
            event_ids = [event_id, *merged]
            info = reports.event_overview(connection, group, event_ids)
            first, last = (reports.local_day(group[key]) for key in ("first_at", "last_at"))
            if merged and info["timeline"]:
                first = min(first, date.fromisoformat(min(info["timeline"])))
                last = max(last, date.fromisoformat(max(info["timeline"])))
            outlets = reports.outlet_list(connection, group["version"])
            filters = selection(summary, outlets, last)
            listing = reports.event_articles(
                connection, event_ids, sort=sort, page=positive_arg("article_page", 1), total=info["articles"],
            )
            dots = reports.event_dots(connection, event_ids, info["publishers"])
            times = reports.event_times(connection, event_ids)
            days = _days(reports.coverage_by_day(connection, first, last), filters["today"])
        params = url_filters(filters)
        # Livello: un evento. Sopra: articoli di tutte le testate per fascia oraria (istogramma).
        # Sotto: un punto per articolo, righe = testate con più articoli, ordinate per primo articolo.
        shown = info["publishers"][:reports.DOT_TIMELINE_OUTLETS]
        chart = {
            "kind": "dots",
            "articles": dots,
            "outlets": [row["name"] for row in shown],
            "outlet_articles": {row["name"]: row["articles"] for row in shown},
            "times": times,
            "days": [{"day": day["day"], "status": day["status"]} for day in days],
            "bounds": reports.day_bounds(first, last),
        }
        top_outlets, other_outlets = reports.split_outlets(info["publishers"])
        return render_template(
            "event.html", summary=summary, group=group, related_topic=related_topic, topic_events=topic_events,
            outlets=outlets, filters=filters, params=params, status=data_status(summary, days, first, last),
            info=info, listing=listing, sort=sort, chart=chart, first=first, last=last,
            show_all_outlets=outlets_choice == "all", top_outlets=top_outlets, other_outlets=other_outlets,
            outlet_count=len(info["publishers"]), dot_outlets=reports.DOT_TIMELINE_OUTLETS,
            merged_count=len(merged), merged_into=merged_into,
        )

    @app.get("/coverage")
    def coverage():
        with archive.transaction() as connection:
            summary = reports.archive_summary(connection)
            outlets = reports.outlet_list(connection, summary["version"])
            filters = selection(summary, outlets)
            methods = reports.collection_methods(connection)
            recent = reports.recent_runs(connection)
            days = _days(reports.coverage_by_day(connection, filters["start"], filters["end"]), filters["today"])
            collected = reports.collected_by_day(connection, summary["version"], filters["start"], filters["end"])
        for day in days:
            day["articles"] = collected.get(day["day"])
        return render_template(
            "coverage.html", summary=summary, filters=filters, params=url_filters(filters),
            status=data_status(summary, days, filters["start"], filters["end"]),
            methods=methods, recent=recent, days=days,
        )

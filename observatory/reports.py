"""Letture dell'archivio per dashboard, eventi, topic e copertura dei dati."""

import json
from datetime import date, timedelta

from .archive import get_state, has_article_images, has_group_labels
from .labels import deduplicate_possessive_tags
from .models import ROME, day_start, days_between, parse_timestamp, utc_text

EVENTS_PER_PAGE = 10
ARTICLES_PER_PAGE = 30
TOPICS_PER_PAGE = 10


def _label_expression(connection, alias):
    if has_group_labels(connection):
        return (
            f"CASE WHEN {alias}.label_article_id IS NOT NULL "
            f"THEN COALESCE({alias}.label_title, {alias}.label) ELSE {alias}.label END"
        )
    return f"{alias}.label"


def group_display(connection, row):
    group = dict(row)
    group["tags"] = deduplicate_possessive_tags(json.loads(group.get("label_tags", "[]")))
    group["source_url"] = None
    if group.get("label_article_id") is not None and group.get("label_title"):
        group["label"] = group["label_title"]
        source = connection.execute(
            "SELECT url FROM articles WHERE id = ?", (group["label_article_id"],),
        ).fetchone()
        if source is not None:
            group["source_url"] = source["url"]
    return group


def archive_summary(connection):
    last_success = connection.execute(
        """
        SELECT MAX(finished_at) FROM acquisition_runs
        WHERE status = 'success' AND processed_at IS NOT NULL
        """
    ).fetchone()[0]
    recent = connection.execute("SELECT status, processed_at FROM acquisition_runs ORDER BY id DESC LIMIT 1").fetchone()
    publication_range = connection.execute(
        """
        SELECT (SELECT MIN(publication_day) FROM articles) AS first,
               (SELECT MAX(publication_day) FROM articles) AS last
        """
    ).fetchone()
    return {
        "last_success": last_success,
        "recent": recent,
        "mode": get_state(connection, "mode"),
        "version": get_state(connection, "active_clustering"),
        "demo_day": get_state(connection, "demo_day"),
        "first_article_day": date.fromisoformat(publication_range["first"]) if publication_range["first"] else None,
        "last_article_day": date.fromisoformat(publication_range["last"]) if publication_range["last"] else None,
    }


def local_day(timestamp):
    return parse_timestamp(timestamp).astimezone(ROME).date()


def outlet_list(connection, version):
    return connection.execute(
        """
        SELECT p.id, p.name, p.domain FROM publishers p
        WHERE EXISTS (
            SELECT 1 FROM articles a JOIN memberships m ON m.article_id = a.id
            WHERE a.publisher_id = p.id AND m.version = ?
        )
        ORDER BY p.name COLLATE NOCASE, p.id
        """,
        (version,),
    ).fetchall()


def _period(start, end, outlet):
    return {"start": start.isoformat(), "end": end.isoformat(), "outlet": outlet}


def event_day(connection, version, day, outlet, page):
    parameters = {"version": version, "day": day.isoformat(), "outlet": outlet}
    statistics = connection.execute(
        """
        SELECT COUNT(*) AS articles, COUNT(DISTINCT a.publisher_id) AS outlets,
               COUNT(DISTINCT m.event_id) AS events
        FROM articles a JOIN memberships m ON m.article_id = a.id
        WHERE m.version = :version AND a.publication_day = :day
          AND (:outlet IS NULL OR a.publisher_id = :outlet)
        """,
        parameters,
    ).fetchone()
    page_count = max(1, (statistics["events"] + EVENTS_PER_PAGE - 1) // EVENTS_PER_PAGE)
    page = min(page, page_count)
    label = _label_expression(connection, "e")
    events = connection.execute(
        f"""
        SELECT e.id, {label} AS label, COUNT(*) AS articles, COUNT(DISTINCT a.publisher_id) AS outlets
        FROM articles a JOIN memberships m ON m.article_id = a.id JOIN events e ON e.id = m.event_id
        WHERE m.version = :version AND a.publication_day = :day
          AND (:outlet IS NULL OR a.publisher_id = :outlet)
        GROUP BY e.id ORDER BY articles DESC, outlets DESC, e.id
        LIMIT :limit OFFSET :offset
        """,
        dict(parameters, limit=EVENTS_PER_PAGE, offset=(page - 1) * EVENTS_PER_PAGE),
    ).fetchall()
    return events, statistics, page, page_count


def ranked_topics(connection, version, start, end, outlet, *, page=1):
    label = _label_expression(connection, "t")
    labeled = has_group_labels(connection)
    tags = "t.label_tags" if labeled else "'[]'"
    representative = "t.label_article_id" if labeled else "NULL"
    image = "NULL"
    if has_article_images(connection):
        image = """
        COALESCE(
            (SELECT image_url FROM articles WHERE id = ranked.representative_id),
            (
                SELECT a.image_url
                FROM events e JOIN memberships m ON m.event_id = e.id
                JOIN articles a ON a.id = m.article_id
                WHERE e.topic_id = ranked.id AND m.version = :version AND a.image_url IS NOT NULL
                ORDER BY a.published_at DESC, a.id DESC LIMIT 1
            )
        )
        """
    rows = connection.execute(
        f"""
        WITH ranked AS (
            SELECT t.id, {label} AS label, {tags} AS label_tags, {representative} AS representative_id,
                   COUNT(*) OVER () AS topic_total,
                   COUNT(*) AS articles, COUNT(DISTINCT e.id) AS events,
                   COUNT(DISTINCT a.publisher_id) AS outlets
            FROM articles a
            JOIN memberships m ON m.article_id = a.id JOIN events e ON e.id = m.event_id
            JOIN topics t ON t.id = e.topic_id
            WHERE m.version = :version AND a.publication_day BETWEEN :start AND :end
              AND (:outlet IS NULL OR a.publisher_id = :outlet)
            GROUP BY t.id ORDER BY articles DESC, t.id LIMIT :limit OFFSET :offset
        )
        SELECT ranked.*, {image} AS image_url FROM ranked ORDER BY articles DESC, id
        """,
        dict(_period(start, end, outlet), version=version, limit=TOPICS_PER_PAGE, offset=(page - 1) * TOPICS_PER_PAGE),
    ).fetchall()
    return [dict(row, tags=deduplicate_possessive_tags(json.loads(row["label_tags"]))) for row in rows]


def topic_timeline(connection, ranked, start, end, outlet):
    if not ranked:
        return []
    placeholders = ", ".join("?" for _ in ranked)
    rows = connection.execute(
        f"""
        SELECT e.topic_id, a.publication_day, COUNT(*) AS articles
        FROM events e JOIN memberships m ON m.event_id = e.id
        JOIN articles a ON a.id = m.article_id
        WHERE e.topic_id IN ({placeholders}) AND a.publication_day BETWEEN ? AND ?
          AND (? IS NULL OR a.publisher_id = ?)
        GROUP BY e.topic_id, a.publication_day
        """,
        (*(topic["id"] for topic in ranked), start.isoformat(), end.isoformat(), outlet, outlet),
    )
    totals = {topic["id"]: {} for topic in ranked}
    for row in rows:
        totals[row["topic_id"]][row["publication_day"]] = row["articles"]
    return [
        {"label": topic["label"], "id": topic["id"], "tags": topic.get("tags", []), "totals": totals[topic["id"]]}
        for topic in ranked
    ]


def coverage_by_day(connection, start, end):
    windows = connection.execute(
        """
        SELECT window_start, window_end, status, processed_at, limited
        FROM acquisition_runs
        WHERE window_end > ? AND window_start < ? AND status != 'failed'
        ORDER BY window_start
        """,
        (utc_text(day_start(start)), utc_text(day_start(end + timedelta(days=1)))),
    )
    days = {day: [] for day in days_between(start, end)}
    for run in windows:
        first, last = parse_timestamp(run["window_start"]), parse_timestamp(run["window_end"])
        for day in days_between(
            max(start, first.astimezone(ROME).date()),
            min(end, (last - timedelta(microseconds=1)).astimezone(ROME).date()),
        ):
            days[day].append((first, last, run))

    result = []
    for day, observations in days.items():
        cursor = day_start(day)
        # Uniamo finestre riuscite e adiacenti. Anche un giorno con zero articoli
        # vale zero nel grafico soltanto se l'intera giornata è stata osservata.
        for first, last, run in observations:
            if run["status"] == "success" and run["processed_at"] and first <= cursor < last:
                cursor = last
        covered = cursor >= day_start(day + timedelta(days=1))
        result.append({
            "day": day.isoformat(),
            "status": "covered" if covered else "partial" if observations else "missing",
            "limited": any(run["limited"] for _, _, run in observations),
        })
    return result


def chart_data(days, series):
    dataset = []
    for item in series:
        totals = item["totals"]
        points = [
            totals[day["day"]] if day["day"] in totals else 0 if day["status"] == "covered" else None
            for day in days
        ]
        dataset.append({"label": item["label"], "id": item["id"], "tags": item.get("tags", []), "points": points})
    return {"days": days, "series": dataset}


def event_detail(connection, event, day, outlet, page):
    parameters = {"event": event["id"], "day": day.isoformat(), "outlet": outlet}
    timeline = connection.execute(
        """
        SELECT a.publication_day, COUNT(*) AS articles
        FROM memberships m JOIN articles a ON a.id = m.article_id
        WHERE m.event_id = :event AND (:outlet IS NULL OR a.publisher_id = :outlet)
        GROUP BY a.publication_day
        """,
        parameters,
    ).fetchall()
    publishers = connection.execute(
        """
        SELECT p.id, p.name, p.domain, COUNT(*) AS articles
        FROM memberships m JOIN articles a ON a.id = m.article_id
        JOIN publishers p ON p.id = a.publisher_id
        WHERE m.event_id = :event AND (:outlet IS NULL OR a.publisher_id = :outlet)
        GROUP BY p.id ORDER BY articles DESC, p.name
        """,
        parameters,
    ).fetchall()
    total = sum(row["articles"] for row in timeline)
    page_count = max(1, (total + ARTICLES_PER_PAGE - 1) // ARTICLES_PER_PAGE)
    page = min(page, page_count)
    articles = connection.execute(
        """
        SELECT a.title, a.url, a.published_at, p.name AS publisher
        FROM memberships m JOIN articles a ON a.id = m.article_id
        JOIN publishers p ON p.id = a.publisher_id
        WHERE m.event_id = :event AND (:outlet IS NULL OR a.publisher_id = :outlet)
        ORDER BY (a.publication_day = :day) DESC, a.published_at DESC, a.id
        LIMIT :limit OFFSET :offset
        """,
        dict(parameters, limit=ARTICLES_PER_PAGE, offset=(page - 1) * ARTICLES_PER_PAGE),
    ).fetchall()
    return {
        "timeline": {row["publication_day"]: row["articles"] for row in timeline},
        "publishers": publishers,
        "total": total,
        "articles": articles,
        "page": page,
        "page_count": page_count,
    }


def topic_detail(connection, topic, start, end, outlet):
    parameters = dict(_period(start, end, outlet), topic=topic["id"])
    label = _label_expression(connection, "e")
    events = connection.execute(
        f"""
        SELECT e.id, {label} AS label, COUNT(*) AS articles, COUNT(DISTINCT a.publisher_id) AS outlets,
               MAX(a.publication_day) AS latest_day
        FROM events e JOIN memberships m ON m.event_id = e.id JOIN articles a ON a.id = m.article_id
        WHERE e.topic_id = :topic AND a.publication_day BETWEEN :start AND :end
          AND (:outlet IS NULL OR a.publisher_id = :outlet)
        GROUP BY e.id ORDER BY articles DESC, e.id
        """,
        parameters,
    ).fetchall()
    publishers = connection.execute(
        """
        SELECT p.id, p.name, p.domain, COUNT(*) AS articles
        FROM events e JOIN memberships m ON m.event_id = e.id
        JOIN articles a ON a.id = m.article_id JOIN publishers p ON p.id = a.publisher_id
        WHERE e.topic_id = :topic AND a.publication_day BETWEEN :start AND :end
          AND (:outlet IS NULL OR a.publisher_id = :outlet)
        GROUP BY p.id ORDER BY articles DESC, p.name
        """,
        parameters,
    ).fetchall()
    series = topic_timeline(connection, [topic], start, end, outlet)
    top_days = sorted(series[0]["totals"], key=lambda day: (-series[0]["totals"][day], day))[:3]
    peaks = []
    if top_days:
        parameters.update({f"day{index}": day for index, day in enumerate(top_days)})
        placeholders = ", ".join(f":day{index}" for index in range(len(top_days)))
        rows = connection.execute(
            f"""
            SELECT a.publication_day, e.id, {label} AS label, COUNT(*) AS articles
            FROM events e JOIN memberships m ON m.event_id = e.id JOIN articles a ON a.id = m.article_id
            WHERE e.topic_id = :topic AND a.publication_day IN ({placeholders})
              AND (:outlet IS NULL OR a.publisher_id = :outlet)
            GROUP BY a.publication_day, e.id ORDER BY articles DESC, e.id
            """,
            parameters,
        ).fetchall()
        for day in top_days:
            peaks.append({
                "day": day,
                "total": series[0]["totals"][day],
                "events": [row for row in rows if row["publication_day"] == day][:2],
            })
    return {
        "events": events,
        "publishers": publishers,
        "total": sum(event["articles"] for event in events),
        "series": series,
        "peaks": peaks,
    }


def collection_methods(connection):
    methods = connection.execute(
        """
        SELECT dataset, method,
               MIN(CASE WHEN status != 'failed' THEN window_start END) AS first_window,
               MAX(CASE WHEN status != 'failed' THEN window_end END) AS last_window,
               MAX(CASE WHEN status = 'success' AND processed_at IS NOT NULL THEN finished_at END) AS last_success
        FROM acquisition_runs GROUP BY dataset, method ORDER BY MAX(finished_at) DESC
        """
    ).fetchall()
    return [dict(row) | {"method": json.loads(row["method"])} for row in methods]


def recent_runs(connection):
    rows = connection.execute("SELECT * FROM acquisition_runs ORDER BY id DESC LIMIT 15").fetchall()
    return [dict(row) | {"scopes": json.loads(row["scopes"]), "method": json.loads(row["method"])} for row in rows]

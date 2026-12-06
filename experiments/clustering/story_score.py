"""Score the same article IDs and the pages the dashboard would actually display."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import timedelta
import sqlite3

from observatory import reports
from observatory.models import days_between
from .metrics import clustering_metrics


def partition_score(gold, predicted):
    if not gold:
        return None
    cells = Counter((group, predicted[unit]) for unit, group in gold.items())
    best_gold, best_predicted = Counter(), Counter()
    for (group, cluster), size in cells.items():
        best_gold[group] = max(best_gold[group], size)
        best_predicted[cluster] = max(best_predicted[cluster], size)
    size = len(gold)
    fragmented, mixed = size - sum(best_gold.values()), size - sum(best_predicted.values())
    return {
        **clustering_metrics(gold, predicted),
        "fragmented_units": fragmented, "fragmentation": fragmented / size,
        "mixed_units": mixed, "mixing": mixed / size,
    }


def snapshot_metrics(reference, article_topics, visible):
    gold = {i: reference.topics[i] for i in visible if i in reference.topics}
    events = defaultdict(Counter)
    for identifier in sorted(gold):
        event = reference.events.get(identifier)
        if event in reference.event_topics:
            events[event][article_topics[identifier]] += 1
    gold_events = {event: reference.event_topics[event] for event in events}
    event_projection = {
        event: min(votes, key=lambda topic: (-votes[topic], topic)) for event, votes in events.items()
    }
    return {
        "article_topics": partition_score(gold, article_topics),
        "event_topics": partition_score(gold_events, event_projection),
    }


def primary_bins(end):
    start = end - timedelta(days=reports.PRIMARY_TOPIC_WINDOW_DAYS - 1)
    return list(days_between(start, end))


def gold_stories(articles, visible, reference, bins):
    start, end = bins[0].isoformat(), bins[-1].isoformat()
    stories = defaultdict(set)
    for identifier in visible:
        if identifier in reference.topics and start <= articles[identifier].publication_day <= end:
            stories[reference.topics[identifier]].add(identifier)
    return dict(sorted(stories.items(), key=lambda item: (-len(item[1]), item[0]))[:reports.TOPICS_PER_PAGE])


def _coverage(articles, identifiers):
    counts, outlets = Counter(), defaultdict(set)
    for identifier in identifiers:
        article = articles[identifier]
        counts[article.publication_day] += 1
        outlets[article.publication_day].add(article.publisher_id)
    return counts, {day: len(publishers) for day, publishers in outlets.items()}


def _leaders(counts):
    highest = max(counts.values(), default=0)
    return sorted(key for key, count in counts.items() if count == highest)


def dashboard_score(articles, event_for, topic_for, titles, gold, reference, bins):
    # Load the snapshot's real predicted memberships into the schema needed by
    # the dashboard reports, including coverage with no gold label.
    start, end = bins[0], bins[-1]
    window = {i for i in topic_for if start.isoformat() <= articles[i].publication_day <= end.isoformat()}
    pages = defaultdict(set)
    for identifier in window:
        pages[topic_for[identifier]].add(identifier)
    predicted_rank = {
        topic: rank for rank, topic in enumerate(sorted(pages, key=lambda t: (-len(pages[t]), t)), 1)
    }
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE articles (id INTEGER PRIMARY KEY, publication_day TEXT, publisher_id TEXT);
            CREATE TABLE publishers (id TEXT PRIMARY KEY, name TEXT, domain TEXT);
            CREATE TABLE memberships (article_id INTEGER PRIMARY KEY, version INTEGER, event_id INTEGER);
            CREATE INDEX by_event ON memberships(event_id);
            CREATE TABLE events (id INTEGER PRIMARY KEY, topic_id INTEGER, label TEXT);
            CREATE INDEX by_topic ON events(topic_id);
            CREATE TABLE topics (id INTEGER PRIMARY KEY, label TEXT);
        """)
        db.executemany("INSERT INTO articles VALUES (?, ?, ?)", (
            (i, articles[i].publication_day, articles[i].publisher_id) for i in sorted(window)
        ))
        publishers = {articles[i].publisher_id: articles[i].publisher_name for i in sorted(window)}
        db.executemany("INSERT INTO publishers VALUES (?, ?, ?)", (
            (identifier, name, identifier) for identifier, name in publishers.items()
        ))
        db.executemany("INSERT INTO memberships VALUES (?, 1, ?)", ((i, event_for[i]) for i in sorted(window)))
        event_openers = {}
        for identifier in event_for:
            event_openers.setdefault(event_for[identifier], identifier)
        db.executemany("INSERT INTO events VALUES (?, ?, ?)", (
            (event, topic_for[i], articles[i].title) for event, i in event_openers.items()
        ))
        db.executemany("INSERT INTO topics VALUES (?, ?)", ((topic, titles[topic].text) for topic in pages))
        leading = reports.ranked_topics(db, 1, start, end, None)
        top_list = {row["id"] for row in leading}
        results = []
        for gold_rank, (story, expected) in enumerate(gold.items(), 1):
            overlap = Counter(topic_for[i] for i in expected)
            page = min(overlap, key=lambda topic: (-overlap[topic], topic))
            actual = pages[page]
            details = reports.topic_detail(db, {"id": page, "label": titles[page].text}, start, end, None)
            assert details["total"] == len(actual)
            expected_counts, expected_outlets = _coverage(articles, expected)
            _, actual_outlets = _coverage(articles, actual)
            actual_counts = details["series"][0]["totals"]
            bin_errors = []
            for value in bins:
                day = value.isoformat()
                bin_errors.append({
                    "day": day, "gold_articles": expected_counts[day], "page_articles": actual_counts.get(day, 0),
                    "article_error": actual_counts.get(day, 0) - expected_counts[day],
                    "gold_outlets": expected_outlets.get(day, 0), "page_outlets": actual_outlets.get(day, 0),
                    "outlet_error": actual_outlets.get(day, 0) - expected_outlets.get(day, 0),
                })
            gold_peaks = _leaders(expected_counts)
            actual_peaks = _leaders(actual_counts)
            gold_peak, actual_peak = gold_peaks[0], details["peaks"][0]["day"]
            expected_events = Counter(
                reference.events[i] for i in expected
                if articles[i].publication_day == gold_peak and i in reference.events
            )
            gold_contributors = _leaders(expected_events)
            peak = next((entry for entry in details["peaks"] if entry["day"] == gold_peak), None)
            shown = []
            for entry in peak["events"] if peak else ():
                contributors = Counter(
                    reference.events[i] for i in actual
                    if i in reference.events and articles[i].publication_day == gold_peak
                    and event_for[i] == entry["id"]
                )
                leaders = _leaders(contributors)
                identifiable = (
                    len(leaders) == 1 and leaders[0] in gold_contributors
                    and contributors[leaders[0]] * 2 > entry["articles"]
                    and reference.events.get(event_openers[entry["id"]]) == leaders[0]
                )
                shown.append({"id": entry["id"], "headline": entry["label"], "articles": entry["articles"],
                              "identifies_gold_contributor": identifiable})
            extras = actual - expected
            results.append({
                "gold_topic": story, "gold_rank": gold_rank, "page_topic": page, "page_rank": predicted_rank[page],
                "page_title": titles[page].text, "title_method": titles[page].method,
                "top_list_visible": page in top_list, "timeline_visible": predicted_rank[page] <= 5,
                "gold_articles": len(expected), "matched_articles": len(actual & expected),
                "page_articles": len(actual), "missing_articles": len(expected - actual),
                "extra_articles": len(extras), "unrelated_articles": sum(i in reference.topics for i in extras),
                "unjudged_extra_articles": sum(i not in reference.topics for i in extras),
                "bins": bin_errors,
                "article_absolute_bin_error": sum(abs(item["article_error"]) for item in bin_errors),
                "outlet_absolute_bin_error": sum(abs(item["outlet_error"]) for item in bin_errors),
                "gold_peak": gold_peak, "page_peak": actual_peak, "gold_peak_ties": gold_peaks,
                "page_peak_ties": actual_peaks, "peak_bin_correct": actual_peak == gold_peak,
                "gold_peak_contributors": gold_contributors, "page_events_shown_at_gold_peak": shown,
                "peak_contributor_identifiable": (
                    any(item["identifies_gold_contributor"] for item in shown) if gold_contributors else None
                ),
            })
    return results

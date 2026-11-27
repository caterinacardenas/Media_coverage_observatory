"""Replay the production event matcher against cached vectors."""

from datetime import UTC, datetime, timedelta
from itertools import groupby
from time import perf_counter

from observatory.clustering import Cluster, _best_match, title_terms
from observatory.models import parse_timestamp, utc_text


def replay_events(articles, vectors, settings, cross_score=None, cross_threshold=None):
    """Replay articles already ordered by publication time and ID."""
    gap = timedelta(hours=settings.event_gap_hours)
    span = timedelta(days=settings.event_span_days)
    assignments, clusters, by_language = {}, {}, {}
    representatives = {}
    cycle_times = []

    def cycle(article):
        return int(parse_timestamp(article.published_at).timestamp()) // 1800

    for at_bucket, group in groupby(articles, key=cycle):
        started = perf_counter()
        for article in group:
            candidates = by_language.setdefault(article.language, {})
            vector = vectors[article.id]
            at = parse_timestamp(article.published_at)
            cluster, score = _best_match(
                candidates.values(), vector,
                utc_text(at - gap), utc_text(at + gap), settings.event_threshold,
                (utc_text(at - span), utc_text(at + span)),
                title=article.title,
                min_shared_terms=settings.event_min_shared_terms if cross_score is None else 0,
                semantic_override=settings.event_semantic_override,
            )
            if cluster is not None and cross_score is not None and score < settings.event_semantic_override:
                shared = len(title_terms(article.title) & title_terms(cluster.label))
                if shared < settings.event_min_shared_terms or (
                    cross_score(article, representatives[cluster.id]) <= cross_threshold
                ):
                    cluster = None
            if cluster is None:
                identifier = len(clusters) + 1
                cluster = Cluster(
                    identifier, article.title, article.published_at, article.published_at,
                    vector, vector.copy(), vector,
                )
                candidates[identifier] = clusters[identifier] = cluster
                representatives[identifier] = article
            else:
                cluster.add(vector, article.published_at)
            assignments[article.id] = cluster.id
        cycle_times.append((at_bucket * 1800 + 1800, perf_counter() - started))
    return assignments, clusters, cycle_times


def replay_topics(events, settings, titles):
    by_language, topics, assignments, cycles = {}, {}, {}, []

    def cycle(event):
        return event.first // 1800

    for at, group in groupby(sorted(events.values(), key=lambda node: (node.first, node.id)), key=cycle):
        started = perf_counter()
        for event in group:
            candidates = by_language.setdefault(event.language, {})
            first = utc_text_from_epoch(event.first)
            last = utc_text_from_epoch(event.last)
            topic, _ = _best_match(
                candidates.values(), event.center,
                utc_text_from_epoch(event.first - 28 * 86400),
                utc_text_from_epoch(event.first + 28 * 86400),
                settings["threshold"], title=titles[event.representative],
                min_shared_terms=settings["terms"], semantic_override=settings["paraphrase"],
            )
            if topic is None:
                identifier = len(topics) + 1
                topic = Cluster(
                    identifier, titles[event.representative], first, last,
                    event.center, event.center.copy(), event.center,
                )
                candidates[identifier] = topics[identifier] = topic
            else:
                topic.add(event.center, first)
                topic.last_at = max(topic.last_at, last)
            assignments[event.id] = topic.id
        cycles.append((at * 1800 + 1800, perf_counter() - started))
    return assignments, cycles


def utc_text_from_epoch(seconds):
    return utc_text(datetime.fromtimestamp(seconds, UTC))

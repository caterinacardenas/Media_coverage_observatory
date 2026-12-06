"""Replay the production event matcher against cached vectors."""

from datetime import UTC, datetime, timedelta
from itertools import groupby
from time import perf_counter

import numpy as np

from observatory.clustering import Cluster, _best_match, _rank_matches, title_terms
from observatory.models import parse_timestamp, utc_text


class ClusterIndex:
    """Reuse centroid and publication-bound arrays across matcher invocations."""

    def __init__(self, vector):
        self.centroids = np.empty((256, len(vector)), dtype=vector.dtype)
        self.windows = np.empty((256, 2), dtype=np.float64)
        self.positions = {}
        self.clusters = []

    def store(self, cluster):
        position = self.positions.get(cluster.id)
        if position is None:
            position = len(self.clusters)
            if position == len(self.centroids):
                self.centroids = self._grow(self.centroids)
                self.windows = self._grow(self.windows)
            self.positions[cluster.id] = position
            self.clusters.append(cluster)
        self.centroids[position] = cluster.centroid
        self.windows[position] = (
            parse_timestamp(cluster.first_at).timestamp(), parse_timestamp(cluster.last_at).timestamp(),
        )

    @staticmethod
    def _grow(buffer):
        size = len(buffer)
        new = np.empty((2 * size, *buffer.shape[1:]), dtype=buffer.dtype)
        new[:size] = buffer
        return new

    def match(self, vector, at, gap, threshold, *, span=None, title="", terms=0, override=1.0):
        end = len(self.clusters)
        first, last = self.windows[:end].T
        eligible = (last >= (at - gap).timestamp()) & (first <= (at + gap).timestamp())
        if span is not None:
            eligible &= (first >= (at - span).timestamp()) & (last <= (at + span).timestamp())
        if not eligible.any():
            return None, 1.0
        scores = np.einsum("ij,j->i", self.centroids[:end], vector)
        positions = np.flatnonzero(eligible & (scores >= threshold))
        return _rank_matches(
            [self.clusters[position] for position in positions], scores[positions],
            vector, threshold, title, terms, override,
        )


class EventReplay:
    """Incremental form of the worker matcher, in caller-supplied article order."""

    def __init__(self, settings, cross_score=None, cross_threshold=None):
        self.settings = settings
        self.gap = timedelta(hours=settings.event_gap_hours)
        self.span = timedelta(days=settings.event_span_days)
        self.cross_score = cross_score
        self.cross_threshold = cross_threshold
        self.assignments, self.clusters, self.by_language = {}, {}, {}
        self.representatives = {}

    def add(self, article, vector):
        settings = self.settings
        candidates = self.by_language.get(article.language)
        if candidates is None:
            candidates = self.by_language[article.language] = ClusterIndex(vector)
        at = parse_timestamp(article.published_at)
        cluster, score = candidates.match(
            vector, at, self.gap, settings.event_threshold, span=self.span, title=article.title,
            terms=settings.event_min_shared_terms if self.cross_score is None else 0,
            override=settings.event_semantic_override,
        )
        if cluster is not None and self.cross_score is not None and score < settings.event_semantic_override:
            shared = len(title_terms(article.title) & title_terms(cluster.label))
            if shared < settings.event_min_shared_terms or (
                self.cross_score(article, self.representatives[cluster.id]) <= self.cross_threshold
            ):
                cluster = None
        if cluster is None:
            identifier = len(self.clusters) + 1
            cluster = Cluster(
                identifier, article.title, article.published_at, article.published_at,
                vector, vector.copy(), vector,
            )
            self.clusters[identifier] = cluster
            self.representatives[identifier] = article
        else:
            cluster.add(vector, article.published_at)
        candidates.store(cluster)
        self.assignments[article.id] = cluster.id
        return cluster.id


def replay_events(articles, vectors, settings, cross_score=None, cross_threshold=None):
    """Replay articles already ordered by publication time and ID."""
    replay = EventReplay(settings, cross_score, cross_threshold)
    cycle_times = []

    def cycle(article):
        return int(parse_timestamp(article.published_at).timestamp()) // 1800

    for at_bucket, group in groupby(articles, key=cycle):
        started = perf_counter()
        for article in group:
            replay.add(article, vectors[article.id])
        cycle_times.append((at_bucket * 1800 + 1800, perf_counter() - started))
    return replay.assignments, replay.clusters, cycle_times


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

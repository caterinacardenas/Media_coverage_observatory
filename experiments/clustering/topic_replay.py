"""Compare topic assignment rules on a common chronological stream of fixed events."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from heapq import heappop, heappush

import numpy as np

from observatory.clustering import Cluster, _best_match, title_terms
from observatory.models import parse_timestamp, utc_text


NEIGHBORS = 10
RETRY_DELAY = timedelta(hours=24)


@dataclass(frozen=True)
class TopicMatch:
    neighbor_min: float
    semantic_override: float
    centroid_min: float


MATCH_GRID = (
    TopicMatch(0.74, 0.84, 0.74),
    TopicMatch(0.76, 0.86, 0.76),
    TopicMatch(0.78, 0.88, 0.76),
    TopicMatch(0.80, 0.90, 0.78),
)


@dataclass
class TopicTrial:
    rule: TopicMatch | None = None
    retry: bool = False
    topics: dict = field(default_factory=lambda: defaultdict(dict))
    assignments: dict = field(default_factory=dict)
    sizes: Counter = field(default_factory=Counter)
    attempts: int = 0
    moves: int = 0

    def match(self, event, language, nearby, terms, rare_limit, *, excluded=None):
        topics = self.topics[language]
        for neighbor, similarity in nearby:
            if similarity < self.rule.neighbor_min:
                break
            topic_id = self.assignments[neighbor.id]
            if topic_id == excluded:
                continue
            topic = topics[topic_id]
            if np.dot(topic.centroid, event.centroid) < self.rule.centroid_min:
                continue
            if similarity >= self.rule.semantic_override:
                return topic
            shared = terms[event.id] & terms[neighbor.id]
            if len(shared) >= 2 and any(terms.frequency[word] <= rare_limit for word in shared):
                return topic
        return None

    def attach(self, event, language, topic):
        if topic is None:
            vector = event.centroid
            topic = self.topics[language][event.id] = Cluster(
                event.id, event.label, event.first_at, event.last_at, vector, vector.copy(), vector,
            )
        else:
            topic.add(event.centroid, event.last_at)
            topic.first_at = min(topic.first_at, event.first_at)
        self.assignments[event.id] = topic.id
        self.sizes[topic.id] += 1


class EventTerms:
    """Count title terms once per observed event."""

    def __init__(self):
        self.words = defaultdict(set)
        self.frequency = Counter()

    def __getitem__(self, event):
        return self.words[event]

    def add(self, event, title):
        added = title_terms(title) - self[event]
        self[event].update(added)
        self.frequency.update(added)


class TopicReplay:
    def __init__(self, event_ids, settings, trials):
        self.event_ids = event_ids
        self.settings = settings
        self.trials = trials
        self.gap = timedelta(days=settings.topic_gap_days)
        self.events = defaultdict(dict)
        self.event_languages = {}
        self.terms = EventTerms()
        self.deadlines = []
        self.pending = set()

    def nearby(self, event, language, lower):
        candidates = [
            other for other in self.events[language].values()
            if other.id != event.id and other.last_at >= lower
        ]
        if not candidates:
            return []
        centroids = np.stack([other.centroid for other in candidates])
        scores = np.einsum("ij,j->i", centroids, event.centroid)
        indices = np.argsort(-scores, kind="stable")[:NEIGHBORS]
        return [(candidates[index], float(scores[index])) for index in indices]

    def retry(self, event_id, at):
        self.pending.remove(event_id)
        trials = [
            trial for trial in self.trials
            if trial.retry and trial.sizes[trial.assignments[event_id]] == 1
        ]
        if not trials:
            return
        language = self.event_languages[event_id]
        event = self.events[language][event_id]
        nearby = self.nearby(event, language, utc_text(at - self.gap))
        rare_limit = max(3, len(self.event_languages) // 100)
        for trial in trials:
            trial.attempts += 1
            source = trial.assignments[event_id]
            destination = trial.match(event, language, nearby, self.terms, rare_limit, excluded=source)
            if destination is not None:
                del trial.topics[language][source]
                del trial.sizes[source]
                trial.attach(event, language, destination)
                trial.moves += 1

    def flush(self, at):
        while self.deadlines and self.deadlines[0][0] <= at:
            deadline, event_id = heappop(self.deadlines)
            if event_id in self.pending:
                self.retry(event_id, deadline)

    def add(self, article, vector):
        at = parse_timestamp(article.published_at)
        self.flush(at)
        event_id = self.event_ids[article.id]
        language = article.language
        events = self.events[language]
        self.terms.add(event_id, article.title)
        if event_id in events:
            event = events[event_id]
            old_center = event.centroid
            event.add(vector, article.published_at)
            for trial in self.trials:
                topic = trial.topics[language][trial.assignments[event_id]]
                topic.add(event.centroid - old_center, article.published_at)
            if event_id in self.pending:
                self.retry(event_id, at)
            return

        event = Cluster(
            event_id, article.title, article.published_at, article.published_at,
            vector, vector.copy(), vector,
        )
        lower = utc_text(at - self.gap)
        nearby = self.nearby(event, language, lower)
        rare_limit = max(3, len(self.event_languages) // 100)
        for trial in self.trials:
            if trial.rule is None:
                topic, _ = _best_match(
                    trial.topics[language].values(), vector, lower, utc_text(at + self.gap),
                    self.settings.topic_threshold, title=article.title,
                    min_shared_terms=self.settings.topic_min_shared_terms,
                    semantic_override=self.settings.topic_semantic_override,
                )
            else:
                topic = trial.match(event, language, nearby, self.terms, rare_limit)
            trial.attach(event, language, topic)
        if any(trial.retry and trial.sizes[trial.assignments[event_id]] == 1 for trial in self.trials):
            self.pending.add(event_id)
            heappush(self.deadlines, (at + RETRY_DELAY, event_id))
        events[event_id] = event
        self.event_languages[event_id] = language

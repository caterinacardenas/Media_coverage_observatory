"""Chronological event-to-story replay with an auditable evidence gate."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import heapq

import numpy as np

from observatory.clustering import Cluster, _best_match
from observatory.models import parse_timestamp, utc_text
from observatory.story_evidence import conflicts, links
from .replay import ClusterIndex
from bisect import bisect_left

from .story_anchors import AnchorIndex, distinct, episode_conflict, specific


@dataclass
class Development:
    id: int
    language: str
    seen: datetime
    cluster: Cluster
    evidence: dict = field(default_factory=dict)
    articles: list = field(default_factory=list)
    anchors: Counter = field(default_factory=Counter)
    matchups: set = field(default_factory=set)
    scores: set = field(default_factory=set)

    @property
    def publication_time(self):
        return parse_timestamp(self.cluster.first_at)

    def add_evidence(self, facts):
        new = []
        for fact in facts:
            key = fact.key, fact.role
            if key not in self.evidence:
                self.evidence[key] = fact
                new.append(fact)
        return new


@dataclass
class Story:
    cluster: Cluster
    events: set


def create_story(event):
    cluster = event.cluster
    return Story(Cluster(
        event.id, cluster.label, cluster.first_at, cluster.last_at,
        cluster.centroid, cluster.centroid, cluster.centroid, opening_event_id=event.id,
    ), {event.id})


class LiveTopics:
    """The worker's first article, topic centroid, and opening-event anchor."""

    name = "live"

    def __init__(self, settings):
        self.settings = settings
        self.gap = timedelta(days=settings.topic_gap_days)
        self.topics = defaultdict(dict)
        self.assignments = {}
        self.indexes = {}

    def apply(self, event, article, vector, old_center, earlier):
        topics = self.topics[event.language]
        index = self.indexes.get(event.language)
        if index is None:
            index = self.indexes[event.language] = ClusterIndex(vector)
        if old_center is not None:
            story = topics[self.assignments[event.id]]
            story.cluster.add(event.cluster.centroid - old_center, article.published_at)
            if story.cluster.opening_event_id == event.id:
                story.cluster.anchor = event.cluster.centroid
            index.store(story.cluster)
            return []
        at = parse_timestamp(article.published_at)
        lower, upper = utc_text(at - self.gap), utc_text(at + self.gap)
        settings = self.settings
        match_settings = dict(
            title=article.title, min_shared_terms=settings.topic_min_shared_terms,
            semantic_override=settings.topic_semantic_override,
        )
        cluster, score = index.match(
            vector, at, self.gap, settings.topic_threshold, title=article.title,
            terms=settings.topic_min_shared_terms, override=settings.topic_semantic_override,
        )
        selected = cluster.id if cluster is not None else event.id
        expected = earlier(event.id, self.assignments)
        outcomes = []
        for identifier in sorted(expected):
            target = topics.get(identifier)
            if target is None or target.cluster.last_at < lower or target.cluster.first_at > upper:
                outcome = "outside_eligible_history"
            elif identifier == selected:
                outcome = "attached"
            else:
                viable, _ = _best_match(
                    [target.cluster], vector, lower, upper, settings.topic_threshold, **match_settings,
                )
                outcome = "lower_rank" if viable is not None else "similarity_or_title_gate"
            outcomes.append({"topic": identifier, "retrieved": outcome != "outside_eligible_history",
                             "outcome": outcome})
        if cluster is None:
            topics[event.id] = create_story(event)
        else:
            cluster.add(vector, article.published_at)
            topics[selected].events.add(event.id)
        self.assignments[event.id] = selected
        index.store(topics[selected].cluster)
        return [{"event": event.id, "topic": selected, "reason": "live_match" if cluster else "standalone",
                 "status": "attached" if cluster else "standalone", "score": score if cluster else None,
                 "correct_earlier_topics": outcomes}]


class RecentEvents:
    """A contiguous, growing vector matrix with publication and language filters."""

    def __init__(self, dimensions):
        self.centroids = np.empty((256, dimensions), dtype=np.float32)
        self.windows = np.empty((256, 2), dtype=np.float64)
        self.language_ids = np.empty(256, dtype=np.int32)
        self.events = []
        self.positions = {}
        self.languages = {}

    def update(self, event):
        position = self.positions.get(event.id)
        if position is None:
            position = len(self.events)
            if position == len(self.centroids):
                self.centroids = self._grow(self.centroids)
                self.windows = self._grow(self.windows)
                self.language_ids = self._grow(self.language_ids)
            self.events.append(event)
            self.positions[event.id] = position
            self.language_ids[position] = self.languages.setdefault(event.language, len(self.languages))
        self.centroids[position] = event.cluster.centroid
        self.windows[position] = (
            parse_timestamp(event.cluster.first_at).timestamp(), parse_timestamp(event.cluster.last_at).timestamp(),
        )

    @staticmethod
    def _grow(buffer):
        size = len(buffer)
        enlarged = np.empty((2 * size, *buffer.shape[1:]), dtype=buffer.dtype)
        enlarged[:size] = buffer
        return enlarged

    def nearest(self, event, lower, upper, top, minimum):
        # Event IDs are assigned in first-seen order and also break score ties.
        end = self.positions[event.id]
        if not end:
            return []
        eligible = (
            (self.language_ids[:end] == self.language_ids[end])
            & (self.windows[:end, 1] >= lower) & (self.windows[:end, 0] <= upper)
        )
        if not eligible.any():
            return []
        scores = np.einsum("ij,j->i", self.centroids[:end], self.centroids[end])
        indices = np.flatnonzero(eligible & (scores >= minimum))
        if len(indices) > top:
            candidate_scores = scores[indices]
            limit = np.partition(candidate_scores, len(indices) - top)[-top]
            higher = indices[candidate_scores > limit]
            ties = indices[candidate_scores == limit][:top - len(higher)]
            indices = np.concatenate((higher, ties))
        positions = sorted(indices, key=lambda position: (-scores[position], position))
        return [(self.events[position], float(scores[position])) for position in positions]


class EvidenceTopics:
    name = "evidence"

    def __init__(self, settings, dimensions, *, review_hours=48, neighbors=10, similarity=0.65,
                 distinct_topics=False):
        self.name = "evidence_expanded" if distinct_topics else "evidence"
        self.distinct_topics = distinct_topics
        self.review = timedelta(hours=review_hours)
        self.gap = timedelta(days=settings.topic_gap_days)
        self.neighbors = neighbors
        self.similarity = similarity
        self.recent = RecentEvents(dimensions)
        self.index = defaultdict(set)
        self.topics = defaultdict(dict)
        self.assignments = {}
        self.pending = {}
        self.deadlines = []
        self.watchers = defaultdict(set)
        self.watching = {}

    def _watch(self, event_id, candidates):
        for previous in self.watching.pop(event_id, ()):
            self.watchers[previous].discard(event_id)
        if candidates:
            self.watching[event_id] = set(candidates)
            for candidate in candidates:
                self.watchers[candidate].add(event_id)

    def advance(self, now):
        expired = []
        while self.deadlines and self.deadlines[0][0] < now:
            _, identifier = heapq.heappop(self.deadlines)
            if self.pending.pop(identifier, None) is not None:
                self._watch(identifier, ())
                event = self.recent.events[self.recent.positions[identifier]]
                story = self.topics[event.language][identifier]
                expired.append({
                    "event": identifier, "topic": identifier,
                    "status": "standalone" if len(story.events) == 1 else "confirmed",
                    "reason": "review_window_elapsed",
                })
        return expired

    def apply(self, event, new_facts, now, earlier):
        created = event.id not in self.assignments
        self.recent.update(event)
        for fact in new_facts:
            self.index[event.language, fact.key].add(event.id)
        if created:
            self.assignments[event.id] = event.id
            self.topics[event.language][event.id] = create_story(event)
        source = self.topics[event.language][self.assignments[event.id]]
        source.cluster.first_at = min(source.cluster.first_at, event.cluster.first_at)
        source.cluster.last_at = max(source.cluster.last_at, event.cluster.last_at)
        affected = set()
        new_anchors = self._observe_anchors(event, now)
        if new_anchors:
            affected.update(self.watchers[event.id])
        if new_facts:
            # Retry a provisional event when an earlier candidate supplies new evidence,
            # including an identifier that had never retrieved that candidate before.
            affected.update(self.watchers[event.id])
            for fact in new_facts:
                affected.update(self.index[event.language, fact.key] & self.pending.keys())
        if created or (event.id in self.pending and (new_facts or new_anchors)):
            affected.add(event.id)
        decisions = []
        for identifier in sorted(affected):
            if identifier != event.id and (identifier <= event.id or identifier not in self.pending):
                continue
            subject = self.recent.events[self.recent.positions[identifier]]
            decisions.append(self._decide(subject, now, earlier))
        return decisions

    def _observe_anchors(self, event, now):
        return False

    def _anchor_candidates(self, event, now):
        return set()

    def _anchor_support(self, event, topic, now):
        return None

    def _resolve(self, accepted, strength):
        return accepted

    def _shortlist(self, event, at, exact):
        limit = self.neighbors * (5 if self.distinct_topics else 1)
        ranked = self.recent.nearest(
            event, (at - self.gap).timestamp(), (at + self.gap).timestamp(), limit, self.similarity,
        )
        recent = {neighbor.id: score for neighbor, score in ranked[:self.neighbors]}
        expanded = set()
        if self.distinct_topics:
            represented = {self.assignments[identifier] for identifier in exact | recent.keys()}
            for neighbor, score in ranked[self.neighbors:]:
                topic = self.assignments[neighbor.id]
                if topic in represented:
                    continue
                represented.add(topic)
                recent[neighbor.id] = score
                expanded.add(neighbor.id)
                if len(expanded) == self.neighbors:
                    break
        return recent, expanded

    def _decide(self, event, now, earlier):
        topics = self.topics[event.language]
        at = event.publication_time
        lower, upper = utc_text(at - self.gap), utc_text(at + self.gap)
        evidence = tuple(event.evidence.values())
        exact = set()
        for fact in evidence:
            exact.update(self.index[event.language, fact.key])
        exact = {identifier for identifier in exact if identifier < event.id}
        recent, expanded = self._shortlist(event, at, exact)
        anchored = self._anchor_candidates(event, now)
        retrieved = exact | recent.keys() | anchored
        source = topics[event.id]
        source_evidence = [
            fact for member in sorted(source.events)
            for fact in self.recent.events[self.recent.positions[member]].evidence.values()
        ]
        candidate_topics = defaultdict(list)
        for identifier in sorted(retrieved):
            topic = self.assignments[identifier]
            cluster = topics[topic].cluster
            if cluster.last_at >= lower and cluster.first_at <= upper:
                candidate_topics[topic].append(identifier)
        accepted, records, strength = [], [], {}
        for topic, identifiers in candidate_topics.items():
            facts = [
                (member, fact) for member in sorted(topics[topic].events)
                for fact in self.recent.events[self.recent.positions[member]].evidence.values()
            ]
            support = next(
                ((fact, prior) for fact in evidence for member, prior in facts
                 if member < event.id and links(fact, prior)), None,
            )
            conflict = next(
                ((fact, prior) for fact in source_evidence for _, prior in facts if conflicts(fact, prior)), None,
            )
            anchor = None if support or conflict else self._anchor_support(event, topic, now)
            if conflict:
                verdict, pair = "conflicting_identifiers", conflict
            elif support:
                verdict, pair = "supported", support
                accepted.append(topic)
                strength[topic] = (1, 0.0)
            elif anchor:
                verdict, pair = "anchor_supported", None
                accepted.append(topic)
                strength[topic] = (0, anchor["score"])
            else:
                verdict, pair = "no_action_link", None
            records.append({
                "topic": topic, "via": sorted(
                    ({"identifier"} if exact.intersection(identifiers) else set()) |
                    ({"recent_event"} if (recent.keys() - expanded).intersection(identifiers) else set()) |
                    ({"recent_event_expansion"} if expanded.intersection(identifiers) else set()) |
                    ({"anchor"} if anchored.intersection(identifiers) else set())
                ),
                "events": identifiers, "similarity": max((recent[i] for i in identifiers if i in recent), default=None),
                "outcome": verdict, "evidence": [asdict(fact) for fact in pair] if pair else [],
                **({"anchor": anchor} if anchor else {}),
            })
        accepted = self._resolve(accepted, strength)
        expected = earlier(event.id, self.assignments)
        selected, moved = event.id, []
        if len(accepted) == 1:
            selected = accepted[0]
            target = topics[selected]
            moved = sorted(source.events)
            target.events.update(source.events)
            target.cluster.first_at = min(target.cluster.first_at, source.cluster.first_at)
            target.cluster.last_at = max(target.cluster.last_at, source.cluster.last_at)
            del topics[event.id]
            for member in moved:
                self.assignments[member] = selected
            self.pending.pop(event.id, None)
            self._watch(event.id, ())
            record = next(record for record in records if record["topic"] == selected)
            if record["outcome"] == "anchor_supported":
                reason = "shared_anchor"
            else:
                reason = "concrete_continuation" if record["evidence"][0]["kind"] == "ruling" else "shared_identifier"
            status = "attached"
        else:
            if event.id not in self.pending:
                deadline = event.seen + self.review
                self.pending[event.id] = deadline
                heapq.heappush(self.deadlines, (deadline, event.id))
            self._watch(event.id, retrieved)
            status = "pending"
            if accepted:
                reason = "ambiguous_supported_topics"
            elif any(record["outcome"] == "conflicting_identifiers" for record in records):
                reason = "conflicting_identifiers"
            else:
                reason = "insufficient_action_evidence" if records else "no_eligible_candidate"
        by_topic = {record["topic"]: record for record in records}
        outcomes = []
        for topic in sorted(expected):
            record = by_topic.get(topic)
            outcome = record["outcome"] if record else "not_retrieved"
            if topic == selected:
                outcome = "attached"
            elif record and record["outcome"] in {"supported", "anchor_supported"}:
                outcome = "left_pending"
            outcomes.append({"topic": topic, "retrieved": record is not None, "outcome": outcome})
        return {
            "event": event.id, "topic": selected, "status": status, "reason": reason,
            "moved_events": moved, "candidates": records,
            "evidence": [asdict(fact) for fact in evidence], "correct_earlier_topics": outcomes,
        }


class AnchorTopics(EvidenceTopics):
    """Strict evidence plus a narrow name-anchor link.

    A provisional event can also join a topic that shares at least ``anchor_min``
    distinct names which are rare in the trailing topic window, when one of the
    topic's events is semantically close and recent. Identifier conflicts still veto.
    """

    def __init__(self, settings, dimensions, *, anchor_min=2, anchor_df=25, anchor_cos=0.75,
                 anchor_days=7, anchor_specific=True, anchor_share=None, anchor_episodes=False, **options):
        super().__init__(settings, dimensions, **options)
        self.name = "evidence_anchor"
        self.anchor_min, self.anchor_df, self.anchor_cos = anchor_min, anchor_df, anchor_cos
        self.anchor_window = timedelta(days=anchor_days)
        self.anchor_specific = anchor_specific
        self.anchor_share, self.anchor_episodes = anchor_share, anchor_episodes
        self.event_times = []
        self.anchor_index = AnchorIndex()
        self.anchor_sets = {}

    @staticmethod
    def _event_anchors(event):
        floor = max(1, 0.3 * len(event.articles))
        return {anchor for anchor, count in event.anchors.items() if count >= floor}

    def _limit(self, now):
        if self.anchor_share is None:
            return self.anchor_df
        # Rarity relative to how many events the sample produced in the topic window.
        recent = len(self.event_times) - bisect_left(self.event_times, (now - self.gap).timestamp())
        return max(1, int(self.anchor_share * recent))

    def _rare(self, anchors, now):
        limit = self._limit(now)
        return {a for a in anchors if self.anchor_index.frequency(a, now, self.gap) <= limit}

    def _observe_anchors(self, event, now):
        if event.id not in self.anchor_sets:
            self.event_times.append(now.timestamp())
        current = self._event_anchors(event)
        new = current - self.anchor_sets.get(event.id, set())
        self.anchor_sets[event.id] = current
        for anchor in sorted(new):
            self.anchor_index.add(anchor, event.id, now)
        return bool(new)

    def _anchor_candidates(self, event, now):
        found = set()
        for anchor in self._rare(self.anchor_sets.get(event.id, ()), now):
            found.update(i for i in self.anchor_index.recent_events(anchor, now, self.anchor_window) if i < event.id)
        return found

    def _anchor_support(self, event, topic, now):
        story = self.topics[event.language][topic]
        at = event.publication_time
        if story.cluster.last_at < utc_text(at - self.anchor_window):
            return None
        members = [m for m in sorted(story.events) if m < event.id]
        recent = self.recent
        own = recent.centroids[recent.positions[event.id]]
        mine = self._rare(self.anchor_sets.get(event.id, set()), now)
        best = None
        # Compare with one earlier event at a time, so names do not accumulate
        # across a growing topic and chain unrelated developments together.
        for member in members:
            similarity = float(recent.centroids[recent.positions[member]] @ own)
            if similarity < self.anchor_cos:
                continue
            shared = distinct(mine & self.anchor_sets.get(member, set()))
            if len(shared) < self.anchor_min:
                continue
            if self.anchor_specific and not any(specific(a) for a in shared):
                continue
            prior = recent.events[recent.positions[member]]
            if self.anchor_episodes and episode_conflict(
                (event.matchups, event.scores), (prior.matchups, prior.scores),
            ):
                continue
            score = len(shared) + similarity
            if best is None or score > best["score"]:
                best = {"anchors": sorted(shared), "event": member, "similarity": similarity, "score": score}
        return best

    def _resolve(self, accepted, strength):
        identified = [topic for topic in accepted if strength[topic][0]]
        if identified or len(accepted) < 2:
            return identified or accepted
        ranked = sorted(accepted, key=lambda topic: -strength[topic][1])
        return ranked[:1] if strength[ranked[0]][1] > strength[ranked[1]][1] else accepted


class NearTopics(AnchorTopics):
    """Anchor rule plus a near-merge link, for replay only.

    ``near`` maps a new event to an earlier event that the article matcher would
    have merged it into at a looser threshold. The two events stay separate, but
    the new one may join that event's topic. Identifier conflicts still veto and
    an identifier link still wins.
    """

    def __init__(self, settings, dimensions, **options):
        super().__init__(settings, dimensions, **options)
        self.name = "evidence_near"
        self.near = {}

    def _anchor_candidates(self, event, now):
        found = super()._anchor_candidates(event, now)
        if event.id in self.near:
            found.add(self.near[event.id])
        return found

    def _anchor_support(self, event, topic, now):
        target = self.near.get(event.id)
        if target is not None and self.assignments.get(target) == topic:
            recent = self.recent
            similarity = float(recent.centroids[recent.positions[target]] @ recent.centroids[recent.positions[event.id]])
            return {"anchors": [], "near_event": target, "similarity": similarity, "score": 100 + similarity}
        return super()._anchor_support(event, topic, now)

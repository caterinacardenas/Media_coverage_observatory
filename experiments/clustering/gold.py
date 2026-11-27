"""Project the v13 reference to disjoint scoring days and unambiguous units."""

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass

from .dataset import readonly_uri, source_paths
from .metrics import clustering_metrics, curated_pairs


@dataclass
class Gold:
    events: dict
    article_topics: dict
    event_topics: dict
    event_members: dict
    pairs: dict
    boundary_articles: int

    def event_metrics(self, predictions):
        return {
            **clustering_metrics(self.events, predictions),
            "annotated_pairwise": curated_pairs(self.pairs["event"], predictions),
        }

    def project_topics(self, predicted_article):
        # Give each gold event one vote. The same predicted topic may receive
        # votes from multiple gold events after a merge.
        predicted_event = {}
        for event, members in self.event_members.items():
            votes = Counter(predicted_article[identifier] for identifier in members)
            predicted_event[event] = min(votes, key=lambda topic: (-votes[topic], topic))
        return predicted_event

    def topic_metrics(self, events, topics):
        predicted_article = {identifier: topics[event] for identifier, event in events.items()}
        predicted_event = self.project_topics(predicted_article)
        return {
            **clustering_metrics(self.event_topics, predicted_event),
            "article_topics": clustering_metrics(self.article_topics, predicted_article),
            "annotated_pairwise": curated_pairs(self.pairs["topic"], predicted_article),
        }


def load_gold(article_ids, boundary, split):
    snapshot, gold_path = source_paths()
    with closing(sqlite3.connect(readonly_uri(snapshot), uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS gold", (readonly_uri(gold_path),))
        crossing = {identifier for identifier, in db.execute("""
            WITH crossing AS (
                SELECT m.event_id FROM gold.event_memberships m JOIN articles a ON a.id = m.article_id
                GROUP BY m.event_id
                HAVING MIN(a.publication_day) <= ? AND MAX(a.publication_day) > ?
            )
            SELECT DISTINCT m.article_id FROM gold.event_memberships m JOIN crossing c USING (event_id)
        """, (boundary, boundary))}
        comparison = "<=" if split == "calibration" else ">"
        rows = db.execute(f"""
            SELECT g.article_id, g.event_id, g.topic_id
            FROM gold.assignments g JOIN articles a ON a.id = g.article_id
            WHERE g.status IN ('reviewed_event', 'reviewed_topic') AND a.publication_day {comparison} ?
            ORDER BY g.article_id, g.event_id
        """, (boundary,))
        event_labels, topic_labels, topic_by_event = defaultdict(set), defaultdict(set), {}
        eligible = set(article_ids) - crossing
        for identifier, event, topic in rows:
            if identifier not in eligible:
                continue
            if event is not None:
                event_labels[identifier].add(event)
                if topic is not None:
                    topic_by_event[event] = topic
            if topic is not None:
                topic_labels[identifier].add(topic)
        events = {i: next(iter(labels)) for i, labels in event_labels.items() if len(labels) == 1}
        topics = {i: next(iter(labels)) for i, labels in topic_labels.items() if len(labels) == 1}
        members = defaultdict(list)
        for identifier, event in events.items():
            if event in topic_by_event:
                members[event].append(identifier)
        pairs = {"event": [], "topic": []}
        for level, left, right, target in db.execute("""
            SELECT level, left_article_id, right_article_id, target FROM gold.scoring_pairs
            ORDER BY level, left_article_id, right_article_id
        """):
            if left in eligible and right in eligible:
                pairs[level].append((left, right, target))
        return Gold(
            events, topics, {event: topic_by_event[event] for event in members},
            dict(members), pairs, len(crossing & set(article_ids)),
        )

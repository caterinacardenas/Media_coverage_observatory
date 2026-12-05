"""Assegnazione incrementale a storie con la shortlist e i fatti del replay."""

import json
from collections import defaultdict
from dataclasses import asdict
from datetime import timedelta
from types import SimpleNamespace

import numpy as np

from .clustering import normalized, read_vector, vector_bytes
from .models import parse_timestamp, stable_json, utc_text
from .story_evidence import Evidence, conflicts, extract_evidence, links


NEIGHBORS = 10
MIN_SIMILARITY = 0.65
REVIEW = timedelta(hours=48)


def index_article(connection, article):
    inserted = connection.execute(
        "INSERT INTO story_evidence_articles VALUES (?) ON CONFLICT DO NOTHING", (article["id"],),
    ).rowcount
    if not inserted:
        return
    facts = extract_evidence(SimpleNamespace(**{
        key: article[key] for key in ("id", "language", "publication_day", "title", "description")
    }))
    connection.executemany(
        "INSERT INTO story_article_facts VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
        ((fact.article_id, stable_json(fact.key), fact.role, stable_json(asdict(fact))) for fact in facts),
    )


def index_history(connection, version):
    # La cache segue l'articolo. I join alle membership usano sempre la versione
    # corrente e i fatti spariscono anche quando la pulizia riusa un ID.
    rows = connection.execute("""
        SELECT a.id, a.language, a.publication_day, a.title, a.description
        FROM memberships m JOIN articles a ON a.id = m.article_id
        WHERE m.version = ?
          AND NOT EXISTS (SELECT 1 FROM story_evidence_articles s WHERE s.article_id = a.id)
    """, (version,))
    for article in rows:
        index_article(connection, article)


def _decode(text):
    fact = json.loads(text)
    fact["scope"] = tuple(fact["scope"])
    fact["value"] = tuple(fact["value"])
    return Evidence(**fact)


class TopicEvidence:
    def __init__(self, connection, version, gap):
        self.db = connection
        self.version = version
        self.gap = gap

    def observe(self, event_id, article, now, *, created):
        index_article(self.db, article)
        affected = {event_id} if created else set()
        if created:
            self.db.execute(
                "INSERT INTO story_topic_reviews VALUES (?, ?)", (event_id, utc_text(now + REVIEW)),
            )
        elif keys := self._new_keys(event_id, article["id"]):
            pending = self.db.execute("""
                SELECT r.event_id
                FROM story_topic_reviews r JOIN events e ON e.id = r.event_id
                WHERE e.version = ? AND e.id >= ? AND r.expires_at >= ? AND (
                    e.id = ? OR EXISTS (
                        SELECT 1 FROM story_topic_watches w
                        WHERE w.event_id = e.id AND w.prior_event_id = ?
                    ) OR EXISTS (
                        SELECT 1 FROM memberships m JOIN story_article_facts f ON f.article_id = m.article_id
                        WHERE m.event_id = e.id AND f.fact_key IN (SELECT value FROM json_each(?))
                    )
                )
            """, (self.version, event_id, utc_text(now), event_id, event_id, stable_json(keys)))
            affected.update(row["event_id"] for row in pending)
        moves = []
        for subject in sorted(affected):
            move = self._decide(subject, now)
            if move:
                moves.append(move)
        return moves

    def _new_keys(self, event_id, article_id):
        return [r[0] for r in self.db.execute("""
            SELECT DISTINCT f.fact_key FROM story_article_facts f
            WHERE f.article_id = ? AND NOT EXISTS (
                SELECT 1 FROM memberships m JOIN story_article_facts old ON old.article_id = m.article_id
                WHERE m.event_id = ? AND m.article_id <> f.article_id
                  AND old.fact_key = f.fact_key AND old.role = f.role
            )
        """, (article_id, event_id))]

    def _topic_facts(self, topic):
        rows = self.db.execute("""
            SELECT e.id, f.evidence FROM events e
            JOIN memberships m ON m.event_id = e.id
            JOIN story_article_facts f ON f.article_id = m.article_id
            WHERE e.topic_id = ? ORDER BY e.id, m.article_id
        """, (topic,))
        seen = set()
        facts = []
        for identifier, serialized in rows:
            fact = _decode(serialized)
            key = identifier, fact.key, fact.role
            if key not in seen:
                facts.append((identifier, fact))
                seen.add(key)
        return facts

    def _shortlist(self, event, evidence, lower, upper):
        args = (self.version, event["language"], event["id"])
        exact = {
            identifier: topic for identifier, topic in self.db.execute("""
                SELECT DISTINCT e.id, e.topic_id FROM story_article_facts f
                JOIN memberships m ON m.article_id = f.article_id AND m.version = ?
                JOIN events e ON e.id = m.event_id
                WHERE e.language = ? AND e.id < ?
                  AND f.fact_key IN (SELECT value FROM json_each(?))
            """, (*args, stable_json(sorted({stable_json(fact.key) for fact in evidence}))))
        } if evidence else {}
        rows = self.db.execute("""
            SELECT id, topic_id, vector_sum FROM events
            WHERE version = ? AND language = ? AND id < ? AND last_at >= ? AND first_at <= ?
            ORDER BY id
        """, (*args, lower, upper)).fetchall()
        recent = {}
        if rows:
            vectors = np.stack([read_vector(row["vector_sum"]) for row in rows])
            vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
            scores = np.einsum("ij,j->i", vectors, normalized(read_vector(event["vector_sum"])))
            eligible = np.flatnonzero(scores >= MIN_SIMILARITY)
            ranked = sorted(eligible, key=lambda i: (-scores[i], rows[i]["id"]))
            for index in ranked[:NEIGHBORS]:
                row = rows[index]
                recent[row["id"]] = row["topic_id"], min(1.0, float(scores[index]))
        return exact, recent

    def _decide(self, event_id, now):
        event = self.db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        source = self.db.execute("SELECT * FROM topics WHERE id = ?", (event["topic_id"],)).fetchone()
        # Soltanto l'evento di apertura di un topic provvisorio può spostarlo.
        if self.db.execute("SELECT MIN(id) FROM events WHERE topic_id = ?", (source["id"],)).fetchone()[0] != event_id:
            self.db.execute("DELETE FROM story_topic_reviews WHERE event_id = ?", (event_id,))
            return None
        published = parse_timestamp(event["first_at"])
        lower, upper = utc_text(published - self.gap), utc_text(published + self.gap)
        source_facts = self._topic_facts(source["id"])
        evidence = [fact for member, fact in source_facts if member == event_id]
        exact, recent = self._shortlist(event, evidence, lower, upper)
        candidates = defaultdict(list)
        for identifier in sorted(exact.keys() | recent.keys()):
            topic = exact[identifier] if identifier in exact else recent[identifier][0]
            if topic != source["id"]:
                candidates[topic].append(identifier)
        accepted, records = [], []
        for topic, identifiers in candidates.items():
            target = self.db.execute("SELECT * FROM topics WHERE id = ?", (topic,)).fetchone()
            if target["last_at"] < lower or target["first_at"] > upper:
                continue
            facts = self._topic_facts(topic)
            conflict = next(((f, g) for _, f in source_facts for _, g in facts if conflicts(f, g)), ())
            support = next(((f, g) for f in evidence for member, g in facts if member < event_id and links(f, g)), ())
            similarity = max((recent[i][1] for i in identifiers if i in recent), default=None)
            outcome, pair = "no_action_link", ()
            if conflict:
                outcome, pair = "conflicting_identifiers", conflict
            elif support:
                outcome, pair = "supported", support
                accepted.append((target, similarity, pair))
            records.append({
                "topic": topic, "events": identifiers, "similarity": similarity, "outcome": outcome,
                "via": [name for name, ids in (("identifier", exact), ("recent_event", recent))
                        if any(i in ids for i in identifiers)],
                "evidence": [asdict(fact) for fact in pair],
            })

        move = None
        if len(accepted) == 1:
            target, similarity, pair = accepted[0]
            reason = "concrete_continuation" if pair[0].kind == "ruling" else "shared_identifier"
            move = self._move(source, target, event_id, similarity if similarity is not None else 1.0)
            self.db.execute("DELETE FROM story_topic_reviews WHERE event_id = ?", (event_id,))
        else:
            if accepted:
                reason = "ambiguous_supported_topics"
            elif any(record["outcome"] == "conflicting_identifiers" for record in records):
                reason = "conflicting_identifiers"
            else:
                reason = "insufficient_action_evidence" if records else "no_eligible_candidate"
            self.db.execute("DELETE FROM story_topic_watches WHERE event_id = ?", (event_id,))
            self.db.executemany(
                "INSERT INTO story_topic_watches VALUES (?, ?)",
                ((event_id, prior) for prior in sorted(exact.keys() | recent.keys())),
            )
        self.db.execute("""
            INSERT INTO story_topic_decisions VALUES (?, ?, ?, ?)
            ON CONFLICT(event_id) DO UPDATE SET decided_at = excluded.decided_at,
                reason = excluded.reason, evidence = excluded.evidence
        """, (event_id, utc_text(now), reason, stable_json(records)))
        return move

    def _move(self, source, target, event_id, score):
        members = tuple(row[0] for row in self.db.execute(
            "SELECT id FROM events WHERE topic_id = ?", (source["id"],),
        ))
        self.db.execute("UPDATE events SET topic_id = ? WHERE topic_id = ?", (target["id"], source["id"]))
        self.db.execute("UPDATE events SET topic_score = ? WHERE id = ?", (score, event_id))
        self.db.execute("""
            UPDATE topics SET first_at = ?, last_at = ?, vector_sum = ? WHERE id = ?
        """, (min(source["first_at"], target["first_at"]), max(source["last_at"], target["last_at"]),
              vector_bytes(read_vector(source["vector_sum"]) + read_vector(target["vector_sum"])), target["id"]))
        self.db.execute("DELETE FROM topics WHERE id = ?", (source["id"],))
        return source["id"], target["id"], members

"""Assegnazione incrementale a storie con la shortlist e i fatti del replay."""

import json
from collections import defaultdict
from dataclasses import asdict
from datetime import timedelta
from types import SimpleNamespace

import numpy as np

from .clustering import normalized, read_vector, vector_bytes
from .models import parse_timestamp, stable_json, utc_text
from .story_anchors import NameLexicon, distinct, specific
from .story_evidence import Evidence, conflicts, extract_evidence, links


NEIGHBORS = 10
MIN_SIMILARITY = 0.65
REVIEW = timedelta(hours=48)
# Regola ad ancore, calibrata nel replay v364 (quality/06).
ANCHOR_RARITY = 10
ANCHOR_SIMILARITY = 0.80
ANCHOR_WINDOW = timedelta(days=7)
ANCHOR_SHARE = 0.3
ANCHOR_MINIMUM = 2
# Regola near: collegamento al topic dell'evento in cui il matcher avrebbe messo
# l'articolo di apertura con soglia 0.85 (replay v364, LIVE_METRICS_V0364.md).
NEAR_THRESHOLD = 0.85
NEAR_OVERRIDE = 0.90
# Solo eventi attivi nelle ultime 24 ore: limita le catene fra episodi diversi
# della stessa squadra o persona (replay v364, REGISTRO_ESPERIMENTI.md, 7 dicembre).
NEAR_GAP = timedelta(hours=24)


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
        affected.update(self._also_affected(event_id, article, now, created))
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

    def _also_affected(self, event_id, article, now, created):
        return ()

    def _anchor_candidates(self, event, lower):
        return {}

    def _anchor_support(self, event, topic):
        return None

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
        anchored = self._anchor_candidates(event, lower)
        candidates = defaultdict(list)
        for identifier in sorted(exact.keys() | recent.keys() | anchored.keys()):
            topic = exact.get(identifier) or anchored.get(identifier) or recent[identifier][0]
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
            anchor = None if conflict or support else self._anchor_support(event, topic)
            outcome, pair = "no_action_link", ()
            if conflict:
                outcome, pair = "conflicting_identifiers", conflict
            elif support:
                outcome, pair = "supported", support
                accepted.append((target, similarity, pair, None))
            elif anchor:
                outcome = "anchor_supported"
                accepted.append((target, anchor["similarity"], (), anchor))
            records.append({
                "topic": topic, "events": identifiers, "similarity": similarity, "outcome": outcome,
                "via": [name for name, ids in (
                    ("identifier", exact), ("recent_event", recent), ("anchor", anchored),
                ) if any(i in ids for i in identifiers)],
                "evidence": [asdict(fact) for fact in pair],
                **({"anchor": anchor} if anchor else {}),
            })
        # Un identificatore esplicito prevale sulle ancore. Fra più topic con sole
        # ancore resta quello con il punteggio più alto, se non è a pari merito.
        identified = [item for item in accepted if item[3] is None]
        if identified:
            accepted = identified
        elif len(accepted) > 1:
            accepted.sort(key=lambda item: -item[3]["score"])
            if accepted[0][3]["score"] > accepted[1][3]["score"]:
                accepted = accepted[:1]

        move = None
        if len(accepted) == 1:
            target, similarity, pair, anchor = accepted[0]
            if anchor:
                reason = "near_merge" if "near_event" in anchor else "shared_anchor"
            else:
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
                ((event_id, prior) for prior in sorted(exact.keys() | recent.keys() | anchored.keys())),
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


def load_lexicon(connection):
    lexicon = NameLexicon()
    for word, capitalized, total in connection.execute("SELECT word, capitalized, total FROM story_name_counts"):
        lexicon.capitalized[word], lexicon.total[word] = capitalized, total
    return lexicon


def index_anchors(connection, article, lexicon):
    inserted = connection.execute(
        "INSERT INTO story_anchor_articles VALUES (?) ON CONFLICT DO NOTHING", (article["id"],),
    ).rowcount
    if not inserted:
        return
    item = SimpleNamespace(**{key: article[key] for key in ("id", "language", "title", "description")})
    # Prima aggiorniamo le statistiche dei nomi, poi leggiamo le ancore: come nel replay.
    counts = defaultdict(lambda: [0, 0])
    for word, capitalized in lexicon.observations(item):
        counts[word][0] += capitalized
        counts[word][1] += 1
    for word, (capitalized, total) in counts.items():
        lexicon.capitalized[word] += capitalized
        lexicon.total[word] += total
    connection.executemany("""
        INSERT INTO story_name_counts VALUES (?, ?, ?)
        ON CONFLICT(word) DO UPDATE SET capitalized = capitalized + excluded.capitalized,
            total = total + excluded.total
    """, ((word, capitalized, total) for word, (capitalized, total) in counts.items()))
    connection.executemany(
        "INSERT INTO story_article_anchors VALUES (?, ?) ON CONFLICT DO NOTHING",
        ((article["id"], anchor) for anchor in sorted(lexicon.anchors(item))),
    )


def index_anchor_history(connection, version, lexicon):
    rows = connection.execute("""
        SELECT a.id, a.language, a.title, a.description
        FROM memberships m JOIN articles a ON a.id = m.article_id
        WHERE m.version = ?
          AND NOT EXISTS (SELECT 1 FROM story_anchor_articles s WHERE s.article_id = a.id)
        ORDER BY a.published_at, a.id
    """, (version,)).fetchall()
    for article in rows:
        index_anchors(connection, article, lexicon)
    return len(rows)


class TopicAnchors(TopicEvidence):
    """Evidenza stretta più l'aggancio tramite nomi rari condivisi con un evento vicino."""

    def __init__(self, connection, version, gap, lexicon):
        super().__init__(connection, version, gap)
        self.lexicon = lexicon
        self._carriers = {}

    def observe(self, event_id, article, now, *, created):
        self._carriers = {}
        before = None if created else self._event_anchors(event_id, exclude=article["id"])
        index_anchors(self.db, article, self.lexicon)
        self._grew = not created and bool(self._event_anchors(event_id) - before)
        return super().observe(event_id, article, now, created=created)

    def _also_affected(self, event_id, article, now, created):
        if not self._grew:
            return ()
        return [row[0] for row in self.db.execute("""
            SELECT r.event_id FROM story_topic_reviews r JOIN events e ON e.id = r.event_id
            WHERE e.version = ? AND e.id >= ? AND r.expires_at >= ? AND (
                e.id = ? OR EXISTS (
                    SELECT 1 FROM story_topic_watches w WHERE w.event_id = e.id AND w.prior_event_id = ?
                )
            )
        """, (self.version, event_id, utc_text(now), event_id, event_id))]

    def _event_anchors(self, event_id, exclude=None):
        rows = self.db.execute("""
            SELECT a.anchor, COUNT(*) FROM memberships m
            JOIN story_article_anchors a ON a.article_id = m.article_id
            WHERE m.event_id = ? AND m.version = ? AND m.article_id IS NOT ?
            GROUP BY a.anchor
        """, (event_id, self.version, exclude)).fetchall()
        size = self.db.execute(
            "SELECT COUNT(*) FROM memberships WHERE event_id = ? AND version = ? AND article_id IS NOT ?",
            (event_id, self.version, exclude),
        ).fetchone()[0]
        floor = max(1, ANCHOR_SHARE * size)
        return {anchor for anchor, count in rows if count >= floor}

    def _carriers_of(self, anchor, language, lower):
        """Eventi recenti il cui insieme di ancore contiene il nome, fino a RARITY + 1."""
        key = anchor, language, lower
        if key not in self._carriers:
            self._carriers[key] = self.db.execute("""
                SELECT m.event_id, e.last_at FROM story_article_anchors a
                JOIN memberships m ON m.article_id = a.article_id AND m.version = ?
                JOIN events e ON e.id = m.event_id
                WHERE a.anchor = ? AND e.language = ? AND e.last_at >= ?
                GROUP BY m.event_id
                HAVING COUNT(*) >= MAX(1, ? * (
                    SELECT COUNT(*) FROM memberships s WHERE s.event_id = m.event_id AND s.version = ?
                ))
                LIMIT ?
            """, (self.version, anchor, language, lower, ANCHOR_SHARE, self.version,
                  ANCHOR_RARITY + 1)).fetchall()
        return self._carriers[key]

    def _rare(self, event, lower):
        found = {}
        for anchor in self._event_anchors(event["id"]):
            carriers = self._carriers_of(anchor, event["language"], lower)
            if len(carriers) <= ANCHOR_RARITY:
                found[anchor] = carriers
        return found

    def _anchor_candidates(self, event, lower):
        recent = utc_text(parse_timestamp(event["first_at"]) - ANCHOR_WINDOW)
        identifiers = {
            identifier for carriers in self._rare(event, lower).values()
            for identifier, last_at in carriers if identifier < event["id"] and last_at >= recent
        }
        if not identifiers:
            return {}
        return dict(self.db.execute(
            "SELECT id, topic_id FROM events WHERE id IN (SELECT value FROM json_each(?))",
            (stable_json(sorted(identifiers)),),
        ).fetchall())

    def _anchor_support(self, event, topic):
        published = parse_timestamp(event["first_at"])
        target = self.db.execute("SELECT last_at FROM topics WHERE id = ?", (topic,)).fetchone()
        if target is None or target["last_at"] < utc_text(published - ANCHOR_WINDOW):
            return None
        mine = set(self._rare(event, utc_text(published - self.gap)))
        if len(mine) < ANCHOR_MINIMUM:
            return None
        own = normalized(read_vector(event["vector_sum"]))
        best = None
        # Confrontiamo un evento alla volta: i nomi non si accumulano lungo il topic.
        for member in self.db.execute(
            "SELECT id, vector_sum FROM events WHERE topic_id = ? AND id < ? ORDER BY id", (topic, event["id"]),
        ):
            similarity = float(normalized(read_vector(member["vector_sum"])) @ own)
            if similarity < ANCHOR_SIMILARITY:
                continue
            shared = distinct(mine & self._event_anchors(member["id"]))
            if len(shared) < ANCHOR_MINIMUM or not any(specific(anchor) for anchor in shared):
                continue
            score = len(shared) + similarity
            if best is None or score > best["score"]:
                best = {"anchors": sorted(shared), "event": member["id"],
                        "similarity": min(1.0, similarity), "score": score}
        return best


class TopicNear(TopicAnchors):
    """Regola ad ancore più il collegamento all'evento che una soglia più larga avrebbe unito.

    I due eventi restano distinti; il nuovo può entrare nel topic dell'altro. Un
    identificatore in conflitto mantiene il veto e un link esplicito prevale.
    """

    near_threshold = NEAR_THRESHOLD
    near_override = NEAR_OVERRIDE
    near_gap = NEAR_GAP

    def record_near(self, event_id, near_event_id):
        self.db.execute("INSERT OR REPLACE INTO story_near_links VALUES (?, ?)", (event_id, near_event_id))

    def _near(self, event):
        return self.db.execute("""
            SELECT n.near_event_id AS id, e.topic_id, e.vector_sum FROM story_near_links n
            JOIN events e ON e.id = n.near_event_id WHERE n.event_id = ?
        """, (event["id"],)).fetchone()

    def _anchor_candidates(self, event, lower):
        found = super()._anchor_candidates(event, lower)
        near = self._near(event)
        if near is not None:
            found[near["id"]] = near["topic_id"]
        return found

    def _anchor_support(self, event, topic):
        near = self._near(event)
        if near is not None and near["topic_id"] == topic:
            similarity = float(normalized(read_vector(near["vector_sum"])) @ normalized(read_vector(event["vector_sum"])))
            return {"anchors": [], "near_event": near["id"], "similarity": min(1.0, similarity),
                    "score": 100 + similarity}
        return super()._anchor_support(event, topic)

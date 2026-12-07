"""Rebuild the event -> topic step for the events created since a cut, with the near rule.

Articles, events and memberships do not change. Every event created at or after the
cut gets back a topic of its own; topics older than the cut lose the later events
that had joined them. The worker's TopicNear decision then runs again for each event
in creation order, after the near link is computed again with the current window.
Events are read in their final state: centroids and facts of all their articles.
"""

from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import timedelta
import json

import numpy as np

from .clustering import Cluster, _rank_matches, normalized, read_vector, vector_bytes
from .models import parse_timestamp, utc_text
from .topic_assignment import (
    MIN_SIMILARITY, NEAR_GAP, NEAR_OVERRIDE, NEAR_THRESHOLD, NEIGHBORS, TopicNear,
    index_anchor_history, index_history, load_lexicon,
)


class EventIndex:
    """Events of one version in memory: final centroids, windows and current topic."""

    def __init__(self, db, version):
        rows = db.execute("SELECT * FROM events WHERE version = ? ORDER BY id", (version,)).fetchall()
        self.clusters = [Cluster.from_row(row, is_event=True) for row in rows]
        self.ids = np.array([row["id"] for row in rows])
        self.position = {identifier: index for index, identifier in enumerate(self.ids.tolist())}
        self.language = np.array([row["language"] for row in rows])
        self.first = np.array([row["first_at"] for row in rows])
        self.last = np.array([row["last_at"] for row in rows])
        self.centroids = np.stack([cluster.centroid for cluster in self.clusters]).astype(np.float32)
        self.topic = np.array([row["topic_id"] for row in rows])
        self.published = defaultdict(list)
        for event, published in db.execute("""
            SELECT m.event_id, a.published_at FROM memberships m JOIN articles a ON a.id = m.article_id
            WHERE m.version = ? ORDER BY m.event_id, a.published_at
        """, (version,)):
            self.published[event].append(published)

    def active(self, event, lower, upper):
        times = self.published[event]
        index = bisect_left(times, lower)
        return index < len(times) and times[index] <= upper

    def move(self, events, topic):
        for event in events:
            self.topic[self.position[event]] = topic


class RebuildNear(TopicNear):
    """TopicNear with the event shortlist read from memory instead of SQL."""

    def __init__(self, db, version, gap, lexicon, index):
        super().__init__(db, version, gap, lexicon)
        self.index = index

    def _shortlist(self, event, evidence, lower, upper):
        exact, _ = super()._shortlist(event, evidence, "9999", "0000") if evidence else ({}, {})
        index = self.index
        mask = ((index.ids < event["id"]) & (index.language == event["language"])
                & (index.last >= lower) & (index.first <= upper))
        positions = np.flatnonzero(mask)
        recent = {}
        if len(positions):
            scores = index.centroids[positions] @ normalized(read_vector(event["vector_sum"])).astype(np.float32)
            eligible = np.flatnonzero(scores >= MIN_SIMILARITY)
            ranked = sorted(eligible, key=lambda i: (-scores[i], index.ids[positions[i]]))
            for i in ranked[:NEIGHBORS]:
                position = positions[i]
                recent[int(index.ids[position])] = int(index.topic[position]), min(1.0, float(scores[i]))
        return exact, recent


def opening_article(db, event, version):
    # Il worker elabora ogni ciclo in ordine di pubblicazione: apre l'evento il primo pubblicato.
    return db.execute("""
        SELECT a.id, a.title, a.published_at, x.vector FROM memberships m
        JOIN articles a ON a.id = m.article_id
        JOIN embeddings x ON x.article_id = a.id
        WHERE m.event_id = ? AND m.version = ? ORDER BY a.published_at, a.id LIMIT 1
    """, (event, version)).fetchone()


def near_event(db, index, event, version, settings, window=NEAR_GAP):
    """The earlier event the matcher would join at the near threshold, if any."""
    opening = opening_article(db, event["id"], version)
    if opening is None:
        return None
    when = parse_timestamp(opening["published_at"])
    gap = min(window, timedelta(hours=settings.event_gap_hours))
    span = timedelta(days=settings.event_span_days)
    lower, upper = utc_text(when - gap), utc_text(when + gap)
    mask = ((index.ids < event["id"]) & (index.language == event["language"])
            & (index.last >= lower) & (index.first <= upper)
            & (index.first >= utc_text(when - span)) & (index.last <= utc_text(when + span)))
    # Attivo nella finestra secondo gli articoli, non secondo il last_at finale.
    positions = [p for p in np.flatnonzero(mask) if index.active(int(index.ids[p]), lower, upper)]
    if not positions:
        return None
    vector = read_vector(opening["vector"])
    near, _ = _rank_matches(
        [index.clusters[p] for p in positions], index.centroids[positions] @ vector.astype(np.float32), vector,
        NEAR_THRESHOLD, opening["title"], settings.event_min_shared_terms, NEAR_OVERRIDE,
    )
    return near.id if near is not None else None


def _sizes(db, topics):
    sizes = Counter()
    for (count,) in db.execute(f"""
        SELECT COUNT(*) FROM events WHERE topic_id IN (SELECT value FROM json_each(?)) GROUP BY topic_id
    """, (json.dumps(sorted(topics)),)):
        sizes[count] += 1
    return sizes


def _largest(db, cut, limit=20):
    columns = {row[1] for row in db.execute("PRAGMA table_info(topics)")}
    title = "COALESCE(t.label_title, t.label)" if "label_title" in columns else "t.label"
    return [dict(row) for row in db.execute(f"""
        SELECT t.id AS topic, {title} AS title, COUNT(*) AS events
        FROM events e JOIN topics t ON t.id = e.topic_id
        WHERE e.topic_id IN (SELECT topic_id FROM events WHERE id >= ?)
        GROUP BY t.id ORDER BY events DESC, t.id LIMIT ?
    """, (cut, limit))]


def _refresh_topic(db, topic, events):
    # Ogni evento pesa uno nel topic, come nel worker.
    vector_sum = sum(normalized(read_vector(event["vector_sum"])) for event in events)
    db.execute("UPDATE topics SET first_at = ?, last_at = ?, vector_sum = ? WHERE id = ?", (
        min(event["first_at"] for event in events), max(event["last_at"] for event in events),
        vector_bytes(vector_sum), topic,
    ))


def _queue_labels(db, topics):
    columns = {row[1] for row in db.execute("PRAGMA table_info(topics)")}
    queue = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'pending_topic_labels'").fetchone()
    for topic in sorted(topics):
        if "label_article_id" in columns:
            # Un titolo preso da un articolo che non è più nel topic non vale.
            db.execute("""
                UPDATE topics SET label_title = NULL, label_article_id = NULL
                WHERE id = ? AND label_article_id IS NOT NULL AND label_article_id NOT IN (
                    SELECT m.article_id FROM memberships m JOIN events e ON e.id = m.event_id
                    WHERE e.topic_id = ?
                )
            """, (topic, topic))
        if queue:
            last = db.execute("""
                SELECT MAX(m.article_id) FROM memberships m JOIN events e ON e.id = m.event_id
                WHERE e.topic_id = ?
            """, (topic,)).fetchone()[0]
            db.execute("""
                INSERT INTO pending_topic_labels VALUES (?, ?)
                ON CONFLICT(group_id) DO UPDATE SET last_article_id = excluded.last_article_id
            """, (topic, last))


def rebuild(db, version, since, settings, now, *, progress=None, window=NEAR_GAP):
    cut = db.execute(
        "SELECT MIN(id) FROM events WHERE version = ? AND first_at >= ?", (version, since),
    ).fetchone()[0]
    if cut is None:
        return {"cut_event": None, "events": 0}
    before_topics = {row[0] for row in db.execute(
        "SELECT DISTINCT topic_id FROM events WHERE version = ? AND id >= ?", (version, cut))}
    report = {
        "cut_event": cut, "since": since,
        "reasons_before": dict(db.execute("""
            SELECT reason, COUNT(*) FROM story_topic_decisions WHERE event_id >= ? GROUP BY reason
        """, (cut,)).fetchall()),
        "sizes_before": _sizes(db, before_topics), "largest_before": _largest(db, cut),
    }
    pre_topics = {row[0]: row[1] for row in db.execute(
        "SELECT id, topic_id FROM events WHERE version = ? AND id < ?", (version, cut))}

    # 1. Ogni evento dal taglio torna da solo in un topic nuovo.
    later = db.execute("SELECT * FROM events WHERE version = ? AND id >= ? ORDER BY id", (version, cut)).fetchall()
    for event in later:
        topic = db.execute("""
            INSERT INTO topics (version, language, label, first_at, last_at, anchor, vector_sum)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (version, event["language"], event["label"], event["first_at"], event["last_at"],
              event["anchor"], vector_bytes(normalized(read_vector(event["vector_sum"]))))).lastrowid
        db.execute("UPDATE events SET topic_id = ?, topic_score = 1.0 WHERE id = ?", (topic, event["id"]))
    shrunk = set()
    for topic in before_topics:
        remaining = db.execute("SELECT * FROM events WHERE topic_id = ?", (topic,)).fetchall()
        if remaining:
            _refresh_topic(db, topic, remaining)
            shrunk.add(topic)
        else:
            db.execute("DELETE FROM topics WHERE id = ?", (topic,))
    for table in ("story_topic_watches", "story_near_links", "story_topic_decisions"):
        db.execute(f"DELETE FROM {table} WHERE event_id >= ?", (cut,))

    # 2. Decisioni in ordine di creazione, con il collegamento near ricalcolato.
    index_history(db, version)
    lexicon = load_lexicon(db)
    index_anchor_history(db, version, lexicon)
    index = EventIndex(db, version)
    rule = RebuildNear(db, version, timedelta(days=settings.topic_gap_days), lexicon, index)
    links = 0
    for count, event in enumerate(later, 1):
        near = near_event(db, index, event, version, settings, window)
        if near is not None:
            rule.record_near(event["id"], near)
            links += 1
        temporary = db.execute(
            "INSERT INTO story_topic_reviews VALUES (?, ?) ON CONFLICT DO NOTHING", (event["id"], utc_text(now)),
        ).rowcount
        move = rule._decide(event["id"], now)
        if temporary:
            db.execute("DELETE FROM story_topic_reviews WHERE event_id = ?", (event["id"],))
        if move:
            _, target, members = move
            index.move(members, target)
        if progress and count % 2000 == 0:
            progress(f"{count}/{len(later)} events")

    # 3. Etichette dei topic toccati e controlli.
    after_topics = {row[0] for row in db.execute(
        "SELECT DISTINCT topic_id FROM events WHERE version = ? AND id >= ?", (version, cut))}
    _queue_labels(db, after_topics | shrunk)
    changed = [event for event, topic in pre_topics.items()
               if db.execute("SELECT topic_id FROM events WHERE id = ?", (event,)).fetchone()[0] != topic]
    if changed:
        raise RuntimeError(f"{len(changed)} events before the cut changed topic, e.g. {changed[:5]}")
    undecided = db.execute("""
        SELECT COUNT(*) FROM events e WHERE e.version = ? AND e.id >= ?
          AND NOT EXISTS (SELECT 1 FROM story_topic_decisions d WHERE d.event_id = e.id)
    """, (version, cut)).fetchone()[0]
    if undecided:
        raise RuntimeError(f"{undecided} events after the cut have no decision")
    empty = db.execute("""
        SELECT COUNT(*) FROM topics t WHERE t.version = ?
          AND NOT EXISTS (SELECT 1 FROM events e WHERE e.topic_id = t.id)
    """, (version,)).fetchone()[0]
    if empty:
        raise RuntimeError(f"{empty} topics without events")
    report.update({
        "events": len(later), "near_links": links, "shrunk_topics": len(shrunk),
        "reasons_after": dict(db.execute("""
            SELECT reason, COUNT(*) FROM story_topic_decisions WHERE event_id >= ? GROUP BY reason
        """, (cut,)).fetchall()),
        "sizes_after": _sizes(db, after_topics), "largest_after": _largest(db, cut),
    })
    return report

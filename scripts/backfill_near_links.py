#!/usr/bin/env python3
"""Apply the near-merge event-to-topic link to events created before the rule went live.

For each recent event, in creation order, the opening article is matched again
against the earlier events with the near threshold. When a different earlier
event would have taken it, the link is recorded and the production decision of
TopicNear runs, with its identifier veto and precedence. Events and memberships
are never changed; only topic assignments move, as they do in the live worker.
Use --dry-run first: it rolls everything back and prints what would move.
"""

import argparse
from datetime import timedelta
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from observatory.archive import Archive, get_state  # noqa: E402
from observatory.clustering import Cluster, ClusteringSettings, _rank_matches, read_vector  # noqa: E402
from observatory.models import parse_timestamp, utc_now, utc_text  # noqa: E402
from observatory.topic_assignment import NEAR_GAP, NEAR_OVERRIDE, NEAR_THRESHOLD, TopicNear, load_lexicon  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--days", type=float, default=5)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    settings = ClusteringSettings.from_env()
    gap, span = timedelta(hours=settings.event_gap_hours), timedelta(days=settings.event_span_days)
    topic_gap = timedelta(days=settings.topic_gap_days)
    now = utc_now()
    since = utc_text(now - timedelta(days=args.days))
    archive = Archive(args.db)
    with archive.transaction(write=True) as db:
        version = get_state(db, "active_clustering")
        events = db.execute("""
            SELECT e.id, e.language, e.topic_id FROM events e
            WHERE e.version = ? AND e.first_at >= ?
              AND NOT EXISTS (SELECT 1 FROM story_near_links n WHERE n.event_id = e.id)
            ORDER BY e.id
        """, (version, since)).fetchall()
        # Tutti i candidati possibili, caricati una volta: centroidi attuali degli eventi.
        pool = [Cluster.from_row(row, is_event=True) for row in db.execute("""
            SELECT * FROM events WHERE version = ? AND last_at >= ? ORDER BY id
        """, (version, utc_text(now - timedelta(days=args.days) - gap - span)))]
        languages = {row["id"]: row["language"] for row in db.execute(
            "SELECT id, language FROM events WHERE version = ? AND last_at >= ?",
            (version, utc_text(now - timedelta(days=args.days) - gap - span)),
        )}
        ids = np.array([c.id for c in pool])
        language = np.array([languages[c.id] for c in pool])
        first = np.array([c.first_at for c in pool])
        last = np.array([c.last_at for c in pool])
        centroids = np.stack([c.centroid for c in pool])
        linked = []
        for event in events:
            opening = db.execute("""
                SELECT a.id, a.title, a.published_at, x.vector FROM memberships m
                JOIN articles a ON a.id = m.article_id
                JOIN embeddings x ON x.article_id = a.id
                WHERE m.event_id = ? AND m.version = ? ORDER BY a.id LIMIT 1
            """, (event["id"], version)).fetchone()
            if opening is None:
                continue
            when = parse_timestamp(opening["published_at"])
            near_gap = min(NEAR_GAP, gap)
            lower, upper = utc_text(when - near_gap), utc_text(when + near_gap)
            mask = ((ids < event["id"]) & (language == event["language"]) & (last >= lower) & (first <= upper)
                    & (first >= utc_text(when - span)) & (last <= utc_text(when + span)))
            positions = np.flatnonzero(mask)
            if not len(positions):
                continue
            vector = read_vector(opening["vector"])
            near, _ = _rank_matches(
                [pool[i] for i in positions], centroids[positions] @ vector, vector, NEAR_THRESHOLD,
                opening["title"], settings.event_min_shared_terms, NEAR_OVERRIDE,
            )
            if near is not None and near.topic_id != event["topic_id"]:
                linked.append((event["id"], near.id))

        rule = TopicNear(db, version, topic_gap, load_lexicon(db))
        moved, reasons = [], {}
        for event_id, near_id in linked:
            rule.record_near(event_id, near_id)
            temporary = db.execute(
                "INSERT INTO story_topic_reviews VALUES (?, ?) ON CONFLICT DO NOTHING", (event_id, utc_text(now)),
            ).rowcount
            move = rule._decide(event_id, now)
            if temporary:
                db.execute("DELETE FROM story_topic_reviews WHERE event_id = ?", (event_id,))
            if move:
                source, target, members = move
                moved.append(move)
                reason = db.execute("SELECT reason FROM story_topic_decisions WHERE event_id = ?",
                                    (event_id,)).fetchone()[0]
                reasons[reason] = reasons.get(reason, 0) + 1
                last = db.execute("""
                    SELECT MAX(m.article_id) FROM memberships m JOIN events e ON e.id = m.event_id
                    WHERE e.topic_id = ?
                """, (target,)).fetchone()[0]
                db.execute("""
                    INSERT INTO pending_topic_labels VALUES (?, ?)
                    ON CONFLICT(group_id) DO UPDATE SET last_article_id = excluded.last_article_id
                """, (target, last))
        print(f"version {version}, events since {since}: {len(events)}; near candidates in another topic: "
              f"{len(linked)}; topics merged: {len(moved)}; events moved: {sum(len(m[2]) for m in moved)}; "
              f"reasons: {reasons}")
        problems = db.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise SystemExit(f"Foreign key problems, rolling back: {problems[:5]}")
        if args.dry_run:
            db.rollback()
            print("dry run: rolled back")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Replay deterministico del pilot e metriche pairwise su annotazioni manuali."""

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from observatory.clustering import Cluster, ClusteringSettings, _best_match, normalized
from observatory.models import parse_timestamp, utc_text


BASELINE = ClusteringSettings(
    event_threshold=0.84,
    topic_threshold=0.72,
    event_min_shared_terms=0,
    topic_min_shared_terms=0,
    event_semantic_override=1.0,
    topic_semantic_override=1.0,
)


def variants():
    common = {
        "topic_threshold": 0.72,
        "event_gap_hours": 96,
        "event_span_days": 14,
        "topic_gap_days": 28,
        "event_min_shared_terms": 1,
        "topic_min_shared_terms": 1,
        "event_semantic_override": 0.90,
        "topic_semantic_override": 0.90,
    }
    return {
        "baseline": BASELINE,
        "selected": ClusteringSettings(
            event_threshold=0.835, **dict(common, topic_threshold=0.76)
        ),
        "lexical-084": ClusteringSettings(event_threshold=0.84, **common),
        "lexical-0835": ClusteringSettings(event_threshold=0.835, **common),
        "lexical-083": ClusteringSettings(event_threshold=0.83, **common),
        "lexical-082": ClusteringSettings(event_threshold=0.82, **common),
        "lexical-080": ClusteringSettings(event_threshold=0.80, **common),
        "lexical-topic-2": ClusteringSettings(
            event_threshold=0.83, **dict(common, topic_min_shared_terms=2)
        ),
        "lexical-topic-076": ClusteringSettings(event_threshold=0.82, **dict(common, topic_threshold=0.76)),
        "lexical-topic-080": ClusteringSettings(event_threshold=0.82, **dict(common, topic_threshold=0.80)),
    }


def load_articles(connection):
    model = connection.execute("SELECT id FROM embedding_models ORDER BY id LIMIT 1").fetchone()[0]
    excluded = {
        row[0] for row in connection.execute(
            "SELECT id FROM articles WHERE title = 'DPG Media Privacy Gate'"
        )
    }
    rows = connection.execute(
        """
        SELECT a.id, a.title, a.published_at, emb.vector
        FROM articles a JOIN embeddings emb ON emb.article_id = a.id AND emb.model = ?
        ORDER BY a.published_at, a.id
        """,
        (model,),
    )
    return [row for row in rows if row["id"] not in excluded]


def replay_events(rows, settings):
    clusters = {}
    assignments = {}
    gap = timedelta(hours=settings.event_gap_hours)
    span = timedelta(days=settings.event_span_days)
    for row in rows:
        vector = normalized(np.frombuffer(row["vector"], dtype="<f4"))
        when = parse_timestamp(row["published_at"])
        cluster, _ = _best_match(
            clusters.values(),
            vector,
            utc_text(when - gap),
            utc_text(when + gap),
            settings.event_threshold,
            (utc_text(when - span), utc_text(when + span)),
            title=row["title"],
            min_shared_terms=settings.event_min_shared_terms,
            semantic_override=settings.event_semantic_override,
        )
        if cluster is None:
            cluster_id = len(clusters) + 1
            cluster = Cluster(
                cluster_id, row["title"], row["published_at"], row["published_at"],
                vector.copy(), vector.copy(), vector.copy(),
            )
            clusters[cluster_id] = cluster
        else:
            cluster.add(vector, row["published_at"])
        assignments[row["id"]] = cluster.id
    return assignments, clusters


def load_fixed_events(connection, version):
    rows = connection.execute(
        """
        SELECT e.id, e.label, e.first_at, e.last_at, e.vector_sum
        FROM events e
        WHERE e.version = ?
          AND EXISTS (
              SELECT 1 FROM memberships m JOIN articles a ON a.id = m.article_id
              WHERE m.event_id = e.id AND m.version = e.version
                AND a.title != 'DPG Media Privacy Gate'
          )
        ORDER BY e.first_at, e.id
        """,
        (version,),
    )
    return list(rows)


def replay_topics(rows, settings):
    clusters = {}
    assignments = {}
    gap = timedelta(days=settings.topic_gap_days)
    for row in rows:
        vector = normalized(np.frombuffer(row["vector_sum"], dtype="<f4"))
        when = parse_timestamp(row["first_at"])
        cluster, _ = _best_match(
            clusters.values(),
            vector,
            utc_text(when - gap),
            utc_text(when + gap),
            settings.topic_threshold,
            title=row["label"],
            min_shared_terms=settings.topic_min_shared_terms,
            semantic_override=settings.topic_semantic_override,
        )
        if cluster is None:
            cluster_id = len(clusters) + 1
            cluster = Cluster(
                cluster_id, row["label"], row["first_at"], row["last_at"],
                vector.copy(), vector.copy(), vector.copy(),
            )
            clusters[cluster_id] = cluster
        else:
            cluster.vector_sum = cluster.vector_sum + vector
            cluster.centroid = normalized(cluster.vector_sum)
            cluster.first_at = min(cluster.first_at, row["first_at"])
            cluster.last_at = max(cluster.last_at, row["last_at"])
        assignments[row["id"]] = cluster.id
    return assignments, clusters


def metrics(annotations, assignments, split):
    selected = [
        item for item in annotations
        if (split == "all" or item["split"] == split) and item["label"] != "ambiguous"
    ]
    missing = sorted({
        identifier
        for item in selected
        for identifier in (item["left"], item["right"])
        if identifier not in assignments
    })
    if missing:
        raise ValueError(f"Annotation IDs absent from replay: {missing}")
    tp = fp = fn = tn = 0
    for item in selected:
        predicted_same = assignments[item["left"]] == assignments[item["right"]]
        if item["label"] == "same" and predicted_same:
            tp += 1
        elif item["label"] == "same":
            fn += 1
        elif predicted_same:
            fp += 1
        else:
            tn += 1
    ambiguous = [
        item for item in annotations
        if (split == "all" or item["split"] == split) and item["label"] == "ambiguous"
    ]
    return {
        "pairs": len(selected),
        "same_pairs": tp + fn,
        "different_pairs": fp + tn,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": tp / (tp + fp) if tp + fp else 1.0,
        "recall": tp / (tp + fn) if tp + fn else 1.0,
        "ambiguous_pairs_excluded": len(ambiguous),
        "ambiguous_predicted_same": sum(
            assignments[item["left"]] == assignments[item["right"]]
            for item in ambiguous
            if item["left"] in assignments and item["right"] in assignments
        ),
    }


def cluster_summary(assignments):
    sizes = Counter(assignments.values())
    return {
        "clusters": len(sizes),
        "singletons": sum(size == 1 for size in sizes.values()),
        "singleton_share": sum(size == 1 for size in sizes.values()) / len(sizes),
        "largest": max(sizes.values(), default=0),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument(
        "--annotations", type=Path, default=Path("quality/clustering_annotations.json")
    )
    parser.add_argument("--split", choices=("train", "holdout", "all"), default="train")
    parser.add_argument("--variant", action="append", help="Variant name; default: all")
    args = parser.parse_args()

    labels = json.loads(args.annotations.read_text(encoding="utf-8"))
    connection = sqlite3.connect(args.database)
    connection.row_factory = sqlite3.Row
    article_rows = load_articles(connection)
    fixed_events = load_fixed_events(connection, labels["corpus"]["baseline_version"])
    available = variants()
    selected = args.variant or list(available)
    unknown = sorted(set(selected) - set(available))
    if unknown:
        raise ValueError(f"Unknown variants: {unknown}")

    result = {
        "database": str(args.database),
        "split": args.split,
        "articles": len(article_rows),
        "fixed_events_for_topic_replay": len(fixed_events),
        "variants": {},
    }
    for name in selected:
        settings = available[name]
        event_assignments, _ = replay_events(article_rows, settings)
        topic_assignments, _ = replay_topics(fixed_events, settings)
        result["variants"][name] = {
            "settings": {
                "event_threshold": settings.event_threshold,
                "topic_threshold": settings.topic_threshold,
                "event_min_shared_terms": settings.event_min_shared_terms,
                "topic_min_shared_terms": settings.topic_min_shared_terms,
                "event_semantic_override": settings.event_semantic_override,
                "topic_semantic_override": settings.topic_semantic_override,
            },
            "events": {
                **metrics(labels["events"], event_assignments, args.split),
                **cluster_summary(event_assignments),
            },
            "topics_fixed_events": {
                **metrics(labels["topics"], topic_assignments, args.split),
                **cluster_summary(topic_assignments),
            },
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

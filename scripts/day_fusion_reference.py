#!/usr/bin/env python3
"""Score day fusion on a story-level reference of one day (the 8 December 2026 set).

The snapshot holds the articles of the preceding days with their vectors; the gold
groups the articles of the scored day into stories. Three readings of the scored day:
the live matcher alone, the matcher plus the day merge (the daily view in production)
and the matcher with earlier days fused at close plus the scored day fused at the end.
"""

import argparse
from collections import Counter
from datetime import timedelta
import json
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.clustering.day_fusion import DayFusion  # noqa: E402
from experiments.clustering.replay import EventReplay  # noqa: E402
from observatory.clustering import ClusteringSettings  # noqa: E402
from observatory.event_merges import day_groups  # noqa: E402
from scripts.live_metrics import score  # noqa: E402


def load(snapshot):
    db = sqlite3.connect(snapshot)
    articles = []
    for identifier, publisher, language, title, published_at, day, vector in db.execute(
        "SELECT id, publisher, language, title, published_at, publication_day, vector FROM articles "
        "ORDER BY published_at, id"
    ):
        vector = np.frombuffer(vector, "<f4").astype(np.float32)
        articles.append((SimpleNamespace(id=str(identifier), publisher_id=publisher, language=language, title=title,
                                         published_at=published_at, publication_day=day),
                         vector / np.linalg.norm(vector)))
    return articles


def replay(articles, settings, threshold=None, delay=timedelta(hours=6), max_days=3):
    events = EventReplay(settings)
    fusion = DayFusion(events, threshold, delay, max_days) if threshold is not None else None
    for article, vector in articles:
        if fusion is not None:
            fusion.close(article.published_at)
        event = events.add(article, vector)
        if fusion is not None:
            fusion.observe(article, vector, event)
    if fusion is not None:
        for day in sorted(fusion.rows):
            if day not in fusion.fused_days:
                fusion.fuse_day(day)
    return events.assignments, fusion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--day", default="2026-12-08")
    parser.add_argument("--threshold", type=float, default=0.88)
    parser.add_argument("--max-days", type=int, action="append",
                        help="Span limit of a fused event in local days; repeat to compare (default 3)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = ClusteringSettings.from_env()
    articles = load(args.snapshot)
    reference = json.loads(args.gold.read_text(encoding="utf-8"))
    excluded = set(reference["excluded"])
    units = [article.id for article, _ in articles if article.publication_day == args.day and article.id not in excluded]
    gold = {unit: reference["gold"].get(unit, "single:" + unit) for unit in units}

    plain, _ = replay(articles, settings)
    day_rows = [(plain[article.id], article.language, article.title, article.publisher_id, vector)
                for article, vector in articles if article.publication_day == args.day]
    merged = day_groups(day_rows, args.threshold)
    view = {unit: merged.get(plain[unit], (plain[unit],))[0] for unit in units}
    readings = {"matcher": {unit: plain[unit] for unit in units}, "day_merge_view": view}
    fusion_stats = {}
    for max_days in args.max_days or [3]:
        fused, fusion = replay(articles, settings, args.threshold, max_days=max_days)
        readings[f"day_fusion_max{max_days}"] = {unit: fusion.resolve(fused[unit]) for unit in units}
        fusion_stats[max_days] = fusion.stats
    results = {name: score(gold, predicted) for name, predicted in readings.items()}
    multi = Counter(gold.values())
    out = {"settings": {"threshold": args.threshold, "day": args.day, "units": len(units),
                        "gold_stories_of_two_or_more": sum(size > 1 for size in multi.values())},
           "results": results, "fusion_days": fusion_stats}
    args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for name, result in results.items():
        pairs, bcubed = result["pairwise"], result["bcubed"]
        print(f"{name:20s} pairs P {pairs['precision']:.3f} R {pairs['recall']:.3f} | "
              f"BCubed P {bcubed['precision']:.3f} R {bcubed['recall']:.3f} | groups {result['predicted_groups']}")


if __name__ == "__main__":
    main()

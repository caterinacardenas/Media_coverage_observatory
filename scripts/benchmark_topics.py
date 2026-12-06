#!/usr/bin/env python3
"""Compare topic rules offline using the v13 reference and cached Snowflake embeddings."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.clustering.dataset import frozen_corpus  # noqa: E402
from experiments.clustering.embeddings import cache_status, read_cached_vectors  # noqa: E402
from experiments.clustering.gold import load_gold  # noqa: E402
from experiments.clustering.metrics import clustering_metrics  # noqa: E402
from experiments.clustering.replay import replay_events  # noqa: E402
from experiments.clustering.topic_replay import (  # noqa: E402
    MATCH_GRID, NEIGHBORS, RETRY_DELAY, TopicReplay, TopicTrial,
)
from experiments.clustering.verification import verification_window, write_json  # noqa: E402
from observatory.clustering import ClusteringSettings  # noqa: E402

MODEL = "snowflake-arctic-embed:33m"
SETTINGS = ClusteringSettings(
    event_threshold=0.88, event_semantic_override=0.95,
    topic_threshold=0.76, topic_min_shared_terms=1, topic_semantic_override=0.90,
)


def assignment_scores(gold, predicted):
    sizes = Counter(gold.values())
    predicted_sizes = Counter(predicted[unit] for unit in gold)
    cells = Counter(
        (label, predicted[unit]) for unit, label in gold.items() if sizes[label] > 1
    )
    best_gold, best_predicted = Counter(), Counter()
    exact = 0
    for (label, cluster), count in cells.items():
        best_gold[label] = max(best_gold[label], count)
        best_predicted[cluster] = max(best_predicted[cluster], count)
        exact += count == sizes[label] == predicted_sizes[cluster]
    units = sum(cells.values())
    return {
        "units": units,
        "groups": len(best_gold),
        "dominant_units": sum(best_predicted.values()),
        "largest_fragment_units": sum(best_gold.values()),
        "exact_groups": exact,
    }


def top_stories(gold, predicted, publication_days):
    sizes = Counter(gold.values())
    predicted_sizes = Counter(predicted[unit] for unit in gold)
    gold_days = defaultdict(Counter)
    predicted_days = defaultdict(Counter)
    overlaps = defaultdict(Counter)
    for unit, topic in gold.items():
        cluster, day = predicted[unit], publication_days[unit]
        gold_days[topic][day] += 1
        predicted_days[cluster][day] += 1
        overlaps[topic][cluster] += 1
    records = []
    for topic, size in sorted(sizes.items(), key=lambda item: (-item[1], item[0]))[:5]:
        cluster = min(overlaps[topic], key=lambda group: (-overlaps[topic][group], group))
        records.append({
            "topic": topic, "gold_articles": size, "retained_articles": overlaps[topic][cluster],
            "other_scored_articles": predicted_sizes[cluster] - overlaps[topic][cluster],
            "gold_daily_counts": dict(sorted(gold_days[topic].items())),
            "predicted_daily_counts": dict(sorted(predicted_days[cluster].items())),
        })
    return records


def score(gold, events, trial, publication_days, include_top_stories=False):
    article_prediction = {unit: trial.assignments[events[unit]] for unit in gold.article_topics}
    event_prediction = gold.project_topics(article_prediction)
    record = {
        "rule": asdict(trial.rule) if trial.rule else None,
        "retry": trial.retry,
        "retry_attempts": trial.attempts,
        "retry_moves": trial.moves,
        "events": clustering_metrics(gold.event_topics, event_prediction),
        "event_assignments": assignment_scores(gold.event_topics, event_prediction),
        "article_assignments": assignment_scores(gold.article_topics, article_prediction),
    }
    if include_top_stories:
        record["top_stories"] = top_stories(gold.article_topics, article_prediction, publication_days)
    return record


def select(candidates, scores, precision_floor):
    eligible = [i for i in candidates if scores[i]["events"]["pairwise"]["precision"] >= precision_floor]

    def quality(i):
        metric = scores[i]
        return metric["event_assignments"]["largest_fragment_units"], metric["events"]["pairwise"]["precision"]

    if eligible:
        return max(eligible, key=quality), True
    return max(candidates, key=lambda i: (quality(i)[1], quality(i)[0])), False


def run(cache):
    articles, manifest = frozen_corpus(cache)
    revisions = [entry["revision"] for entry in cache_status(cache, articles)[MODEL] if entry["complete"]]
    vectors = read_cached_vectors(cache, articles, MODEL)
    print(f"Replaying the frozen event rule on {len(articles)} articles", file=sys.stderr, flush=True)
    started = perf_counter()
    events, _, _ = replay_events(articles, vectors, SETTINGS)
    event_seconds = perf_counter() - started
    print(f"Frozen events ready ({len(set(events.values()))} groups). Calibrating topic rules.",
          file=sys.stderr, flush=True)
    boundary = manifest["calibration_through"]
    split = next(i for i, article in enumerate(articles) if article.publication_day > boundary)
    calibration, verification = articles[:split], articles[split:]
    publication_days = {article.id: article.publication_day for article in articles}
    gold_calibration = load_gold({a.id for a in calibration}, boundary, "calibration")
    gold_verification = load_gold({a.id for a in verification}, boundary, "verification")
    trials = [TopicTrial()] + [TopicTrial(rule, retry) for retry in (False, True) for rule in MATCH_GRID]
    replay = TopicReplay(events, SETTINGS, trials)

    started = perf_counter()
    for article in calibration:
        replay.add(article, vectors[article.id])
    boundary_at, _ = verification_window(manifest)
    replay.flush(datetime.fromtimestamp(boundary_at, UTC))
    calibrated = [score(gold_calibration, events, trial, publication_days) for trial in trials]
    precision_floor = calibrated[0]["events"]["pairwise"]["precision"]
    indices = [0]
    passes = {}
    for name, retry in (("recent_event", False), ("recent_event_retry", True)):
        candidates = [i for i, trial in enumerate(trials) if trial.rule is not None and trial.retry == retry]
        index, passes[name] = select(candidates, calibrated, precision_floor)
        indices.append(index)
    names = ["live_rule", "recent_event", "recent_event_retry"]
    if trials[indices[1]].rule != trials[indices[2]].rule:
        same_thresholds = next(
            i for i, trial in enumerate(trials)
            if trial.retry and trial.rule == trials[indices[1]].rule
        )
        names.append("recent_event_retry_same_thresholds")
        indices.append(same_thresholds)
    replay.trials = [trials[i] for i in indices]
    calibration_seconds = perf_counter() - started
    print(f"Calibration complete. Held-out replay uses selected trials {indices}.", file=sys.stderr, flush=True)

    started = perf_counter()
    for article in verification:
        replay.add(article, vectors[article.id])
    results = {}
    for name, index, trial in zip(names, indices, replay.trials, strict=True):
        verified = score(gold_verification, events, trial, publication_days, include_top_stories=True)
        verified["retry_attempts"] -= calibrated[index]["retry_attempts"]
        verified["retry_moves"] -= calibrated[index]["retry_moves"]
        results[name] = verified
    verification_seconds = perf_counter() - started

    print("Scoring the final topic groups across the full snapshot.", file=sys.stderr, flush=True)
    # Place the split before the corpus so events spanning calibration and verification
    # are eligible in the same reference partition.
    first_day = date.fromisoformat(min(publication_days.values()))
    before_corpus = (first_day - timedelta(days=1)).isoformat()
    gold_full = load_gold(set(publication_days), before_corpus, "verification")
    full_results = {
        name: score(gold_full, events, trial, publication_days, include_top_stories=True)
        for name, trial in zip(names, replay.trials, strict=True)
    }
    return {
        "input": manifest,
        "model": MODEL,
        "embedding_revisions": revisions,
        "settings": asdict(SETTINGS),
        "event_groups": len(set(events.values())),
        "event_partition_verification": clustering_metrics(gold_verification.events, events),
        "neighbors": NEIGHBORS,
        "retry_hours": int(RETRY_DELAY.total_seconds() // 3600),
        "calibration_precision_floor": precision_floor,
        "selected_passed_floor": passes,
        "selected_calibration": {name: calibrated[i] for name, i in zip(names, indices, strict=True)},
        "calibration_grid": calibrated,
        "verification": results,
        "full_window": full_results,
        "seconds": {
            "freeze_event_assignments": event_seconds,
            "calibration": calibration_seconds,
            "verification": verification_seconds,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="Frozen benchmark input and vector cache")
    parser.add_argument("--output", type=Path, required=True, help="Destination for the aggregate JSON results")
    args = parser.parse_args()
    cache, output = args.cache.resolve(), args.output.resolve()
    if output.is_relative_to(cache) or output.exists():
        parser.error("Choose a new output path outside the frozen cache directory.")
    write_json(output, run(cache))
    print(output)


if __name__ == "__main__":
    main()

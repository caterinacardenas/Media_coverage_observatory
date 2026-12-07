#!/usr/bin/env python3
"""Replay the live worker rules over an annotated archive and score the final grouping.

Article -> event uses the production matcher; event -> topic uses the anchor rule
(strict evidence plus name anchors). Scores are BCubed (each unit counts once,
the unit itself excluded from its companions) and classic pairwise precision/recall.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.clustering.replay import EventReplay  # noqa: E402
from experiments.clustering.story_anchors import NameLexicon  # noqa: E402
from experiments.clustering.story_benchmark import TopicStream  # noqa: E402
from experiments.clustering.story_replay import NearTopics  # noqa: E402
from experiments.clustering.story_input import load_reference, load_stream  # noqa: E402
from observatory.clustering import ClusteringSettings  # noqa: E402
from observatory.models import parse_timestamp  # noqa: E402
from observatory.story_evidence import extract_evidence  # noqa: E402

RULE = "evidence_anchor"


def pairs(count):
    return count * (count - 1) // 2


def score(gold, predicted):
    """gold and predicted map each unit to a group; both cover the same units."""
    gold_size, pred_size, cells = Counter(gold.values()), Counter(), Counter()
    for unit, group in gold.items():
        pred_size[predicted[unit]] += 1
        cells[group, predicted[unit]] += 1
    precision, recall = [], []
    for unit, group in gold.items():
        together = cells[group, predicted[unit]] - 1
        if pred_size[predicted[unit]] > 1:
            precision.append(together / (pred_size[predicted[unit]] - 1))
        if gold_size[group] > 1:
            recall.append(together / (gold_size[group] - 1))
    tp = sum(map(pairs, cells.values()))
    predicted_pairs, gold_pairs = sum(map(pairs, pred_size.values())), sum(map(pairs, gold_size.values()))
    return {
        "units": len(gold), "gold_groups": len(gold_size),
        "gold_singletons": sum(size == 1 for size in gold_size.values()),
        "predicted_groups": len(pred_size),
        "predicted_singletons": sum(size == 1 for size in pred_size.values()),
        "bcubed": {
            "precision": sum(precision) / len(precision) if precision else None,
            "recall": sum(recall) / len(recall) if recall else None,
            "precision_units": len(precision), "recall_units": len(recall),
        },
        "pairwise": {
            "precision": tp / predicted_pairs if predicted_pairs else None,
            "recall": tp / gold_pairs if gold_pairs else None,
            "true_pairs": tp, "predicted_pairs": predicted_pairs, "gold_pairs": gold_pairs,
        },
    }


def both(gold, predicted):
    sizes = Counter(gold.values())
    grouped = {unit: group for unit, group in gold.items() if sizes[group] > 1}
    return {"all": score(gold, predicted), "gold_groups_of_two_or_more": score(grouped, predicted)}


def topic_of_gold_events(reference, stream, rule):
    """Each gold event votes the topic most of its articles landed in."""
    votes = defaultdict(Counter)
    for article, development in stream.event_for.items():
        event = reference.events.get(article)
        if event in reference.event_topics:
            votes[event][rule.assignments[development]] += 1
    gold = {event: reference.event_topics[event] for event in votes}
    predicted = {event: min(v, key=lambda topic: (-v[topic], topic)) for event, v in votes.items()}
    return gold, predicted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--embedding-archive", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="JSON file to write")
    parser.add_argument("--near-threshold", type=float,
                        help="Also link a new event to the topic of the event a looser matcher would have joined")
    parser.add_argument("--near-override", type=float, default=0.90)
    parser.add_argument("--near-gap-hours", type=int,
                        help="Only link to events active in these hours (default: the event gap)")
    args = parser.parse_args()
    settings = ClusteringSettings.from_env()
    paths = {k: getattr(args, k).resolve(strict=True) if getattr(args, k) else None
             for k in ("snapshot", "gold", "history", "embedding_archive")}
    reference = load_reference(paths["gold"], paths["snapshot"])
    ordered, vectors, metadata = load_stream(paths["snapshot"], paths["history"], paths["embedding_archive"],
                                             reference=reference)
    options = {"review_hours": 48, "neighbors": 10, "similarity": 0.65, "anchor_min": 2, "anchor_df": 10,
               "anchor_cos": 0.80, "anchor_days": 7, "anchor_specific": True}
    dimensions = len(vectors[ordered[0].id])
    streams = [TopicStream(mode, settings, dimensions, (RULE,), options) for mode in ("gold", "predicted")]
    if args.near_threshold is not None:
        for stream in streams:
            stream.rules = [NearTopics(settings, dimensions, **options)]
    events, lexicon, predicted_event = EventReplay(settings), NameLexicon(), {}
    near_links = 0
    near_gap = timedelta(hours=args.near_gap_hours) if args.near_gap_hours else events.gap

    def ignore(_):
        return None

    for position, article in enumerate(ordered, 1):
        vector = vectors[article.id]
        loose = None
        if args.near_threshold is not None and article.language in events.by_language:
            loose, _ = events.by_language[article.language].match(
                vector, parse_timestamp(article.published_at), near_gap, args.near_threshold, span=events.span,
                title=article.title, terms=settings.event_min_shared_terms, override=args.near_override,
            )
        predicted_event[article.id] = events.add(article, vector)
        if loose is not None and loose.id != predicted_event[article.id]:
            stream = streams[1]
            key = ("predicted", predicted_event[article.id])
            if key not in stream.event_ids:
                stream.rules[0].near[len(stream.developments) + 1] = stream.event_ids[("predicted", loose.id)]
                near_links += 1
        facts = extract_evidence(article)
        lexicon.observe(article)
        anchors = lexicon.anchors(article)
        for stream in streams:
            stream.advance(article.seen_at, ignore)
            stream.add(article, vector, predicted_event[article.id], reference, facts, ignore, anchors)
        if position % 5000 == 0:
            print(f"Replayed {position}/{len(ordered)}", file=sys.stderr, flush=True)
    for stream in streams:
        stream.advance(ordered[-1].seen_at, ignore)

    scored = {article.id for article in ordered if article.scored}
    gold_events = {a: e for a, e in reference.events.items() if a in scored}
    results = {"article_event": both(gold_events, predicted_event)}
    for stream in streams:
        rule = stream.rules[0]
        gold, predicted = topic_of_gold_events(reference, stream, rule)
        results[f"event_topic_{stream.mode}_events"] = both(gold, predicted)
        if stream.mode == "predicted":
            gold_topics = {a: t for a, t in reference.topics.items() if a in scored}
            article_topic = {a: rule.assignments[stream.event_for[a]] for a in gold_topics}
            results["article_topic_end_to_end"] = both(gold_topics, article_topic)
            results["pending_events_at_end"] = len(rule.pending)
    args.output.write_text(json.dumps({
        "settings": {**asdict(settings), **options, "topic_rule": "anchor" if args.near_threshold is None else "near"},
        "reference": reference.metadata, "input": {**metadata, "articles": len(ordered), "scored": len(scored)},
        "results": results, "near": {"threshold": args.near_threshold, "override": args.near_override,
                                     "gap_hours": args.near_gap_hours,
                                     "new_events_with_near_candidate": near_links},
    }, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()

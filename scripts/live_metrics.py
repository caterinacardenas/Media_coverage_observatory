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

from experiments.clustering.day_fusion import DayFusion  # noqa: E402
from experiments.clustering.replay import EventReplay  # noqa: E402
from experiments.clustering.story_anchors import NameLexicon  # noqa: E402
from experiments.clustering.story_benchmark import TopicStream  # noqa: E402
from experiments.clustering.story_score import dashboard_score, gold_stories, primary_bins  # noqa: E402
from experiments.clustering.story_titles import StoryTitles  # noqa: E402
from experiments.clustering.story_replay import NearTopics  # noqa: E402
from experiments.clustering.story_input import (  # noqa: E402
    load_archive_window, load_gold_json, load_reference, load_stream,
)
import os  # noqa: E402

from observatory.clustering import ClusteringSettings  # noqa: E402
from observatory.event_merges import day_groups  # noqa: E402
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
        # As in the v13 benchmark: each unit counts itself, so singletons score 1.
        "bcubed_with_self": {
            "precision": sum(n * n / pred_size[p] for (g, p), n in cells.items()) / len(gold),
            "recall": sum(n * n / gold_size[g] for (g, p), n in cells.items()) / len(gold),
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


def fused_topics(stream, rule, fusion):
    """Topic of each development after day fusion: an absorbed event follows the event that took it."""
    if fusion is None or stream.mode != "predicted":
        return rule.assignments
    topics = dict(rule.assignments)
    for (mode, event), development in stream.event_ids.items():
        holder = fusion.topic_holder(event) if mode == "predicted" else event
        if holder != event:
            topics[development] = rule.assignments[stream.event_ids[("predicted", holder)]]
    return topics


def topic_of_gold_events(reference, stream, topics):
    """Each gold event votes the topic most of its articles landed in."""
    votes = defaultdict(Counter)
    for article, development in stream.event_for.items():
        event = reference.events.get(article)
        if event in reference.event_topics:
            votes[event][topics[development]] += 1
    gold = {event: reference.event_topics[event] for event in votes}
    predicted = {event: min(v, key=lambda topic: (-v[topic], topic)) for event, v in votes.items()}
    return gold, predicted


def daily_view(ordered, vectors, predicted_event, gold_events, gold_topics, threshold):
    """Score each day as the dashboard shows it: (day, event) before and (day, story) after the day merge."""
    rows = defaultdict(list)
    for article in ordered:
        rows[article.publication_day].append((predicted_event[article.id], article.language, article.title,
                                              article.publisher_id, vectors[article.id]))
    story, merged_events = {}, 0
    for day, day_rows in rows.items():
        groups = day_groups(day_rows, threshold)
        merged_events += len(groups)
        story.update({(day, event): (day, groups[event][0] if event in groups else event)
                      for event in {row[0] for row in day_rows}})
    day_of = {article.id: article.publication_day for article in ordered}
    gold = {a: (day_of[a], e) for a, e in gold_events.items()}
    plain = {a: (day_of[a], predicted_event[a]) for a in gold}
    merged = {a: story[plain[a]] for a in gold}
    return {"article_event_by_day": both(gold, plain), "article_event_by_day_merged": both(gold, merged),
            "day_merge": {"threshold": threshold, "events_joined_to_another": merged_events,
                          "worst_joined_stories": worst_stories(ordered, gold, plain, merged, gold_topics)}}


def worst_stories(ordered, gold, plain, merged, topics, limit=15):
    """Joined stories with the most wrong pairs that the day merge added, with a few titles each."""
    title = {article.id: article.title for article in ordered}
    members = defaultdict(list)
    for article, story in merged.items():
        members[story].append(article)
    worst = []
    for story, articles in members.items():
        if len({plain[a] for a in articles}) < 2:
            continue
        added = [(a, b) for i, a in enumerate(articles) for b in articles[i + 1:] if plain[a] != plain[b]]
        wrong_pairs = [(a, b) for a, b in added if gold[a] != gold[b]]
        wrong = len(wrong_pairs)
        same_topic = sum(a in topics and b in topics and topics[a] == topics[b] for a, b in wrong_pairs)
        gold_sizes = Counter(gold[a] for a in articles)
        worst.append({"day": story[0], "articles": len(articles), "events": len({plain[a] for a in articles}),
                      "added_pairs": len(added), "wrong_added_pairs": wrong, "wrong_same_gold_topic": same_topic,
                      "gold_events": len(gold_sizes),
                      "titles": sorted({title[a] for a in articles})[:8]})
    worst.sort(key=lambda row: -row["wrong_added_pairs"])
    total = sum(row["wrong_added_pairs"] for row in worst)
    same = sum(row["wrong_same_gold_topic"] for row in worst)
    return {"wrong_added_pairs": total, "wrong_same_gold_topic": same, "stories": worst[:limit]}


def main_pages(ordered, vectors, reference, event_of, topic_of):
    """The ten largest gold topics of the last week, scored on the page the dashboard would open for each."""
    articles = {article.id: article for article in ordered}
    end = max(article.publication_day for article in ordered if article.scored)
    bins = primary_bins(parse_timestamp(end + "T12:00:00Z").date())
    gold = gold_stories(articles, articles, reference, bins)
    labels = StoryTitles(articles, vectors, {}, live_label="opening")
    members = defaultdict(list)
    for article in sorted(topic_of):
        members[topic_of[article]].append(article)
    titles = {topic: labels.live(topic, ids) for topic, ids in members.items()}
    pages = dashboard_score(articles, event_of, topic_of, titles, gold, reference, bins)
    keys = ("missing_articles", "unrelated_articles", "unjudged_extra_articles", "matched_articles", "gold_articles")
    return {"window": [bins[0].isoformat(), bins[-1].isoformat()],
            **{key: sum(page[key] for page in pages) for key in keys},
            "peak_bin_correct": sum(page["peak_bin_correct"] for page in pages),
            "top_list_visible": sum(page["top_list_visible"] for page in pages),
            "distinct_pages": len({page["page_topic"] for page in pages}),
            "pages": [{k: v for k, v in page.items() if k not in ("bins", "page_events_shown_at_gold_peak")}
                      for page in pages]}


def v13_scores(snapshot, gold_path, ordered, boundary, predicted_event, article_topic):
    """Score with the v13 benchmark code: days after the boundary, gold events crossing it left out."""
    from experiments.clustering.gold import load_gold

    os.environ["BENCH_SNAPSHOT"], os.environ["BENCH_GOLD"] = str(snapshot), str(gold_path)
    holdout = {article.id for article in ordered if article.publication_day > boundary}
    gold = load_gold(holdout, boundary, "verification")
    topics = gold.topic_metrics({a: a for a in gold.article_topics | gold.events.keys() if a in article_topic},
                                article_topic)
    return {"boundary": boundary, "holdout_articles": len(holdout), "boundary_articles": gold.boundary_articles,
            "events": gold.event_metrics(predicted_event), "topics": topics,
            "events_live_scoring": score(gold.events, predicted_event)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, help="Annotated snapshot (with --gold)")
    parser.add_argument("--gold", type=Path, help="Gold reference database for --snapshot")
    parser.add_argument("--archive", type=Path, help="Archive copy to replay instead of a snapshot (with --gold-json)")
    parser.add_argument("--gold-json", type=Path, help="gold.json reference for --archive")
    parser.add_argument("--from-day", help="First publication day replayed from --archive (warm-up before the gold)")
    parser.add_argument("--history", type=Path)
    parser.add_argument("--embedding-archive", type=Path)
    parser.add_argument("--experiment-cache", type=Path, help="Embedding benchmark cache SQLite file")
    parser.add_argument("--reviewed-only", action="store_true", help="Replay only reviewed articles of --snapshot")
    parser.add_argument("--v13-boundary", help="Also score with the v13 benchmark protocol after this day")
    parser.add_argument("--output", type=Path, required=True, help="JSON file to write")
    parser.add_argument("--near-threshold", type=float,
                        help="Also link a new event to the topic of the event a looser matcher would have joined")
    parser.add_argument("--near-override", type=float, default=0.90)
    parser.add_argument("--near-gap-hours", type=int,
                        help="Only link to events active in these hours (default: the event gap)")
    parser.add_argument("--day-merge", type=float,
                        help="Also score the daily view with same-day events joined at this similarity")
    parser.add_argument("--day-fusion", action="store_true",
                        help="Fuse the events joined by --day-merge once each day is closed, as the worker does")
    parser.add_argument("--day-fusion-max-days", type=int, default=3,
                        help="Fuse only while the resulting event spans at most these local days")
    parser.add_argument("--dump-fusion", type=Path, help="Write every fusion and topic move, with articles, as JSON lines")
    parser.add_argument("--pages", action="store_true", help="Also score the ten main pages of the last week")
    parser.add_argument("--day-fusion-retopic", action="store_true",
                        help="Move an event kept apart by the span limit into the surviving event's topic")
    args = parser.parse_args()
    settings = ClusteringSettings.from_env()
    paths = {k: getattr(args, k).resolve(strict=True) if getattr(args, k) else None
             for k in ("snapshot", "gold", "history", "embedding_archive", "archive", "gold_json", "experiment_cache")}
    if paths["archive"]:
        if not (paths["gold_json"] and args.from_day):
            parser.error("--archive needs --gold-json and --from-day")
        reference, days = load_gold_json(paths["gold_json"])
        ordered, vectors, metadata = load_archive_window(paths["archive"], args.from_day, set(days))
    else:
        if not (paths["snapshot"] and paths["gold"]):
            parser.error("Give --snapshot and --gold, or --archive with --gold-json")
        reference = load_reference(paths["gold"], paths["snapshot"])
        ordered, vectors, metadata = load_stream(paths["snapshot"], paths["history"], paths["embedding_archive"],
                                                 paths["experiment_cache"], reviewed_only=args.reviewed_only,
                                                 reference=reference)
    options = {"review_hours": 48, "neighbors": 10, "similarity": 0.65, "anchor_min": 2, "anchor_df": 10,
               "anchor_cos": 0.80, "anchor_days": 7, "anchor_specific": True}
    dimensions = len(vectors[ordered[0].id])
    streams = [TopicStream(mode, settings, dimensions, (RULE,), options) for mode in ("gold", "predicted")]
    if args.near_threshold is not None:
        for stream in streams:
            stream.rules = [NearTopics(settings, dimensions, **options)]
    events, lexicon, predicted_event = EventReplay(settings), NameLexicon(), {}
    if args.day_fusion and args.day_merge is None:
        parser.error("--day-fusion needs --day-merge")
    fusion = (DayFusion(events, args.day_merge, max_days=args.day_fusion_max_days, retopic=args.day_fusion_retopic)
              if args.day_fusion else None)
    near_links = 0
    near_gap = timedelta(hours=args.near_gap_hours) if args.near_gap_hours else events.gap

    def ignore(_):
        return None

    for position, article in enumerate(ordered, 1):
        vector = vectors[article.id]
        if fusion is not None:
            fusion.close(article.seen_at)
        loose = None
        if args.near_threshold is not None and article.language in events.by_language:
            loose, _ = events.by_language[article.language].match(
                vector, parse_timestamp(article.published_at), near_gap, args.near_threshold, span=events.span,
                title=article.title, terms=settings.event_min_shared_terms, override=args.near_override,
            )
        predicted_event[article.id] = events.add(article, vector)
        if fusion is not None:
            fusion.observe(article, vector, predicted_event[article.id])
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
    if fusion is not None:
        # Score the period as it reads once every day is closed.
        for day in sorted(fusion.rows):
            if day not in fusion.fused_days:
                fusion.fuse_day(day)
        predicted_event = {article: fusion.resolve(event) for article, event in predicted_event.items()}
        if args.dump_fusion:
            with args.dump_fusion.open("w", encoding="utf-8") as dump:
                for decision in fusion.decisions:
                    dump.write(json.dumps(decision) + "\n")

    scored = {article.id for article in ordered if article.scored}
    gold_events = {a: e for a, e in reference.events.items() if a in scored}
    results = {"article_event": both(gold_events, predicted_event)}
    if args.day_merge is not None:
        results.update(daily_view(ordered, vectors, predicted_event, gold_events, reference.topics, args.day_merge))
    for stream in streams:
        rule = stream.rules[0]
        topics = fused_topics(stream, rule, fusion)
        gold, predicted = topic_of_gold_events(reference, stream, topics)
        results[f"event_topic_{stream.mode}_events"] = both(gold, predicted)
        if stream.mode == "predicted":
            gold_topics = {a: t for a, t in reference.topics.items() if a in scored}
            article_topic = {a: topics[stream.event_for[a]] for a in gold_topics}
            results["article_topic_end_to_end"] = both(gold_topics, article_topic)
            results["pending_events_at_end"] = len(rule.pending)
            if args.v13_boundary:
                every_topic = {a: topics[d] for a, d in stream.event_for.items()}
                results["v13_protocol"] = v13_scores(paths["snapshot"], paths["gold"], ordered, args.v13_boundary,
                                                     predicted_event, every_topic)
            if args.pages:
                topic_of = {a: topics[d] for a, d in stream.event_for.items()}
                results["main_pages"] = main_pages(ordered, vectors, reference, predicted_event, topic_of)
    args.output.write_text(json.dumps({
        "settings": {**asdict(settings), **options, "topic_rule": "anchor" if args.near_threshold is None else "near"},
        "reference": reference.metadata, "input": {**metadata, "articles": len(ordered), "scored": len(scored)},
        "results": results,
        "day_fusion": None if fusion is None else {
            "threshold": args.day_merge, "max_days": args.day_fusion_max_days, "retopic": args.day_fusion_retopic,
            "events_absorbed": len(fusion.absorbed), "topic_moves": len(fusion.moved_to),
            "articles_moved": sum(row["articles_moved"] for row in fusion.stats), "days": fusion.stats,
        },
        "near": {"threshold": args.near_threshold, "override": args.near_override,
                                     "gap_hours": args.near_gap_hours,
                                     "new_events_with_near_candidate": near_links},
    }, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()

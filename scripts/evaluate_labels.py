#!/usr/bin/env python3
"""Run the offline event and topic label experiment."""

import argparse
import json
import resource
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import date
from hashlib import file_digest
from itertools import chain, combinations, product
from pathlib import Path
from random import Random
from statistics import mean
from time import perf_counter
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.label_benchmark import (  # noqa: E402
    FAMILY, MODEL, TOPIC_WINDOW, Collection, Groups, Inputs, TermEmbeddings, build_frames, cycles, prepare_topics,
    resident_kib, runtime_path,
)
from experiments.clustering.dataset import readonly_uri  # noqa: E402
from observatory.labels import (  # noqa: E402
    choose_tags, choose_title, mean_tag_score, score_tags, select_tags, topic_terms,
)
from observatory.models import ROME, day_start, parse_timestamp  # noqa: E402


@dataclass(frozen=True)
class Parameters:
    weights: tuple = (0.4, 0.3, 0.3)
    large_topic_events: int = 3
    small_minimum: int = 2
    target: int = 3
    threshold: float = 0.3
    title_margin: float = 0.02
    tag_margin: float = 0.10


def options(topic, vectors, params, previous=()):
    if not topic.shortlisted:
        return ()
    minimum = params.small_minimum if topic.count < params.large_topic_events else 2
    scores = score_tags(topic.features, topic.names, vectors, params.weights)
    proposed = select_tags(
        (scores[key] for key in topic.shortlisted),
        target=params.target, minimum=minimum, threshold=params.threshold,
    )
    return choose_tags(
        proposed, previous, scores, margin=params.tag_margin, minimum=minimum, threshold=params.threshold,
    )


def average(values):
    values = list(values)
    return mean(values) if values else 0.0


def tag_diversity(tags):
    return 1 - average(max(0.0, min(1.0, float(left.vector @ right.vector)))
                       for left, right in combinations(tags, 2))


def calculate(frames, vectors, params, *, capture_cycles=False, observe_after=None):
    event_titles, topic_titles, topic_tags, latest_topics = {}, {}, {}, {}
    title_changes = {"event": Counter(), "topic": Counter()}
    tag_changes = Counter()
    tag_display_changes = Counter()
    regrets = {"event": [], "topic": []}
    title_opportunities, tag_opportunities = Counter(), 0
    observed = {"event": set(), "topic": set()}
    costs = []

    for frame in frames:
        started = perf_counter()
        measure = observe_after is None or frame.at > observe_after
        starting_rss = resident_kib() if capture_cycles and measure else None
        for level, updates, stored in (
            ("event", frame.events, event_titles),
            ("topic", {key: topic.options for key, topic in frame.topics.items()}, topic_titles),
        ):
            if measure:
                observed[level].update(updates)
            for key, candidates in updates.items():
                prior = stored.get(key)
                title = choose_title(candidates, prior.article_id if prior else None, params.title_margin)
                if measure and key in stored:
                    title_opportunities[level] += 1
                    if (prior.title if prior else None) != (title.title if title else None):
                        title_changes[level][key] += 1
                if measure and title:
                    regrets[level].append(max(0.0, candidates[0].score - title.score))
                stored[key] = title
        for key, topic in frame.topics.items():
            previous_tags = topic_tags.get(key, ())
            previous_keys = frozenset(tag.key for tag in previous_tags)
            tags = options(topic, vectors, params, previous_keys)
            if measure and key in topic_tags:
                tag_opportunities += 1
                if previous_keys != {tag.key for tag in tags}:
                    tag_changes[key] += 1
                if tuple(tag.text for tag in previous_tags) != tuple(tag.text for tag in tags):
                    tag_display_changes[key] += 1
            topic_tags[key] = tags
            latest_topics[key] = topic
        if capture_cycles and measure:
            costs.append({
                "at": frame.at,
                "event_updates": len(frame.events),
                "topic_updates": len(frame.topics),
                "feature_seconds": frame.seconds,
                "selection_seconds": perf_counter() - started,
                "python_feature_rss_kib": frame.python_rss_kib,
                "python_selection_rss_kib": max(starting_rss, resident_kib()),
                "ollama_combined_peak_kib": frame.ollama_combined_peak_kib,
            })

    observed_topics = {key: topic for key, topic in latest_topics.items() if key in observed["topic"]}
    event_count, topic_count = len(observed["event"]), len(observed_topics)
    large = [key for key, topic in observed_topics.items() if topic.count >= 3]
    coverage = average(
        average(topic.coverage.get(tag.key, 0.0) for tag in topic_tags[key])
        for key, topic in observed_topics.items()
    )
    diversity = average(tag_diversity(topic_tags[key]) for key in observed_topics if topic_tags[key])
    large_labeled = average(bool(topic_tags[key]) for key in large)
    count_fit = average(1 - abs(len(topic_tags[key]) - 3) / 3 for key in observed_topics)
    scores = {
        "topic_count": topic_count,
        "event_count": event_count,
        "tagged_topics": sum(bool(topic_tags[key]) for key in observed_topics),
        "mean_event_title_changes": sum(title_changes["event"].values()) / max(1, event_count),
        "mean_topic_title_changes": sum(title_changes["topic"].values()) / max(1, topic_count),
        "mean_topic_tag_changes": sum(tag_changes.values()) / max(1, topic_count),
        "mean_topic_tag_display_changes": sum(tag_display_changes.values()) / max(1, topic_count),
        "unavailable_event_titles": sum(event_titles[key] is None for key in observed["event"]),
        "unavailable_topic_titles": sum(topic_titles[key] is None for key in observed_topics),
        "mean_title_cosine_loss": average(regrets["event"] + regrets["topic"]),
        "title_change_rate": sum(sum(counts.values()) for counts in title_changes.values())
        / max(1, title_opportunities.total()),
        "tag_change_rate": sum(tag_changes.values()) / max(1, tag_opportunities),
        "mean_tag_event_coverage": coverage,
        "mean_tag_diversity": diversity,
        "large_topic_tag_fraction": large_labeled,
        "mean_tag_count_fit": count_fit,
    }
    scores["objective"] = (
        0.55 * coverage + 0.20 * diversity + 0.20 * large_labeled + 0.05 * count_fit
        - 0.15 * scores["tag_change_rate"] - scores["mean_title_cosine_loss"]
        - 0.025 * scores["title_change_rate"]
    )
    return scores, event_titles, topic_titles, topic_tags, costs, title_changes, tag_changes


def tune(partitions, vectors, seed):
    trials = {}
    rng = Random(seed)

    def objective(params):
        if params not in trials:
            scores = {key: calculate(frames, vectors, params)[0] for key, frames in partitions.items()}
            trials[params] = {"parameters": asdict(params), "metrics": scores}
        return average(metric["objective"] for metric in trials[params]["metrics"].values())

    current = Parameters()
    search = (
        ({"weights": weights} for weights in ((0.5, 0.3, 0.2), (0.3, 0.4, 0.3), (0.3, 0.3, 0.4))),
        ({"large_topic_events": count, "small_minimum": minimum, "target": target}
         for count, minimum, target in product((2, 3, 4), (2, 3), (2, 3, 4)) if target >= minimum),
        ({"threshold": threshold} for threshold in (0.2, 0.4)),
        ({"title_margin": margin} for margin in (0.01, 0.03)),
        ({"tag_margin": margin} for margin in (0.05, 0.15)),
    )
    for block in search:
        variants = [replace(current, **fields) for fields in block]
        rng.shuffle(variants)
        current = max(chain((current,), variants), key=objective)
    return current, list(trials.values())


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    temporary.replace(path)


def probe(inputs, count, seed):
    if count < 3:
        raise ValueError("The probe needs at least three topics")
    started = perf_counter()
    articles = inputs.calibration_articles()
    title_data = inputs.title_inputs(articles)
    groups, collection = Groups(), Collection()
    for at, batch in cycles(articles):
        groups.add(batch, at, inputs.gold_assignments)
    rng = Random(seed)
    by_size = {
        size: sorted(key for key, group in groups.topics.items() if min(3, len(group.events)) == size)
        for size in (1, 2, 3)
    }
    selected = []
    for size, keys in by_size.items():
        selected.extend(rng.sample(keys, min(len(keys), count // 3 + (size <= count % 3))))
    for key, group in groups.topics.items():
        if group.last_cycle >= at - TOPIC_WINDOW:
            collection.update(key, topic_terms({article: title_data[1][article] for article in group.members}, group.events))
    preparation = perf_counter() - started

    measures = []
    for attempt in ("first", "repeat"):
        before = perf_counter()
        with closing(TermEmbeddings(inputs)) as embeddings:
            frames = prepare_topics(selected, groups, collection, title_data, embeddings)
            tags = [options(topic, embeddings.vectors, Parameters()) for topic in frames.values()]
            measures.append({
                "pass": attempt,
                "seconds": perf_counter() - before,
                "new_tag_embeddings": embeddings.computed,
                "python_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "combined_ollama_peak_kib": embeddings.peak_combined_kib or None,
                "topics_with_tags": sum(bool(current) for current in tags),
            })
    result = {
        "topics": len(selected),
        "topic_sizes": dict(Counter(min(3, len(groups.topics[key].events)) for key in selected)),
        "collection_and_spacy_seconds": preparation,
        "passes": measures,
        "model": MODEL,
        "revision": inputs.revision,
    }
    write_json(inputs.directory / "probe.json", result)
    return result


def rows(kind, groups, titles, tags, raw_titles, costs, tag_changes, inferred_events):
    for key, group in groups.items():
        first = next(iter(group.members))
        title = titles[key]
        words = tags.get(key, ())
        yield {
            "group": key,
            "kind": kind,
            "article_ids": list(group.members),
            "events": {event: sorted(members) for event, members in group.events.items()},
            "inferred_event_count": (
                int(key in inferred_events) if kind == "event" else len(group.events.keys() & inferred_events)
            ),
            "baseline_article_id": first,
            "baseline_title": raw_titles[first],
            "label_title": title.title if title else None,
            "label_article_id": title.article_id if title else None,
            "label_title_score": title.score if title else None,
            "label_tags": [tag.text for tag in words],
            "label_tags_score": mean_tag_score(words),
            "title_changes": costs.get(key, 0),
            "tag_changes": tag_changes.get(key, 0),
        }


def replay(inputs, articles, parameters, *, phase, seed, holdout_start=None):
    started = perf_counter()
    assignment_sets = {"gold": inputs.gold_assignments, "predicted": inputs.predicted_assignments(articles)}
    grouping_seconds = perf_counter() - started
    title_data = inputs.title_inputs(articles)
    preprocessing_seconds = perf_counter() - started - grouping_seconds
    raw_titles = {article.id: article.title for article in articles}
    partitions, groups = {}, {}
    with closing(TermEmbeddings(inputs)) as embeddings:
        for key, assignments in assignment_sets.items():
            partitions[key], groups[key] = build_frames(articles, assignments, title_data, embeddings)
            print(f"{key}: {len(partitions[key])} cycles prepared", file=sys.stderr, flush=True)
        params, trials = tune(partitions, embeddings.vectors, seed) if parameters is None else (parameters, [])
        summaries = {}
        cycle_costs = {}
        output = inputs.directory / f"{phase}-labels.jsonl"
        partial = output.with_suffix(".tmp")
        with partial.open("w", encoding="utf-8") as stream:
            for key, frames in partitions.items():
                metrics, events, topics, tags, costs, title_changes, tag_changes = calculate(
                    frames, embeddings.vectors, params, capture_cycles=True,
                    observe_after=holdout_start,
                )
                summaries[key] = metrics
                cycle_costs[key] = costs
                inferred_events = inputs.gold_singletons if key == "gold" else set()
                event_groups, topic_groups = groups[key].events, groups[key].topics
                if holdout_start is not None:
                    event_groups = {key: group for key, group in event_groups.items()
                                    if group.last_cycle > holdout_start}
                    topic_groups = {key: group for key, group in topic_groups.items()
                                    if group.last_cycle > holdout_start}
                metrics["inferred_singleton_events"] = len(event_groups.keys() & inferred_events)
                for row in chain(
                    rows("event", event_groups, events, {}, raw_titles, title_changes["event"], {}, inferred_events),
                    rows("topic", topic_groups, topics, tags, raw_titles, title_changes["topic"], tag_changes,
                         inferred_events),
                ):
                    stream.write(json.dumps({"origin": key, **row}, ensure_ascii=False, allow_nan=False) + "\n")
        partial.replace(output)
        results = {
            "model": MODEL,
            "revision": inputs.revision,
            "family": FAMILY,
            "clustering": inputs.settings,
            "cutoff": inputs.cutoff,
            "articles": len(articles),
            "seed": seed,
            "parameters": asdict(params),
            "metrics": summaries,
            "trials": trials,
            "time_seconds": perf_counter() - started,
            "grouping_seconds": grouping_seconds,
            "preprocessing_seconds": preprocessing_seconds,
            "python_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "combined_ollama_peak_kib": embeddings.peak_combined_kib or None,
            "new_tag_embeddings": embeddings.computed,
            "provenance": {
                key: inputs.manifest[key] for key in ("snapshot_sha256", "gold_sha256", "gold_version")
            },
        }
    if holdout_start is not None:
        results["verification_days"] = inputs.manifest["verification_days"]
        results["articles_in_verification"] = sum(inputs.manifest["verification_days"].values())
        results["calibration_sha256"] = digest(inputs.directory / "calibration.json")
    write_json(inputs.directory / f"{phase}-cycles.json", cycle_costs)
    write_json(inputs.directory / f"{phase}.json", results)
    return {key: value for key, value in results.items() if key != "trials"}


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify(inputs):
    calibration_path = inputs.directory / "calibration.json"
    frozen = json.loads(calibration_path.read_text(encoding="utf-8"))
    if (
        frozen["model"] != MODEL or frozen["revision"] != inputs.revision or frozen["family"] != FAMILY
        or frozen["clustering"] != inputs.settings or frozen["cutoff"] != inputs.cutoff
        or any(inputs.manifest[key] != value for key, value in frozen["provenance"].items())
    ):
        raise ValueError("Calibrated parameters do not match the frozen verification inputs")
    params = Parameters(**{**frozen["parameters"], "weights": tuple(frozen["parameters"]["weights"])})
    first_verification = date.fromisoformat(min(inputs.manifest["verification_days"]))
    return replay(
        inputs, inputs.articles, params, phase="verification", seed=frozen["seed"],
        holdout_start=day_start(first_verification).timestamp(),
    )


def article_details(snapshot, records):
    needed = {identifier for group in records for identifier in group["article_ids"]}
    articles = {}
    with closing(sqlite3.connect(readonly_uri(snapshot), uri=True)) as db:
        for identifier, title, description, published, url, publisher in db.execute("""
            SELECT a.id, a.title, a.description, a.published_at, a.url, p.name
            FROM articles a JOIN publishers p ON p.id = a.publisher_id
        """):
            if identifier in needed:
                parsed_url = urlsplit(url)
                articles[identifier] = {
                    "title": title,
                    "description": description,
                    "publisher": publisher,
                    "published": parse_timestamp(published).astimezone(ROME).strftime("%d/%m/%Y · %H:%M"),
                    "url": url if parsed_url.scheme in {"http", "https"} and parsed_url.netloc else None,
                }
    if articles.keys() != needed:
        raise ValueError("Some review articles are absent from the frozen snapshot")
    return articles


def prepare_review(inputs, args):
    from experiments.label_review import DATABASE_NAME, freeze_sample, prepare_summary

    if min(args.topics, args.events) < 1 or not 0.2 <= args.double_review_fraction <= 1:
        raise ValueError("Use positive sample counts and a double-review fraction between 0.2 and 1")
    verification_path = inputs.directory / "verification.json"
    if not verification_path.exists():
        verify(inputs)
    verification = json.loads(verification_path.read_text(encoding="utf-8"))
    if (
        verification["calibration_sha256"] != digest(inputs.directory / "calibration.json")
        or verification["verification_days"] != inputs.manifest["verification_days"]
        or any(inputs.manifest[key] != value for key, value in verification["provenance"].items())
    ):
        raise ValueError("Verification results do not match the frozen review inputs")
    labels_path = inputs.directory / "verification-labels.jsonl"
    with labels_path.open(encoding="utf-8") as stream:
        records = [json.loads(line) for line in stream]
    protocol = {
        "format": 1,
        "seed": args.seed,
        "requested": {"topic": args.topics, "event": args.events},
        "overlap": args.double_review_fraction,
        "verification_sha256": digest(verification_path),
        "labels_sha256": digest(labels_path),
    }
    database = inputs.directory / DATABASE_NAME
    sample = freeze_sample(database, records, article_details(inputs.snapshot, records), protocol)
    summary = prepare_summary(sample)
    write_json(inputs.directory / "review-sample-summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="phase", required=True)
    phases.add_parser("validate")
    profiling = phases.add_parser("probe")
    profiling.add_argument("--topics", type=int, default=12)
    profiling.add_argument("--seed", type=int, default=42)
    calibration = phases.add_parser("calibrate")
    calibration.add_argument("--seed", type=int, default=42)
    phases.add_parser("verify")
    sample = phases.add_parser("prepare-review")
    sample.add_argument("--topics", type=int, default=50)
    sample.add_argument("--events", type=int, default=20)
    sample.add_argument("--seed", type=int, default=42)
    sample.add_argument("--double-review-fraction", type=float, default=0.20)
    server = phases.add_parser("serve-review")
    server.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    server.add_argument("--port", type=int, default=8878)
    args = parser.parse_args()
    if args.phase == "serve-review":
        from experiments.label_review import DATABASE_NAME, serve_review

        serve_review(runtime_path("LABELS_RUN") / DATABASE_NAME, args.port)
        return
    inputs = Inputs()
    if args.phase == "validate":
        result = {
            "gold_version": inputs.manifest["gold_version"],
            "articles": len(inputs.articles),
            "cached_vectors": len(inputs.vectors),
            "gold_singleton_events": len(inputs.gold_singletons),
            "cutoff": inputs.cutoff,
            "model": MODEL,
            "revision": inputs.revision,
            "clustering": inputs.settings,
        }
    elif args.phase == "probe":
        result = probe(inputs, args.topics, args.seed)
    elif args.phase == "verify":
        result = verify(inputs)
    elif args.phase == "prepare-review":
        result = prepare_review(inputs, args)
    else:
        result = replay(inputs, inputs.calibration_articles(), None, phase="calibration", seed=args.seed)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

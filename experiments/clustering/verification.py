"""Score the frozen winners once and preserve each verified configuration."""

import hashlib
import json
import resource
import subprocess
import sys
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path
from time import perf_counter

from observatory.models import Window

from .benchmark import (
    EVENT_GAP, EVENT_SPAN, FAMILIES, HALF_HOUR, TOPIC_GAP, article_cycles, article_nodes,
    compact_json, duration_summary, event_groups, event_prediction, summarize_event, topic_cycles,
)
from .bootstrap import percentile_intervals
from .cross_encoder import CrossScorer
from .dataset import ROOT, file_digest
from .embeddings import MODELS, MemoryMonitor, cache_status, read_cached_vectors
from .gold import load_gold
from .graph import graph_trace, run_graph
from .metrics import choose_two
from .replay import replay_topics


def protocol(directory, manifest, grid_path, samples):
    calibration = directory / "calibration.json"
    selection = json.loads(calibration.read_text(encoding="utf-8"))
    grid = json.loads(grid_path.read_text(encoding="utf-8"))
    if selection["input"] != manifest or selection["grid_sha256"] != file_digest(grid_path):
        raise ValueError("The calibrated selections were produced from different inputs or grid")
    stamp = {"calibration_sha256": file_digest(calibration),
             "grid_sha256": selection["grid_sha256"], "bootstrap_samples": samples}
    stamp["identifier"] = hashlib.sha256(compact_json(stamp).encode()).hexdigest()
    return selection, grid, stamp


def result_file(directory, model, family):
    return directory / "verification" / f"{model.replace(':', '-')}-{family}.json"


def read_result(path, stamp):
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["protocol"] != stamp:
        raise ValueError(f"{path.name} belongs to a different verification")
    return record


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def verification_window(manifest):
    days = sorted(manifest["verification_days"])
    start = int(Window.for_day(date.fromisoformat(days[0])).start.timestamp())
    end = int(Window.for_day(date.fromisoformat(days[-1])).end.timestamp())
    return start, end


def observed_graph(trace, settings, seed, scorer, span=None, history=False):
    pairs = Counter()

    def collect(requests):
        pairs.update(requests)
        return scorer.collect(requests) if requests else {}

    result = run_graph(
        trace, settings, seed, span=span, save_history=history,
        score_pairs=collect if "cross_threshold" in settings else None,
    )
    return result, pairs


def timed_predictions(family, settings, articles, vectors, holdout, grid, scorer):
    seed = grid["seed"]
    nodes = article_nodes(articles, vectors)
    horizon = list(article_cycles(nodes))
    active_times = [at for at, _, _ in horizon if holdout[0] < at <= holdout[1]]
    event_settings = settings["events"]["settings"]
    topic_settings = settings["topics"]["settings"]
    topic_requests = Counter()
    event_changes, topic_changes = [], []
    if family in {"A", "B"}:
        events, _, raw_costs = event_prediction(
            family, event_settings, seed, articles, vectors, None, scorer, cycle_details=True,
        )
        event_times, event_requests = raw_costs["by_cycle"], raw_costs["cross_requests"]
        event_pairs = set(raw_costs["cross_pairs"])
        prepared = perf_counter()
        summaries = {identifier: summarize_event(identifier, members, nodes)
                     for identifier, members in event_groups(events).items()}
        titles = {article.id: article.title for article in articles}
        preparation = perf_counter() - prepared
        topics, topic_times = replay_topics(summaries, topic_settings, titles)
        if topic_times:
            at, seconds = topic_times[-1]
            topic_times[-1] = at, seconds + preparation
    else:
        trace = graph_trace(horizon, min(grid["event_threshold"]), EVENT_GAP, [event_settings["k"]])
        event_run, pair_counts = observed_graph(
            trace, event_settings, seed, scorer, span=EVENT_SPAN, history=family.endswith("locked"),
        )
        events, event_times = event_run.assignments, event_run.cycles
        event_requests, event_pairs = sum(pair_counts.values()), set(pair_counts)
        event_changes = event_run.stability_by_cycle
        history = event_run.history or [(horizon[-1][0], events)]
        preparation = {}
        trace = graph_trace(topic_cycles(history, nodes, preparation),
                            min(grid["topic_threshold"]), TOPIC_GAP, [topic_settings["k"]])
        topic_run, topic_requests = observed_graph(trace, topic_settings, seed, scorer)
        topics = topic_run.assignments
        topic_times = [(at, seconds + preparation[at]) for at, seconds in topic_run.cycles]
        topic_changes = topic_run.stability_by_cycle

    cycle_times = defaultdict(float)
    for stage in (event_times, topic_times):
        for at, seconds in stage:
            cycle_times[at] += seconds
    costs = {
        "holdout_active_cycles": duration_summary([(at, cycle_times[at]) for at in active_times]),
        "holdout_all_cycles": duration_summary([
            (at, cycle_times[at]) for at in range(holdout[0] + HALF_HOUR, holdout[1] + 1, HALF_HOUR)
        ]),
        "full_replay_seconds": sum(cycle_times.values()),
        "cross_event": {"requests": event_requests, "unique": len(event_pairs)},
        "cross_topic": {"requests": sum(topic_requests.values()), "unique": len(topic_requests)},
        "cross_unique": len(event_pairs | set(topic_requests)),
        "stability": {"events": stability_summary(event_changes, holdout),
                      "topics": stability_summary(topic_changes, holdout)},
        "event_stability_by_cycle": event_changes,
        "topic_stability_by_cycle": topic_changes,
    }
    return events, topics, costs


def stability_summary(cycles, holdout):
    if not cycles:
        return None
    evaluated = [(moved, eligible, pinned)
                 for at, moved, eligible, pinned in cycles if holdout[0] < at <= holdout[1]]
    return {"moved": sum(row[0] for row in evaluated), "eligible": sum(row[1] for row in evaluated),
            "pinned": sum(row[2] for row in evaluated), "moved_pinned": 0,
            "max_per_cycle": max((row[0] for row in evaluated), default=0)}


def worst_event_errors(gold, predictions, limit=10):
    by_gold, by_predicted = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for identifier, gold_event in sorted(gold.items()):
        predicted_event = predictions[identifier]
        by_gold[gold_event][predicted_event].append(identifier)
        by_predicted[predicted_event][gold_event].append(identifier)

    def events_with_errors(groups):
        result = []
        for group, parts in groups.items():
            if len(parts) > 1:
                size = sum(map(len, parts.values()))
                wrong = choose_two(size) - sum(choose_two(len(part)) for part in parts.values())
                result.append({"group": group, "wrong_pairs": wrong, "size": size, "parts": dict(parts)})
        return sorted(result, key=lambda row: (-row["wrong_pairs"], str(row["group"])))[:limit]

    return {"merges": events_with_errors(by_predicted), "splits": events_with_errors(by_gold)}


def verify_one(directory, articles, manifest, grid_path, samples, model, family):
    calibrated, grid, stamp = protocol(directory, manifest, grid_path, samples)
    path = result_file(directory, model, family)
    if path.is_file():
        return read_result(path, stamp)
    boundary = manifest["calibration_through"]
    holdout_ids = {article.id for article in articles if article.publication_day > boundary}
    window = verification_window(manifest)
    settings = calibrated["selections"][model][family]
    started = perf_counter()
    vectors = read_cached_vectors(directory, articles, model)
    with MemoryMonitor(None) as monitor:
        if monitor.other_runner:
            raise RuntimeError("Ollama inference is active. Verification suspended.")
        with closing(CrossScorer(directory, {article.id: article for article in articles}, monitor)) as scorer:
            events, topics, costs = timed_predictions(
                family, settings, articles, vectors, window, grid, scorer,
            )
            costs["cross_computed"] = scorer.computed
        if monitor.other_runner:
            raise RuntimeError("Ollama inference was detected. Verification suspended.")
    costs["peak_replay_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    costs["elapsed_replay_seconds"] = perf_counter() - started
    gold = load_gold(holdout_ids, boundary, "verification")
    event_metrics = gold.event_metrics(events)
    topic_metrics = gold.topic_metrics(events, topics)
    event_metrics["ci95"] = percentile_intervals(gold.events, events, gold.events, samples, grid["seed"])
    predicted_article = {identifier: topics[events[identifier]] for identifier in gold.article_topics}
    projected = gold.project_topics(predicted_article)
    topic_metrics["ci95"] = percentile_intervals(
        gold.event_topics, projected, {event: event for event in gold.event_topics}, samples, grid["seed"],
    )
    record = {
        "model": model, "family": family, "protocol": stamp,
        "parameters": {"event": settings["events"]["settings"], "topic": settings["topics"]["settings"]},
        "events": event_metrics, "topics": topic_metrics,
        "coverage": {"holdout_articles": len(holdout_ids), "boundary_articles": gold.boundary_articles},
        "costs": costs, "event_errors": worst_event_errors(gold.events, events),
    }
    write_json(path, record)
    return record


def verify(directory, articles, manifest, grid_path, samples):
    calibrated, _, stamp = protocol(directory, manifest, grid_path, samples)
    if calibrated["models"] != cache_status(directory, articles):
        raise ValueError("The embedding revisions differ from calibration")
    output = directory / "verification.json"
    if output.is_file():
        return read_result(output, stamp)
    records = {}
    for model in MODELS:
        records[model] = {}
        for family in FAMILIES:
            path = result_file(directory, model, family)
            if not path.is_file():
                subprocess.run([
                    sys.executable, str(ROOT / "scripts" / "benchmark_clustering.py"), "verify-one",
                    "--grid", str(grid_path.resolve()), "--bootstrap", str(samples),
                    "--model", model, "--family", family,
                ], check=True)
            records[model][family] = read_result(path, stamp)
    result = {"protocol": stamp, "input": manifest, "results": records}
    write_json(output, result)
    return result

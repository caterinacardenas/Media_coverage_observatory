"""Run the frozen search and keep each completed trial durable."""

import hashlib
import json
import multiprocessing
import os
import resource
import sqlite3
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from itertools import groupby, product
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np

from observatory.clustering import ClusteringSettings, normalized
from observatory.models import parse_timestamp

from .cross_encoder import CrossScorer
from .embeddings import MODELS, MemoryMonitor, cache_status, read_cached_vectors
from .gold import load_gold
from .graph import Node, edge_key, graph_trace, run_graph, uncertain_pairs
from .replay import replay_events, replay_topics


FAMILIES = ("A", "B", "C-complete", "C-locked", "D-complete", "D-locked")
HALF_HOUR = 1800
EVENT_GAP = 96 * 3600
EVENT_SPAN = 14 * 86400
TOPIC_GAP = 28 * 86400


def configuration_grid(grid, family, level, winning_event=None):
    thresholds = grid[f"{level}_threshold"]
    paraphrases = grid[f"{level}_paraphrase"]
    if family in {"A", "B"}:
        if level == "topic":
            thresholds = [value for value in thresholds if value <= winning_event["threshold"]]
        for threshold, paraphrase, terms in product(thresholds, paraphrases, grid["shared_title_terms"]):
            settings = {"threshold": threshold, "paraphrase": paraphrase, "terms": terms}
            if family == "B" and level == "event":
                for cross_threshold in grid["cross_encoder_threshold"]:
                    yield {**settings, "cross_threshold": cross_threshold}
            else:
                yield settings
        return
    windows = grid[f"{level}_movable_hours"] if family.endswith("locked") else [None]
    for minimum, resolution, k, window in product(thresholds, grid["cpm_resolution"], grid["k"], windows):
        settings = {"minimum": minimum, "resolution": resolution, "k": k}
        if window is not None:
            settings["movable_hours"] = window
        if family.startswith("D"):
            for paraphrase, cross_threshold in product(paraphrases, grid["cross_encoder_threshold"]):
                yield {**settings, "paraphrase": paraphrase, "cross_threshold": cross_threshold}
        else:
            yield settings


def article_nodes(articles, vectors):
    result = {}
    for article in articles:
        timestamp = int(parse_timestamp(article.published_at).timestamp())
        result[article.id] = Node(
            article.id, article.language, timestamp, timestamp, vectors[article.id], article.id,
        )
    return result


def article_cycles(nodes):
    for period, group in groupby(nodes.values(), key=lambda node: node.first // HALF_HOUR):
        yield (period + 1) * HALF_HOUR, {node.id: node for node in group}, ()


def summarize_event(identifier, members, nodes):
    ordered = sorted(members, key=lambda member: (nodes[member].first, member))
    first = nodes[ordered[0]]
    center = normalized(np.sum(np.stack([nodes[member].center for member in ordered]),
                               axis=0, dtype=np.float32))
    return Node(identifier, first.language, first.first, nodes[ordered[-1]].last, center, first.id)


def event_groups(assignments):
    members = defaultdict(list)
    for article, event in assignments.items():
        members[event].append(article)
    return {event: frozenset(group) for event, group in members.items()}


def topic_cycles(history, nodes, preparation_seconds=None):
    previous = {}
    for at, assignments in history:
        started = perf_counter()
        groups = event_groups(assignments)
        changed = {event: summarize_event(event, members, nodes)
                   for event, members in groups.items() if previous.get(event) != members}
        if preparation_seconds is not None:
            preparation_seconds[at] = perf_counter() - started
        yield at, changed, tuple(sorted(previous.keys() - groups.keys()))
        previous = groups


def duration_summary(cycles):
    values = [seconds for _, seconds in cycles]
    return {"cycles": len(values), "mean_seconds": mean(values) if values else 0.0,
            "max_seconds": max(values, default=0), "total_seconds": sum(values)}


def graph_prediction(trace, settings, seed, scorer, *, span=None, history=False, prepared=None):
    pairs = uncertain_pairs(trace, settings) if "cross_threshold" in settings else []
    scores = None
    if "cross_threshold" in settings:
        scores = scorer.collect(pairs) if prepared is None else prepared
    result = run_graph(trace, settings, seed, span=span, save_history=history, scores=scores)
    stability = ({"moved": result.moved, "eligible": result.existing, "pinned": result.pinned,
                  "moved_pinned": 0} if "movable_hours" in settings else None)
    return result.assignments, result.history, {
        **duration_summary(result.cycles), "cross_requests": len(pairs),
        "cross_unique": len(set(pairs)), "stability": stability,
    }


def event_prediction(family, settings, seed, articles, vectors, trace, scorer, history=False,
                     cycle_details=False):
    if family not in {"A", "B"}:
        return graph_prediction(trace, settings, seed, scorer, span=EVENT_SPAN, history=history)
    production = ClusteringSettings(
        event_threshold=settings["threshold"], topic_threshold=min(0.76, settings["threshold"]),
        event_min_shared_terms=settings["terms"], event_semantic_override=settings["paraphrase"],
    )
    pairs = []

    def cross(left, right):
        key = edge_key(left.id, right.id)
        pairs.append(key)
        return scorer.collect([key])[key]

    assignments, _, cycles = replay_events(
        articles, vectors, production, cross if family == "B" else None,
        settings.get("cross_threshold"),
    )
    costs = {
        **duration_summary(cycles), "cross_requests": len(pairs), "cross_unique": len(set(pairs)),
        "stability": None,
    }
    if cycle_details:
        costs["by_cycle"] = cycles
        costs["cross_pairs"] = list(set(pairs))
    return assignments, [], costs


def compact_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def open_trials(directory, provenance):
    db = sqlite3.connect(directory / "calibration.sqlite3")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS experiment (provenance TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS trials (
            model TEXT NOT NULL, family TEXT NOT NULL, level TEXT NOT NULL,
            settings TEXT NOT NULL, result TEXT NOT NULL,
            PRIMARY KEY (model, family, level, settings)
        ) WITHOUT ROWID;
    """)
    row = db.execute("SELECT provenance FROM experiment").fetchone()
    stamp = compact_json(provenance)
    if row is None:
        with db:
            db.execute("INSERT INTO experiment VALUES (?)", (stamp,))
    elif row[0] != stamp:
        db.close()
        raise ValueError("The grid or benchmark inputs differ from the saved calibration")
    return db


def get_trial(db, model, family, level, settings, calculate):
    key = (model, family, level, compact_json(settings))
    row = db.execute("""
        SELECT result FROM trials WHERE model = ? AND family = ? AND level = ? AND settings = ?
    """, key).fetchone()
    if row is not None:
        return json.loads(row[0])
    started = perf_counter()
    metrics, costs = calculate()
    return save_trial(db, key, settings, metrics, costs, perf_counter() - started)


def save_trial(db, key, settings, metrics, costs, elapsed):
    record = {"settings": settings, "metrics": metrics, "cost": costs,
              "elapsed_seconds": elapsed}
    with db:
        db.execute("INSERT INTO trials VALUES (?, ?, ?, ?, ?)", key + (compact_json(record),))
    return record


def select_best(records):
    return min(records, key=lambda row: (
        -row["metrics"]["bcubed"]["f05"], -row["metrics"]["bcubed"]["precision"],
        row["cost"]["cross_unique"], compact_json(row["settings"]),
    ))


def summarize_progress(model, family, level, processed, size, best=None):
    line = {"model": model, "family": family, "level": level,
            "processed": processed, "trials": size}
    if best is not None:
        line["f05"] = best["metrics"]["bcubed"]["f05"]
    print(compact_json(line), flush=True)


def initialize_graph_worker(trace, level, seed, gold, events, scores):
    global graph_worker_context
    graph_worker_context = trace, level, seed, gold, events, scores


def graph_trial(settings):
    trace, level, seed, gold, events, scores = graph_worker_context
    started = perf_counter()
    assignments, _, costs = graph_prediction(
        trace, settings, seed, None, span=EVENT_SPAN if level == "event" else None,
        prepared=scores,
    )
    metrics = (gold.event_metrics(assignments) if level == "event"
               else gold.topic_metrics(events, assignments))
    return metrics, costs, perf_counter() - started


def graph_trials(db, model, family, level, settings, trace, seed, gold, events, scorer):
    records, pending = [], []
    prefix = (model, family, level)
    completed = dict(db.execute("""
        SELECT settings, result FROM trials WHERE model = ? AND family = ? AND level = ?
    """, prefix))
    for params in settings:
        key = compact_json(params)
        if key in completed:
            records.append(json.loads(completed[key]))
        else:
            pending.append(params)
    if not pending:
        return records

    scores = None
    if family.startswith("D"):
        # Membership and CPM resolution do not affect which graph edges can
        # reach MiniLM. Score the union once in batches before launching CPM.
        candidates, profiles = set(), set()
        for params in pending:
            profile = (params["k"], params["minimum"], params["paraphrase"])
            if profile not in profiles:
                profiles.add(profile)
                candidates.update(uncertain_pairs(trace, params))
        print(compact_json({"model": model, "family": family, "level": level,
                            "candidate_cross_pairs": len(candidates)}), flush=True)
        memo = scorer.collect(candidates)
        scores = {pair: memo[pair] for pair in candidates}
    size = min(len(pending), max(1, int(os.getenv("BENCH_GRAPH_WORKERS", "3"))))
    with ProcessPoolExecutor(
        max_workers=size, mp_context=multiprocessing.get_context("spawn"),
        initializer=initialize_graph_worker, initargs=(trace, level, seed, gold, events, scores),
    ) as executor:
        for params, (metrics, costs, elapsed) in zip(
            pending, executor.map(graph_trial, pending), strict=True,
        ):
            key = prefix + (compact_json(params),)
            records.append(save_trial(db, key, params, metrics, costs, elapsed))
            if len(records) % 20 == 0:
                summarize_progress(model, family, level, len(records), len(settings))
    return records


def calibrate_family(model, family, articles, vectors, nodes, event_trace, grid, gold, scorer, db):
    seed = grid["seed"]
    records = []
    settings = list(configuration_grid(grid, family, "event"))
    if family in {"A", "B"}:
        for count, params in enumerate(settings, 1):
            def evaluate():
                events, _, costs = event_prediction(
                    family, params, seed, articles, vectors, event_trace, scorer,
                )
                return gold.event_metrics(events), costs
            records.append(get_trial(db, model, family, "event", params, evaluate))
            if count % 20 == 0:
                summarize_progress(model, family, "event", count, len(settings))
    else:
        records = graph_trials(
            db, model, family, "event", settings, event_trace, seed, gold, None, scorer,
        )
    best_events = select_best(records)
    summarize_progress(model, family, "event", len(records), len(settings), best_events)

    events, history, _ = event_prediction(
        family, best_events["settings"], seed, articles, vectors, event_trace, scorer,
        history=family.endswith("locked"),
    )
    settings = list(configuration_grid(grid, family, "topic", best_events["settings"]))
    records = []
    if family not in {"A", "B"}:
        history = history or [(max(node.last for node in nodes.values()), events)]
        topic_trace = list(graph_trace(
            topic_cycles(history, nodes), min(grid["topic_threshold"]), TOPIC_GAP, grid["k"],
        ))
        records = graph_trials(
            db, model, family, "topic", settings, topic_trace, seed, gold, events, scorer,
        )
    else:
        summaries = {identifier: summarize_event(identifier, members, nodes)
                     for identifier, members in event_groups(events).items()}
        titles = {article.id: article.title for article in articles}
        for params in settings:
            def evaluate():
                topics, cycles = replay_topics(summaries, params, titles)
                costs = {**duration_summary(cycles), "cross_requests": 0, "cross_unique": 0,
                         "stability": None}
                return gold.topic_metrics(events, topics), costs
            records.append(get_trial(db, model, family, "topic", params, evaluate))
    best_topics = select_best(records)
    summarize_progress(model, family, "topic", len(records), len(settings), best_topics)
    return {"events": best_events, "topics": best_topics}


def calibrate(directory, all_articles, manifest, grid_path):
    grid_bytes = grid_path.read_bytes()
    grid = json.loads(grid_bytes)
    boundary = manifest["calibration_through"]
    articles = [article for article in all_articles if article.publication_day <= boundary]
    cache = cache_status(directory, all_articles)
    if any(sum(rev["complete"] for rev in revisions) != 1 for revisions in cache.values()):
        raise ValueError("Each embedding model must have exactly one complete revision")
    provenance = {"input": manifest, "models": cache,
                  "grid_sha256": hashlib.sha256(grid_bytes).hexdigest()}
    gold = load_gold({article.id for article in articles}, boundary, "calibration")
    started = perf_counter()
    selections = {}
    with MemoryMonitor(None) as monitor, closing(open_trials(directory, provenance)) as db:
        if monitor.other_runner:
            raise RuntimeError("Ollama inference is active. Calibration suspended.")
        with closing(CrossScorer(directory, {article.id: article for article in articles}, monitor)) as scorer:
            for model in MODELS:
                vectors = read_cached_vectors(directory, all_articles, model)
                nodes = article_nodes(articles, vectors)
                trace = list(graph_trace(
                    article_cycles(nodes), min(grid["event_threshold"]), EVENT_GAP, grid["k"],
                ))
                selections[model] = {
                    family: calibrate_family(
                        model, family, articles, vectors, nodes, trace, grid, gold, scorer, db,
                    )
                    for family in FAMILIES
                }
            cross_computed = scorer.computed
        trial_count = db.execute("SELECT COUNT(*) FROM trials").fetchone()[0]
    result = {
        **provenance, "selections": selections, "trials": trial_count,
        "scored_articles": len(gold.events), "scored_topics_as_events": len(gold.event_topics),
        "scored_articles_with_topics": len(gold.article_topics), "crossed_boundary": gold.boundary_articles,
        "cross_computed": cross_computed, "elapsed_seconds": perf_counter() - started,
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    for line in Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines():
        if line.startswith("0::"):
            memory_peak = Path("/sys/fs/cgroup") / line[3:].lstrip("/") / "memory.peak"
            if memory_peak.is_file():
                result["cgroup_peak_bytes"] = int(memory_peak.read_text(encoding="utf-8"))
    temporary = directory / "calibration.json.partial"
    temporary.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(directory / "calibration.json")
    return result

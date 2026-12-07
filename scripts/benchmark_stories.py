#!/usr/bin/env python3
"""Replay and score live and evidence-gated story assignment over frozen arrivals."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.clustering.story_benchmark import run_replay, saved_times, write_jsonl  # noqa: E402
from experiments.clustering.story_input import load_reference, load_stream  # noqa: E402
from observatory.clustering import ClusteringSettings  # noqa: E402
from observatory.models import parse_timestamp  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True, help="Frozen Observatory article archive")
    parser.add_argument("--gold", type=Path, required=True, help="Versioned annotation SQLite reference")
    parser.add_argument("--history", type=Path, help="Optional earlier archive with disjoint article IDs")
    cache = parser.add_mutually_exclusive_group()
    cache.add_argument("--embedding-archive", type=Path, help="Frozen worker archive with cached embeddings")
    cache.add_argument("--experiment-cache", type=Path, help="Embedding benchmark cache SQLite file")
    parser.add_argument("--cache-revision", help="Revision in the experiment cache")
    parser.add_argument("--reviewed-only", action="store_true", help="Restrict the stream to reviewed articles plus any supplied history")
    parser.add_argument("--output", type=Path, required=True, help="New directory for scores, decisions, and titles")
    parser.add_argument("--rule", choices=("live", "evidence", "both", "retrieval", "anchor", "near"), default="both")
    parser.add_argument("--at", type=parse_timestamp, action="append", help="Fixed as-of ISO timestamp, repeatable")
    parser.add_argument("--settings", type=Path, help="JSON overrides for repository ClusteringSettings")
    parser.add_argument("--live-label", choices=("opening", "representative"), default="opening")
    parser.add_argument("--review-hours", type=int, default=48)
    parser.add_argument("--neighbors", type=int, default=10)
    parser.add_argument("--similarity", type=float, default=0.65)
    parser.add_argument("--title-seed", type=int, default=17)
    parser.add_argument("--anchor-min", type=int, default=2, help="Distinct rare names a link needs")
    parser.add_argument("--anchor-df", type=int, default=25, help="Most events per name in the topic window")
    parser.add_argument("--anchor-cos", type=float, default=0.75, help="Least cosine to a topic event")
    parser.add_argument("--anchor-days", type=int, default=7, help="Most days since the topic's last article")
    parser.add_argument("--anchor-any", action="store_true", help="Also accept links made only of one-word names")
    parser.add_argument("--anchor-share", type=float, help="Rarity limit as a share of recent events, replacing --anchor-df")
    parser.add_argument("--near-threshold", type=float, default=0.85,
                        help="With --rule near: link a new event to the topic of the event this looser matcher would join")
    parser.add_argument("--near-override", type=float, default=0.90)
    parser.add_argument("--near-gap-hours", type=int,
                        help="With --rule near: only link to events active in these hours (default: the event gap)")
    parser.add_argument("--anchor-episodes", action="store_true", help="Block links between different matchups or scores")
    args = parser.parse_args()
    if args.review_hours < 1 or args.neighbors < 1 or not 0 <= args.similarity <= 1:
        parser.error("Use positive review hours and neighbor count and similarity between 0 and 1.")
    if args.cache_revision and not args.experiment_cache:
        parser.error("--cache-revision requires --experiment-cache.")
    if args.output.exists():
        parser.error("--output must be a new directory.")
    paths = {}
    for key in ("snapshot", "gold", "history", "embedding_archive", "experiment_cache"):
        path = getattr(args, key)
        paths[key] = path.resolve(strict=True) if path else None
    if paths["gold"] == paths["snapshot"] or paths["history"] == paths["snapshot"]:
        parser.error("The reference, snapshot, and history must be distinct.")
    settings = ClusteringSettings(**json.loads(args.settings.read_text())) if args.settings else ClusteringSettings.from_env()
    reference = load_reference(paths["gold"], paths["snapshot"])
    started = perf_counter()
    ordered, vectors, metadata = load_stream(
        paths["snapshot"], paths["history"], paths["embedding_archive"], paths["experiment_cache"],
        args.cache_revision, reviewed_only=args.reviewed_only, reference=reference,
    )
    load_seconds = perf_counter() - started
    checkpoints = sorted(args.at) if args.at else saved_times(ordered)
    args.output.mkdir(parents=True)
    rules = {
        "both": ("live", "evidence"), "retrieval": ("evidence", "evidence_expanded"),
        "anchor": ("evidence", "evidence_anchor"), "near": ("evidence_anchor", "evidence_near"),
    }.get(args.rule, (args.rule,))

    def progress(message):
        print(message, file=sys.stderr, flush=True)

    progress(f"Loaded {len(ordered)} arrivals and embeddings. Replaying {', '.join(rules)}.")
    audit_tables = {"retrieval": ("cohort", "developments")}
    with ExitStack() as stack:
        audit = stack.enter_context((args.output / "decisions.jsonl").open("x", encoding="utf-8"))
        retrieval_files = {
            name: stack.enter_context((args.output / f"{name}.jsonl").open("x", encoding="utf-8"))
            for name in audit_tables.get(args.rule, ())
        }

        def retrieval_audit(name, record):
            write_jsonl(retrieval_files[name], record)

        scores, pairs, keys = run_replay(
            ordered, vectors, reference, settings, rules, checkpoints,
            lambda record: write_jsonl(audit, record),
            options={
                "review_hours": args.review_hours, "neighbors": args.neighbors, "similarity": args.similarity,
                **({"anchor_min": args.anchor_min, "anchor_df": args.anchor_df, "anchor_cos": args.anchor_cos,
                    "anchor_days": args.anchor_days, "anchor_specific": not args.anchor_any,
                    "anchor_share": args.anchor_share, "anchor_episodes": args.anchor_episodes} if args.rule in ("anchor", "near") else {}),
                **({"near_threshold": args.near_threshold, "near_override": args.near_override,
                    "near_gap_hours": args.near_gap_hours} if args.rule == "near" else {}),
            },
            live_label=args.live_label, title_seed=args.title_seed, progress=progress,
            retrieval_audit=retrieval_audit if retrieval_files else None,
        )
    scores["input"] = metadata
    scores["input"]["total_available_articles"] = len(ordered)
    scores["input"]["history_articles"] = sum(not article.scored for article in ordered)
    scores["seconds"]["inputs"] = load_seconds
    scores["seconds"]["total"] = perf_counter() - started
    scores["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    (args.output / "scores.json").write_text(
        json.dumps(scores, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    if pairs:
        for name, records in (("title-pairs.jsonl", pairs), ("title-key.jsonl", keys)):
            with (args.output / name).open("x", encoding="utf-8") as stream:
                for record in records:
                    write_jsonl(stream, record)
    print(args.output / "scores.json")


if __name__ == "__main__":
    main()

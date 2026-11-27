#!/usr/bin/env python3
"""Run the offline clustering benchmark with a frozen corpus."""

import argparse
import json
import resource
from statistics import mean
import sys
from datetime import UTC, date, datetime
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.clustering.dataset import (  # noqa: E402
    freeze_manifest, frozen_corpus, load_corpus, run_directory,
)


def positive_integer(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    models = ("snowflake-arctic-embed:33m", "mxbai-embed-large", "embeddinggemma")
    validation = commands.add_parser("validate", help="Validate and freeze the qualification split")
    validation.add_argument("--calibration-through", type=date.fromisoformat, required=True)
    embedding = commands.add_parser("embed", help="Populate one model's cache")
    embedding.add_argument("--model", required=True, choices=models)
    embedding.add_argument("--measure-first", type=positive_integer, default=50)
    embedding.add_argument("--batch-size", type=positive_integer, default=8)
    embedding.add_argument("--threads", type=positive_integer, default=2)
    embedding.add_argument("--rss-limit-mib", type=positive_integer, default=2048)
    embedding.add_argument("--sample-only", action="store_true", help="Stop after the shared sample")
    embedding.add_argument("--deadline", type=float, help="Stop submitting batches by this Unix time")
    commands.add_parser("cache-status", help="Check the cached article IDs for each model revision")
    probe = commands.add_parser("cost-probe", help="Measure symmetric cross-encoder inference on CPU")
    probe.add_argument("--pairs", type=positive_integer, default=50)
    replay = commands.add_parser("replay-probe", help="Time the event replay without gold scoring")
    replay.add_argument("--model", required=True, choices=models)
    calibration = commands.add_parser("calibrate", help="Run the frozen calibration search")
    calibration.add_argument("--grid", type=Path, required=True)
    final = commands.add_parser("verify", help="Evaluate the frozen configurations once")
    one = commands.add_parser("verify-one", help="Resume verification for one frozen configuration")
    for verification in (final, one):
        verification.add_argument("--grid", type=Path, default=Path("quality/benchmark_grid.json"))
        verification.add_argument("--bootstrap", type=positive_integer, default=1000)
    one.add_argument("--model", required=True, choices=models)
    one.add_argument("--family", required=True, choices=(
        "A", "B", "C-complete", "C-locked", "D-complete", "D-locked",
    ))
    report_command = commands.add_parser("report", help="Write the final report and figure")
    report_command.add_argument("--markdown", type=Path, required=True)
    report_command.add_argument("--plot", type=Path, required=True)
    report_command.add_argument("--error-notes", type=Path)
    return parser.parse_args()


def print_json(result):
    print(json.dumps(result, indent=2), flush=True)


def main():
    args = arguments()
    directory = run_directory()
    if args.command == "validate":
        _, manifest = load_corpus(args.calibration_through.isoformat())
        freeze_manifest(directory, manifest)
        print_json(manifest)
        return 0

    articles, manifest = frozen_corpus(directory)
    if args.command == "report":
        from experiments.clustering.report import report

        selected = report(directory, args.markdown, args.plot, args.error_notes)
        print_json({"recommendation": selected, "report": str(args.markdown), "plot": str(args.plot)})
        return 0

    if args.command in {"verify", "verify-one"}:
        from experiments.clustering.verification import verify, verify_one

        if args.command == "verify-one":
            record = verify_one(
                directory, articles, manifest, args.grid, args.bootstrap, args.model, args.family,
            )
            print_json({"model": record["model"], "family": record["family"],
                        "verified": True, "elapsed_seconds": record["costs"]["elapsed_replay_seconds"]})
        else:
            record = verify(directory, articles, manifest, args.grid, args.bootstrap)
            print_json({"verified_configurations": sum(map(len, record["results"].values())),
                        "bootstrap_samples": record["protocol"]["bootstrap_samples"]})
        return 0

    if args.command == "calibrate":
        from experiments.clustering.benchmark import calibrate

        result = calibrate(directory, articles, manifest, args.grid)
        print_json({key: result[key] for key in (
            "trials", "scored_articles", "scored_topics_as_events", "cross_computed",
            "elapsed_seconds", "peak_rss_kib",
        )})
        return 0

    if args.command == "cost-probe":
        from experiments.clustering.cross_encoder import cost_probe

        calibration = [
            article for article in articles
            if article.publication_day <= manifest["calibration_through"]
        ]
        print_json(cost_probe(directory, calibration, args.pairs))
        return 0

    if args.command == "replay-probe":
        from experiments.clustering.embeddings import read_cached_vectors
        from experiments.clustering.replay import replay_events
        from observatory.clustering import ClusteringSettings

        days = list(manifest["calibration_days"])[-4:]
        sample = [article for article in articles if article.publication_day in days]
        vectors = read_cached_vectors(directory, articles, args.model)
        _, _, cycles = replay_events(sample, vectors, ClusteringSettings())
        times = [seconds for _, seconds in cycles]
        print_json({
            "model": args.model, "days": days, "articles": len(sample),
            "active_cycles": len(times), "cycle_mean_seconds": mean(times),
            "cycle_max_seconds": max(times), "total_seconds": sum(times),
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        })
        return 0

    from experiments.clustering.embeddings import embed, cache_status

    if args.command == "cache-status":
        status = cache_status(directory, articles)
        print_json(status)
        return 0 if all(status.values()) and all(
            any(revision["complete"] for revision in revisions)
            for revisions in status.values()
        ) else 1

    result = embed(
        directory, articles, args.model, args.measure_first, args.batch_size,
        args.threads, args.deadline,
        sample_only=args.sample_only, rss_limit_mib=args.rss_limit_mib,
    )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    name = f"embed-{args.model.replace(':', '-')}-{stamp}.json"
    with (directory / name).open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print_json(result)
    complete = result["sample_complete"] if args.sample_only else result["complete"]
    return 0 if complete else 75


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, KeyError, OSError) as error:
        sys.exit(str(error))

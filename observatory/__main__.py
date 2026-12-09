"""Comandi per acquisire, elaborare e servire l'archivio."""

import argparse
import getpass
import json
import logging
import os
import sqlite3
import time
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

from .archive import Archive, get_state, set_default, topic_concept_tags_ready
from .cleanup import purge_excluded_outlets, purge_technical_articles
from .clustering import ClusterWorker, ClusteringSettings, EmbeddingError, Ollama
from .demo import DEMO_TOPIC_THRESHOLD, DemoEmbedder, build_demo
from .markets import cli as markets_cli
from .models import ROME, Window, days_between, utc_now, utc_text
from .sources import GNews, Sampling, bounded_int

LOG = logging.getLogger("observatory")


def parse_args():
    parser = argparse.ArgumentParser(description="Media Coverage Observatory")
    parser.add_argument("--database", type=Path, help="SQLite file (or set OBS_DB_PATH)")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("demo", help="Populate a separate archive with synthetic news")
    commands.add_parser("cluster", help="Process articles already in the archive")
    commands.add_parser("recluster", help="Build and activate a version with current clustering settings")
    cleanup = commands.add_parser("cleanup", help="Remove known consent and wait pages from the archive")
    cleanup.add_argument("--excluded-outlets", action="store_true", help="Remove articles from excluded outlets (Goal.com)")
    commands.add_parser("migrate-labels", help="Apply the label migrations to an explicitly selected archive")
    fuse = commands.add_parser("fuse-days", help="Fuse the events joined by the day merge on the given days")
    fuse.add_argument("--from", dest="fuse_from", type=date.fromisoformat, required=True, help="First local day")
    fuse.add_argument("--to", dest="fuse_to", type=date.fromisoformat, required=True, help="Last local day (inclusive)")
    fuse.add_argument("--dry-run", action="store_true", help="Report what would change and roll every day back")

    ingest = commands.add_parser("ingest", help="Run a single update or a historical import")
    ingest.add_argument("--start", type=date.fromisoformat, help="First local day of historical import")
    ingest.add_argument("--end", type=date.fromisoformat, help="Last local day of historical import (inclusive)")
    ingest.add_argument("--lookback-hours", type=int, default=3)

    worker = commands.add_parser("worker", help="Run acquisition and clustering in a separate process")
    worker.add_argument("--lookback-hours", type=int, default=3)
    worker.add_argument("--interval-minutes", type=int, default=30)

    probe = commands.add_parser("probe", help="Measure a limited GNews sample without creating an archive")
    probe.add_argument("--language", action="append", help="Language to test, may be repeated")
    probe.add_argument("--country", help="Optional GNews source-country filter")
    probe.add_argument("--days-ago", type=int, action="append", help="Also test a past day, may be repeated")
    probe.add_argument("--lookback-hours", type=int, default=3)
    probe.add_argument("--ask-key", action="store_true", help="Read the key from a hidden terminal prompt")

    serve = commands.add_parser("serve", help="Serve the English dashboard")
    serve.add_argument("--host", default=os.getenv("OBS_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=os.getenv("OBS_PORT", "8000"))
    serve.add_argument("--categories", action="store_true", help="Serve the category dashboard in read-only mode")
    serve.add_argument(
        "--read-only", action="store_true", default=os.getenv("OBS_READ_ONLY") == "1",
        help="Open the archive read-only, without schema initialization",
    )
    markets_cli.add_commands(commands)
    return parser.parse_args()


def archive_for(args):
    configured = os.getenv("OBS_DB_PATH")
    default = "var/demo.sqlite3" if args.command == "demo" else "var/observatory.sqlite3"
    category_view = args.command == "serve" and args.categories
    read_only = category_view or (args.command == "serve" and args.read_only)
    archive = Archive(args.database or Path(configured or default), read_only=read_only)
    if not read_only:
        archive.initialize()
    return archive


def cluster_worker(archive):
    with archive.transaction() as connection:
        demo = get_state(connection, "mode") == "demo"
    settings = ClusteringSettings(topic_threshold=DEMO_TOPIC_THRESHOLD) if demo else ClusteringSettings.from_env()
    embedder = DemoEmbedder() if demo else Ollama()
    topic_assignment = "legacy" if demo else os.getenv("OBS_TOPIC_ASSIGNMENT", "legacy")
    enabled = os.getenv("OBS_LABELS_ENABLED", "0")
    if enabled == "0":
        return ClusterWorker(archive, settings, embedder, topic_assignment=topic_assignment)
    if enabled != "1":
        raise ValueError("Set OBS_LABELS_ENABLED to 0 or 1")

    from .label_worker import GroupLabeler

    try:
        import spacy

        nlp = spacy.load("en_core_web_sm", exclude=["parser"])
    except (ImportError, OSError) as error:
        raise ValueError("Labeling requires spaCy and en_core_web_sm from requirements-experiments.txt") from error
    if demo:
        archive.migrate_group_labels()
    else:
        with archive.transaction() as connection:
            if not topic_concept_tags_ready(connection):
                raise ValueError("Apply the label migrations before enabling labels for this archive")
    return ClusterWorker(archive, settings, embedder, labels=GroupLabeler(archive, embedder, nlp),
                         topic_assignment=topic_assignment)


def gnews_key(*, ask=False):
    key = getpass.getpass("GNews API key: ").strip() if ask else os.getenv("GNEWS_API_KEY", "").strip()
    key_file = os.getenv("GNEWS_API_KEY_FILE", "").strip()
    if not key and not ask and key_file:
        try:
            key = Path(key_file).read_text(encoding="utf-8").strip()
        except OSError:
            # Il percorso può descrivere la disposizione dei segreti del server;
            # non lo includiamo nei log del worker.
            raise ValueError("Unable to read GNEWS_API_KEY_FILE") from None
    if not key:
        raise ValueError("Set GNEWS_API_KEY or GNEWS_API_KEY_FILE to run GNews acquisition")
    return key


def lookback_window(now, hours):
    return Window(now - timedelta(hours=bounded_int(hours, "Lookback hours", 1, 168)), now)


def historical_windows(start, end, now):
    today = now.astimezone(ROME).date()
    if start is None or end is None or not date(1900, 1, 1) <= start <= end <= today:
        raise ValueError("Provide --start and --end in order, with neither in the future")
    for day in days_between(start, end):
        full = Window.for_day(day)
        if full.start < now:
            yield Window(full.start, min(full.end, now))


def run_cycle(archive, clustering, source, window):
    clustering.verify_active()
    result = source.collect(window)
    run_id, inserted = archive.stage(result)
    LOG.info(
        "Run %d %s: %s to %s, %d requests, %d new articles",
        run_id, result.status, utc_text(window.start), utc_text(window.end),
        sum(scope.requests for scope in result.scopes), inserted,
    )
    for scope in result.scopes:
        if scope.error or scope.skipped:
            LOG.warning("%s: %s (%d invalid or out-of-window rows)", scope.scope, scope.error or "partial", scope.skipped)
    started = time.monotonic()
    assigned = clustering.process()
    LOG.info("Clustering %s (%s topic assignment): %d articles assigned in %.2f s",
             clustering.version, clustering.topic_assignment, assigned, time.monotonic() - started)
    return result.status


def probe(args):
    key = gnews_key(ask=args.ask_key)
    now = utc_now()
    today = now.astimezone(ROME).date()
    windows = [lookback_window(now, args.lookback_hours)]
    for offset in dict.fromkeys(args.days_ago or []):
        day = today - timedelta(days=bounded_int(offset, "Days ago", 1, 3650))
        windows.append(Window.for_day(day))
    samples = []
    for language in dict.fromkeys(args.language or [None]):
        selection = Sampling.from_env(language, args.country)
        for window in windows:
            result = GNews(key, selection).collect(window)
            articles = {article.canonical_url: article for article in result.articles}
            timestamps = [article.published_at for article in articles.values()]
            samples.append({
                "method": result.method,
                "from": utc_text(window.start),
                "to": utc_text(window.end),
                "status": result.status,
                "articles": len(articles),
                "publishers": len({article.domain for article in articles.values()}),
                "with_description": sum(bool(article.description) for article in articles.values()),
                "first_publication": utc_text(min(timestamps)) if timestamps else None,
                "last_publication": utc_text(max(timestamps)) if timestamps else None,
                "scopes": [asdict(scope) for scope in result.scopes],
            })
    # Per confrontare i campioni bastano i totali; titoli e chiave non finiscono nell'output.
    print(json.dumps(samples, indent=2))
    return int(all(sample["status"] == "failed" for sample in samples))


def fuse_days(archive, args):
    """Fusione esplicita di giorni chiusi: per i giorni passati o una prova su una copia."""
    from .event_fusion import fuse_day, fusion_delay, last_closed_day

    if args.fuse_to < args.fuse_from:
        raise ValueError("--to must not be earlier than --from")
    if args.fuse_to > last_closed_day(utc_now(), fusion_delay()):
        raise ValueError("Fuse only closed days: --to is still open")
    worker = cluster_worker(archive)
    if worker.day_merge_threshold is None:
        raise ValueError("Set OBS_EVENT_DAY_MERGE to the day merge threshold used in production")
    worker.verify_active()
    totals = {"groups": 0, "events_absorbed": 0, "articles_moved": 0, "topics_changed": 0, "topics_removed": 0}
    for day in days_between(args.fuse_from, args.fuse_to):
        with archive.transaction(write=True) as connection:
            # Lo stato del worker non cambia: i giorni da OBS_EVENT_DAY_FUSION_FROM in
            # poi restano suoi, e rifondere un giorno già fuso non cambia nulla.
            stats = fuse_day(connection, worker.version, day.isoformat(), worker.model, worker.day_merge_threshold,
                             dry_run=args.dry_run)
        for key in totals:
            totals[key] += stats[key]
        print(json.dumps(stats), flush=True)
    print(json.dumps({"dry_run": args.dry_run, **totals}), flush=True)
    return 0


def run(args):
    if args.command in markets_cli.COMMANDS:
        return markets_cli.run(args, gnews_key)

    if args.command == "probe":
        return probe(args)

    if args.command == "migrate-labels" and (args.database is None or not args.database.is_file()):
        raise ValueError("Specify the existing archive with --database before migrate-labels")
    archive = archive_for(args)
    if args.command == "migrate-labels":
        archive.migrate_group_labels()
        return 0
    if args.command == "serve":
        from waitress import serve

        from .web import create_app

        port = bounded_int(args.port, "Port", 1, 65535)
        app = create_app(
            archive,
            category_view=args.categories,
            topic_tags_only=os.getenv("OBS_TOPIC_TAGS_ONLY") == "1",
            daily_event_trends=os.getenv("OBS_CATEGORY_DAILY_EVENTS") == "1",
        )
        serve(app, host=args.host, port=port, url_prefix=os.getenv("OBS_URL_PREFIX", ""), threads=4)
        return 0

    if args.command == "demo":
        now = utc_now()
        anchor = date.fromisoformat(archive.prepare("demo", demo_day=now.astimezone(ROME).date().isoformat()))
        with archive.transaction() as connection:
            seeded = get_state(connection, "demo_seeded")
        if not seeded:
            for result in build_demo(anchor, now):
                archive.stage(result)
            with archive.transaction(write=True) as connection:
                set_default(connection, "demo_seeded", "yes")
        assigned = cluster_worker(archive).process()
        LOG.info("Demo archive %s: %d articles assigned", archive.path, assigned)
        return 0

    if args.command == "cleanup":
        if args.excluded_outlets:
            LOG.info("Removed %d records from excluded outlets", purge_excluded_outlets(archive))
        else:
            LOG.info("Removed %d technical page records", purge_technical_articles(archive))
        return 0

    if args.command == "fuse-days":
        return fuse_days(archive, args)

    if args.command in {"cluster", "recluster"}:
        elapsed_from = time.monotonic()
        worker = cluster_worker(archive)
        assigned = worker.process(rebuild=args.command == "recluster")
        LOG.info("Clustering %s: %d articles assigned in %.2f s", worker.version, assigned, time.monotonic() - elapsed_from)
        return 0

    source = GNews(gnews_key(), Sampling.from_env())
    archive.prepare("news")
    worker = cluster_worker(archive)
    worker.verify_active()
    LOG.info("Topic assignment: %s (%s), embeddings: %s", worker.topic_assignment, worker.version, worker.model)
    if args.command == "ingest":
        now = utc_now()
        windows = historical_windows(args.start, args.end, now) if (args.start or args.end) else (
            lookback_window(now, args.lookback_hours),
        )
        partial = False
        for window in windows:
            status = run_cycle(archive, worker, source, window)
            if status == "failed":
                return 1
            partial |= status == "partial"
        return int(partial)

    interval = bounded_int(args.interval_minutes, "Interval minutes", 1, 1440) * 60
    while True:
        started = time.monotonic()
        try:
            run_cycle(archive, worker, source, lookback_window(utc_now(), args.lookback_hours))
        except (EmbeddingError, OSError, sqlite3.Error) as error:
            LOG.error("Update will retry at the next interval: %s", error)
        time.sleep(max(0.0, interval - (time.monotonic() - started)))


def main():
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    try:
        return run(parse_args())
    except KeyboardInterrupt:
        LOG.info("Stopped")
        return 130
    except (EmbeddingError, OSError, sqlite3.Error, ValueError) as error:
        LOG.error("%s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

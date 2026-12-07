#!/usr/bin/env python3
"""Rebuild the event -> topic step for events created since a cut, with the worker's near rule.

Articles, events and memberships do not change. Run with the worker stopped and a
backup of the database. --dry-run rolls everything back at the end; --report writes
reasons, topic sizes and the largest topics before and after as JSON. Pass the
worker's OBS_EVENT_* and OBS_TOPIC_GAP_DAYS settings through the environment.
"""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from observatory.archive import Archive, get_state  # noqa: E402
from observatory.clustering import ClusteringSettings  # noqa: E402
from observatory.models import utc_now  # noqa: E402
from observatory.topic_rebuild import rebuild  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--since", required=True, help="UTC timestamp, e.g. 2026-11-30T23:00:00+00:00")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    settings = ClusteringSettings.from_env()
    started = perf_counter()
    with Archive(args.db).transaction(write=True) as db:
        version = get_state(db, "active_clustering")
        report = rebuild(db, version, args.since, settings, utc_now(),
                         progress=lambda message: print(message, file=sys.stderr, flush=True))
        problems = db.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise SystemExit(f"Foreign key problems, rolling back: {problems[:5]}")
        report.update({"version": version, "seconds": round(perf_counter() - started, 1),
                       "settings": settings.__dict__})
        print(f"version {version}, cut event {report['cut_event']}: {report['events']} events, "
              f"{report['near_links']} near links, {report['seconds']} s")
        print("reasons before:", report["reasons_before"])
        print("reasons after: ", report["reasons_after"])
        for name in ("largest_before", "largest_after"):
            print(name, [(row["events"], row["title"][:40]) for row in report[name][:8]])
        if args.report:
            args.report.write_text(json.dumps(report, indent=1, default=dict) + "\n", encoding="utf-8")
        if args.dry_run:
            db.rollback()
            print("dry run: rolled back")


if __name__ == "__main__":
    main()

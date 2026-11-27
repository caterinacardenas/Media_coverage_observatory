"""Select the reviewed articles from a frozen snapshot and its SQLite gold."""

import hashlib
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
REVIEWED = ("reviewed_event", "reviewed_topic")


@dataclass(frozen=True)
class Article:
    id: int
    title: str
    description: str
    language: str
    published_at: str
    publication_day: str

    @property
    def text(self):
        return "\n".join(filter(None, (self.title, self.description)))


def run_directory():
    directory = Path(os.environ["BENCH_OUT"]).resolve()
    experiments = (ROOT / "var" / "experiments").resolve()
    if not directory.is_relative_to(experiments) or directory == experiments:
        raise ValueError("BENCH_OUT must be a run directory under var/experiments")
    return directory


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def readonly_uri(path):
    return path.as_uri() + "?mode=ro&immutable=1"


def source_paths():
    snapshot = Path(os.environ["BENCH_SNAPSHOT"]).resolve(strict=True)
    gold = Path(os.environ["BENCH_GOLD"]).resolve(strict=True)
    if snapshot == gold or any(p.name == "pilot.sqlite3" for p in (snapshot, gold)):
        raise ValueError("Supply a frozen snapshot and a separate gold reference")
    return snapshot, gold


def load_corpus(calibration_through=None):
    snapshot, gold = source_paths()
    snapshot_digest = file_digest(snapshot)
    gold_digest = file_digest(gold)
    with closing(sqlite3.connect(readonly_uri(snapshot), uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS gold", (readonly_uri(gold),))
        metadata = dict(db.execute("SELECT key, value FROM gold.metadata"))
        if snapshot_digest != metadata.get("source_sha256") or not metadata.get("version"):
            raise ValueError("Snapshot SHA-256 does not match the versioned gold reference")
        status_counts = dict(db.execute(
            "SELECT status, COUNT(*) FROM gold.article_labels GROUP BY status"
        ))
        missing = db.execute("""
            SELECT COUNT(*) FROM gold.article_labels l
            LEFT JOIN articles a ON a.id = l.article_id WHERE a.id IS NULL
        """).fetchone()[0]
        if missing:
            raise ValueError(f"{missing} gold IDs are absent from the snapshot")
        articles = [
            Article(*row)
            for row in db.execute("""
                SELECT a.id, a.title, a.description, a.language, a.published_at, a.publication_day
                FROM articles a JOIN gold.article_labels l ON a.id = l.article_id
                WHERE l.status IN (?, ?)
                ORDER BY a.published_at, a.id
            """, REVIEWED)
        ]
        if not articles or any(not article.text for article in articles):
            raise ValueError("The gold corpus is empty or contains empty article texts")
        manifest = {
            "snapshot_sha256": snapshot_digest,
            "gold_sha256": gold_digest,
            "gold_version": metadata["version"],
            "snapshot_articles": db.execute("SELECT COUNT(*) FROM articles").fetchone()[0],
            "reviewed_articles": len(articles),
            "annotation_status": status_counts,
        }
        if calibration_through is not None:
            manifest.update(describe_split(db, articles, calibration_through))
    return articles, manifest


def describe_split(db, articles, calibration_through):
    counts = Counter(article.publication_day for article in articles)
    calibration = {day: counts[day] for day in sorted(counts) if day <= calibration_through}
    verification = {day: counts[day] for day in sorted(counts) if day > calibration_through}
    if calibration_through not in calibration or not verification:
        raise ValueError("The last calibration day must be in the corpus and precede verification")
    crossing_events, crossing_articles = db.execute("""
        WITH crossing AS (
            SELECT m.event_id
            FROM gold.event_memberships m JOIN articles a ON a.id = m.article_id
            GROUP BY m.event_id
            HAVING MIN(a.publication_day) <= ? AND MAX(a.publication_day) > ?
        )
        SELECT COUNT(DISTINCT c.event_id), COUNT(DISTINCT m.article_id)
        FROM crossing c JOIN gold.event_memberships m ON m.event_id = c.event_id
    """, (calibration_through, calibration_through)).fetchone()
    return {
        "calibration_through": calibration_through,
        "calibration_days": calibration,
        "verification_days": verification,
        "crossing_events": crossing_events,
        "articles_in_crossing_events": crossing_articles,
    }


def freeze_manifest(directory, manifest):
    path = directory / "input.json"
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except FileExistsError:
        if json.loads(path.read_text(encoding="utf-8")) != manifest:
            raise ValueError("The inputs or the split changed. Use a separate BENCH_OUT.")


def frozen_corpus(directory):
    manifest = json.loads((directory / "input.json").read_text(encoding="utf-8"))
    articles, current = load_corpus(manifest["calibration_through"])
    if current != manifest:
        raise ValueError("The input files no longer match the frozen run")
    return articles, manifest

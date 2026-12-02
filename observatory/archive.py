"""Persistenza condivisa dal worker e dalle viste."""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path

from .models import ROME, CollectionResult, is_dpg_media_privacy_gate, stable_json, utc_now, utc_text

LABEL_SCHEMA_KEY = "group_label_schema"


class Archive:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path, timeout=20)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection, connection:
            # WAL permette alla dashboard di continuare a leggere durante un import.
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
            if not has_article_images(connection):
                connection.execute("BEGIN IMMEDIATE")
                if not has_article_images(connection):
                    connection.execute("ALTER TABLE articles ADD COLUMN image_url TEXT")

    def migrate_group_labels(self):
        migrations = Path(__file__).with_name("migrations")
        with self._connection() as connection, connection:
            for name, ready in (
                ("0001_group_labels.sql", has_group_labels),
                ("0002_label_runtime.sql", label_runtime_ready),
            ):
                if ready(connection):
                    continue
                try:
                    connection.executescript((migrations / name).read_text(encoding="utf-8"))
                except sqlite3.OperationalError:
                    connection.rollback()
                    if not ready(connection):
                        raise

    @contextmanager
    def transaction(self, *, write=False):
        with self._connection() as connection, connection:
            # Riserviamo il turno di scrittura prima di leggere dati da modificare.
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection

    def prepare(self, mode: str, *, demo_day: str | None = None):
        with self.transaction(write=True) as connection:
            set_default(connection, "mode", mode)
            if get_state(connection, "mode") != mode:
                raise ValueError("Use separate archive paths for demo and real news")
            if demo_day is not None:
                set_default(connection, "demo_day", demo_day)
                return get_state(connection, "demo_day")
        return None

    def stage(self, result: CollectionResult):
        finished = utc_text(utc_now())
        inserted = 0
        with self.transaction(write=True) as connection:
            for article in result.articles:
                inserted += self._insert_article(connection, result.source, article, finished)
            cursor = connection.execute(
                """
                INSERT INTO acquisition_runs (
                    dataset, method, window_start, window_end, started_at, finished_at,
                    status, scopes, received, inserted, limited
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.source, stable_json(result.method), utc_text(result.window.start),
                    utc_text(result.window.end), utc_text(result.started_at), finished, result.status,
                    stable_json([asdict(scope) for scope in result.scopes]),
                    sum(scope.received for scope in result.scopes), inserted,
                    int(any(scope.limited for scope in result.scopes)),
                ),
            )
            return cursor.lastrowid, inserted

    @staticmethod
    def _insert_article(connection, dataset, article, acquired_at):
        if is_dpg_media_privacy_gate(article.title, article.url):
            return 0
        # Un ID del fornitore è valido solo per quella sorgente. L'URL normalizzato
        # riconosce invece la stessa pubblicazione quando proviene da un altro dataset.
        if article.external_id:
            origin = connection.execute(
                "SELECT article_id FROM article_origins WHERE dataset = ? AND external_id = ?",
                (dataset, article.external_id),
            ).fetchone()
            if origin:
                if article.image_url:
                    connection.execute(
                        "UPDATE articles SET image_url = ? WHERE id = ? AND image_url IS NULL",
                        (article.image_url, origin["article_id"]),
                    )
                return 0

        connection.execute(
            "INSERT INTO publishers (name, domain) VALUES (?, ?) ON CONFLICT(domain) DO NOTHING",
            (article.publisher, article.domain),
        )
        inserted = connection.execute(
            """
            INSERT INTO articles (
                canonical_url, url, publisher_id, title, description, language, published_at, publication_day, image_url
            ) VALUES (?, ?, (SELECT id FROM publishers WHERE domain = ?), ?, ?, ?, ?, ?, ?)
            ON CONFLICT(canonical_url) DO NOTHING
            """,
            (
                article.canonical_url, article.url, article.domain, article.title, article.description,
                article.language, utc_text(article.published_at), article.published_at.astimezone(ROME).date().isoformat(),
                article.image_url,
            ),
        ).rowcount
        if not inserted and article.image_url:
            connection.execute(
                "UPDATE articles SET image_url = ? WHERE canonical_url = ? AND image_url IS NULL",
                (article.image_url, article.canonical_url),
            )
        connection.execute(
            """
            INSERT INTO article_origins (article_id, dataset, external_id, acquired_at)
            VALUES ((SELECT id FROM articles WHERE canonical_url = ?), ?, ?, ?)
            ON CONFLICT(article_id, dataset) DO UPDATE SET
                external_id = COALESCE(article_origins.external_id, excluded.external_id)
            """,
            (article.canonical_url, dataset, article.external_id, acquired_at),
        )
        return inserted


def get_state(connection, key: str) -> str | None:
    row = connection.execute("SELECT value FROM archive_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def has_group_labels(connection):
    return all(
        "label_title" in {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        for table in ("events", "topics")
    )


def has_article_images(connection):
    return any(row["name"] == "image_url" for row in connection.execute("PRAGMA table_info(articles)"))


def label_runtime_ready(connection):
    return get_state(connection, LABEL_SCHEMA_KEY) == "2"


def set_default(connection, key: str, value: str):
    connection.execute(
        "INSERT INTO archive_state VALUES (?, ?) ON CONFLICT(key) DO NOTHING", (key, value)
    )


def set_state(connection, key: str, value: str):
    connection.execute(
        "INSERT INTO archive_state VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )

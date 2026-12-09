"""Persistenza condivisa dal worker e dalle viste."""

import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path

from .models import ROME, CollectionResult, is_excluded_outlet, is_technical_article, stable_json, utc_now, utc_text

LABEL_SCHEMA_KEY = "group_label_schema"


class Archive:
    def __init__(self, path: Path, *, read_only=False):
        self.path = path
        self.read_only = read_only

    @contextmanager
    def _connection(self):
        target = self.path.resolve().as_uri() + "?mode=ro" if self.read_only else self.path
        with closing(sqlite3.connect(target, timeout=20, uri=self.read_only)) as connection:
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
                ("0003_topic_concept_tags.sql", topic_concept_tags_ready),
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
        if is_excluded_outlet(article.domain, article.url) or is_technical_article(
            article.title, article.url, article.publisher, article.domain,
        ):
            return 0
        origin = None
        if article.external_id:
            origin = connection.execute(
                """
                SELECT article_id FROM article_origins WHERE dataset = :dataset AND external_id = :external_id
                UNION ALL
                SELECT article_id FROM article_external_id_aliases
                WHERE dataset = :dataset AND external_id = :external_id
                LIMIT 1
                """,
                {"dataset": dataset, "external_id": article.external_id},
            ).fetchone()
        url_owner = connection.execute(
            """
            SELECT id AS article_id FROM articles WHERE canonical_url = :url
            UNION ALL
            SELECT article_id FROM article_url_aliases WHERE canonical_url = :url
            LIMIT 1
            """,
            {"url": article.canonical_url},
        ).fetchone()
        published_at = utc_text(article.published_at)
        known = origin or url_owner
        article_id = known["article_id"] if known else _match_article_metadata(connection, article, published_at)
        inserted = article_id is None
        if inserted:
            connection.execute(
                "INSERT INTO publishers (name, domain) VALUES (?, ?) ON CONFLICT(domain) DO NOTHING",
                (article.publisher, article.domain),
            )
            article_id = connection.execute(
                """
                INSERT INTO articles (
                    canonical_url, url, publisher_id, title, description, language, published_at, publication_day, image_url
                ) VALUES (?, ?, (SELECT id FROM publishers WHERE domain = ?), ?, ?, ?, ?, ?, ?)
                """,
                (
                    article.canonical_url, article.url, article.domain, article.title, article.description,
                    article.language, published_at, article.published_at.astimezone(ROME).date().isoformat(),
                    article.image_url,
                ),
            ).lastrowid
        else:
            # Un URL già associato a una riga rimane legato a quella riga.
            if url_owner is None:
                connection.execute(
                    "INSERT INTO article_url_aliases (canonical_url, article_id) VALUES (?, ?)",
                    (article.canonical_url, article_id),
                )
            if article.image_url:
                connection.execute(
                    "UPDATE articles SET image_url = ? WHERE id = ? AND image_url IS NULL",
                    (article.image_url, article_id),
                )

        if origin is None:
            connection.execute(
                """
                INSERT INTO article_origins (article_id, dataset, external_id, acquired_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(article_id, dataset) DO UPDATE SET external_id = excluded.external_id
                WHERE article_origins.external_id IS NULL AND excluded.external_id IS NOT NULL
                """,
                (article_id, dataset, article.external_id, acquired_at),
            )
            if article.external_id:
                connection.execute(
                    """
                    INSERT INTO article_external_id_aliases (dataset, external_id, article_id)
                    SELECT :dataset, :external_id, :article_id
                    WHERE NOT EXISTS (
                        SELECT 1 FROM article_origins WHERE dataset = :dataset AND external_id = :external_id
                    )
                    """,
                    {"dataset": dataset, "external_id": article.external_id, "article_id": article_id},
                )
        Archive._record_category(connection, article, article_id)
        return int(inserted)

    @staticmethod
    def _record_category(connection, article, article_id):
        if article.category is not None:
            connection.execute(
                "INSERT INTO article_categories (category, article_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
                (article.category, article_id),
            )


def _normalized_metadata(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _match_article_metadata(connection, article, published_at):
    title = _normalized_metadata(article.title)
    description = _normalized_metadata(article.description)
    if len(title) < 20 or len(description) < 100 or len(description.split()) < 12 or description == title:
        return None

    # Data e lingua identiche limitano le fusioni tra edizioni e aggiornamenti.
    candidates = connection.execute(
        """
        SELECT a.id, a.title, a.description
        FROM publishers p JOIN articles a ON a.publisher_id = p.id
        WHERE p.domain = ? AND a.published_at = ? AND a.language = ?
        ORDER BY a.id
        """,
        (article.domain, published_at, article.language),
    )
    for candidate in candidates:
        if (
            _normalized_metadata(candidate["title"]) == title
            and _normalized_metadata(candidate["description"]) == description
        ):
            return candidate["id"]
    return None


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
    return get_state(connection, LABEL_SCHEMA_KEY) in {"2", "3"}


def topic_concept_tags_ready(connection):
    return get_state(connection, LABEL_SCHEMA_KEY) == "3"


def set_default(connection, key: str, value: str):
    connection.execute(
        "INSERT INTO archive_state VALUES (?, ?) ON CONFLICT(key) DO NOTHING", (key, value)
    )


def set_state(connection, key: str, value: str):
    connection.execute(
        "INSERT INTO archive_state VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )

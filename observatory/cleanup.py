"""Rimozione mirata di articoli già archiviati e riparazione dei cluster."""

import json

import numpy as np

from .archive import has_group_labels, label_runtime_ready, topic_concept_tags_ready
from .clustering import normalized, read_vector, vector_bytes
from .models import is_excluded_outlet, is_technical_article, stable_json
from .topic_concepts import UNRESOLVED_TOPIC_TAG


def purge_technical_articles(archive) -> int:
    """Elimina le pagine tecniche già archiviate e riallinea i cluster coinvolti."""
    return _purge_articles(archive, is_technical_article, "a.title, a.url, p.name, p.domain")


def purge_excluded_outlets(archive) -> int:
    """Elimina gli articoli delle testate escluse e riallinea i cluster coinvolti."""
    return _purge_articles(archive, is_excluded_outlet, "p.domain, a.url")


def _purge_articles(archive, should_discard, fields) -> int:
    with archive.transaction(write=True) as connection:
        connection.create_function("should_discard", fields.count(",") + 1, should_discard)
        connection.execute(
            f"""
            CREATE TEMP TABLE discarded_articles AS
            SELECT a.id FROM articles a JOIN publishers p ON p.id = a.publisher_id
            WHERE should_discard({fields})
            """,
        )
        removed = connection.execute("SELECT COUNT(*) FROM discarded_articles").fetchone()[0]
        if not removed:
            return 0

        affected = connection.execute(
            """
            SELECT DISTINCT e.id AS event_id, e.topic_id
            FROM memberships m JOIN events e ON e.id = m.event_id
            WHERE m.article_id IN (SELECT id FROM discarded_articles)
            """,
        ).fetchall()
        event_ids = [row["event_id"] for row in affected]
        topic_ids = {row["topic_id"] for row in affected}

        # L'ordine rispetta le chiavi esterne anche negli archivi creati prima
        # dell'introduzione della pulizia e non dipende da ON DELETE CASCADE.
        for table in ("memberships", "embeddings", "article_origins"):
            connection.execute(f"DELETE FROM {table} WHERE article_id IN (SELECT id FROM discarded_articles)")

        # Le chiavi esterne delle etichette richiedono ricerche per ogni articolo eliminato.
        label_tables = ("events", "topics") if has_group_labels(connection) else ()
        for table in label_tables:
            connection.execute(f"""
                CREATE INDEX cleanup_{table}_label_article ON {table}(label_article_id)
                WHERE label_article_id IS NOT NULL
            """)
        connection.execute("DELETE FROM articles WHERE id IN (SELECT id FROM discarded_articles)")
        for table in label_tables:
            connection.execute(f"DROP INDEX cleanup_{table}_label_article")

        # SQLite può riusare gli ID eliminati in coda alla tabella degli articoli.
        latest_id = connection.execute("SELECT COALESCE(MAX(id), 0) FROM articles").fetchone()[0]
        connection.execute(
            "UPDATE clustering_versions SET processed_through = ? WHERE processed_through > ?",
            (latest_id, latest_id),
        )

        for event_id in event_ids:
            _refresh_event(connection, event_id)
        for topic_id in topic_ids:
            _refresh_topic(connection, topic_id)
        if event_ids:
            _refresh_labels(connection, event_ids, topic_ids)

        connection.execute(
            "DELETE FROM publishers WHERE NOT EXISTS (SELECT 1 FROM articles WHERE publisher_id = publishers.id)"
        )
        return removed


def _refresh_labels(connection, event_ids, topic_ids):
    if has_group_labels(connection):
        pending_tags = stable_json([UNRESOLVED_TOPIC_TAG]) if topic_concept_tags_ready(connection) else "[]"
        connection.executemany(
            "UPDATE topics SET label_tags = ?, label_tags_score = NULL WHERE id = ?",
            ((pending_tags, topic_id) for topic_id in topic_ids),
        )
    if label_runtime_ready(connection):
        connection.executemany(
            "UPDATE topics SET label_tag_keys = '[]' WHERE id = ?",
            ((topic_id,) for topic_id in topic_ids),
        )
        for table, queue, ids in (
            ("events", "pending_event_labels", event_ids),
            ("topics", "pending_topic_labels", topic_ids),
        ):
            # Lo zero invalida i calcoli in corso che usano l'ultimo ID acquisito.
            connection.executemany(
                f"""
                INSERT INTO {queue} (group_id, last_article_id)
                SELECT id, 0 FROM {table} WHERE id = ?
                ON CONFLICT(group_id) DO UPDATE SET last_article_id = excluded.last_article_id
                """,
                ((group_id,) for group_id in ids),
            )


def _model_for_version(connection, version):
    row = connection.execute(
        "SELECT parameters FROM clustering_versions WHERE id = ?", (version,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Missing clustering version {version}")
    try:
        return stable_json(json.loads(row["parameters"])["model"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        raise ValueError(f"Invalid clustering parameters for version {version}") from None


def _refresh_event(connection, event_id):
    event = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if event is None:
        return
    model = _model_for_version(connection, event["version"])
    members = connection.execute(
        """
        SELECT a.title, a.published_at, emb.vector
        FROM memberships m
        JOIN articles a ON a.id = m.article_id
        LEFT JOIN embeddings emb ON emb.article_id = a.id AND emb.model = ?
        WHERE m.event_id = ?
        ORDER BY a.published_at, a.id
        """,
        (model, event_id),
    ).fetchall()
    if not members:
        connection.execute("DELETE FROM events WHERE id = ?", (event_id,))
        return
    if any(row["vector"] is None for row in members):
        raise ValueError(f"Missing embedding while rebuilding event {event_id}")
    vectors = [read_vector(row["vector"]) for row in members]
    vector_sum = np.sum(vectors, axis=0, dtype=np.float32)
    old_anchor = read_vector(event["anchor"])
    anchor_index = next(
        (
            index for index, (row, vector) in enumerate(zip(members, vectors))
            if row["title"] == event["label"] and np.array_equal(vector, old_anchor)
        ),
        0,
    )
    # Manteniamo l'ancora stabile quando il primo articolo esiste ancora; la
    # sostituiamo soltanto se l'articolo che la forniva è stato rimosso.
    anchor_member = members[anchor_index]
    connection.execute(
        """
        UPDATE events
        SET label = ?, first_at = ?, last_at = ?, anchor = ?, vector_sum = ?
        WHERE id = ?
        """,
        (
            anchor_member["title"], members[0]["published_at"], members[-1]["published_at"],
            vector_bytes(vectors[anchor_index]), vector_bytes(vector_sum), event_id,
        ),
    )


def _refresh_topic(connection, topic_id):
    topic = connection.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
    if topic is None:
        return
    events = connection.execute(
        "SELECT * FROM events WHERE topic_id = ? ORDER BY id", (topic_id,)
    ).fetchall()
    if not events:
        connection.execute("DELETE FROM topics WHERE id = ?", (topic_id,))
        return
    centroids = [normalized(read_vector(row["vector_sum"])) for row in events]
    vector_sum = np.sum(centroids, axis=0, dtype=np.float32)
    old_anchor = read_vector(topic["anchor"])
    anchor_event = next(
        (
            row for row in events
            if row["label"] == topic["label"]
            and np.array_equal(read_vector(row["anchor"]), old_anchor)
        ),
        events[0],
    )
    connection.execute(
        """
        UPDATE topics
        SET label = ?, first_at = ?, last_at = ?, anchor = ?, vector_sum = ?
        WHERE id = ?
        """,
        (
            anchor_event["label"], min(row["first_at"] for row in events),
            max(row["last_at"] for row in events), anchor_event["anchor"],
            vector_bytes(vector_sum), topic_id,
        ),
    )

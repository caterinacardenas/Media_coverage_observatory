"""Pulizia mirata di record tecnici acquisiti come articoli."""

import json

import numpy as np

from .clustering import normalized, read_vector, vector_bytes
from .models import is_dpg_media_privacy_gate, stable_json


def purge_dpg_media_privacy_gates(archive) -> int:
    """Elimina i privacy gate già archiviati e riallinea i cluster coinvolti."""
    with archive.transaction(write=True) as connection:
        candidates = connection.execute(
            "SELECT id, title, url FROM articles WHERE title = ? COLLATE NOCASE",
            ("DPG Media Privacy Gate",),
        ).fetchall()
        article_ids = [
            row["id"] for row in candidates
            if is_dpg_media_privacy_gate(row["title"], row["url"])
        ]
        if not article_ids:
            return 0

        placeholders = ", ".join("?" for _ in article_ids)
        affected_events = connection.execute(
            f"SELECT DISTINCT event_id FROM memberships WHERE article_id IN ({placeholders})",
            article_ids,
        ).fetchall()
        event_ids = [row["event_id"] for row in affected_events]
        topic_ids = []
        if event_ids:
            event_placeholders = ", ".join("?" for _ in event_ids)
            topic_ids = [
                row["topic_id"] for row in connection.execute(
                    f"SELECT DISTINCT topic_id FROM events WHERE id IN ({event_placeholders})",
                    event_ids,
                )
            ]

        # L'ordine rispetta le chiavi esterne anche negli archivi creati prima
        # dell'introduzione della pulizia e non dipende da ON DELETE CASCADE.
        connection.execute(f"DELETE FROM memberships WHERE article_id IN ({placeholders})", article_ids)
        connection.execute(f"DELETE FROM embeddings WHERE article_id IN ({placeholders})", article_ids)
        connection.execute(f"DELETE FROM article_origins WHERE article_id IN ({placeholders})", article_ids)
        connection.execute(f"DELETE FROM articles WHERE id IN ({placeholders})", article_ids)

        for event_id in event_ids:
            _refresh_event(connection, event_id)
        for topic_id in topic_ids:
            _refresh_topic(connection, topic_id)

        connection.execute(
            "DELETE FROM publishers WHERE NOT EXISTS (SELECT 1 FROM articles WHERE publisher_id = publishers.id)"
        )
        return len(article_ids)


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
    # sostituiamo soltanto se proprio quell'articolo era il privacy gate rimosso.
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

"""Read frozen archive snapshots, annotations, and the worker's local embeddings."""

from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
import sqlite3

import numpy as np

from observatory.clustering import BATCH_SIZE, Ollama, normalized, read_vector
from observatory.models import parse_timestamp, utc_text
from .dataset import Article, file_digest, readonly_uri
from .embeddings import MODELS, input_hash


@dataclass(frozen=True)
class ObservedArticle(Article):
    publisher_id: str
    publisher_name: str
    seen_at: datetime
    scored: bool


@dataclass(frozen=True)
class Reference:
    events: dict
    topics: dict
    event_topics: dict
    metadata: dict
    reviewed: frozenset = field(default_factory=frozenset)


def _unique(values):
    return {identifier: next(iter(labels)) for identifier, labels in values.items() if len(labels) == 1}


def load_reference(path, snapshot):
    events, topics, event_topics = defaultdict(set), defaultdict(set), defaultdict(set)
    reviewed = set()
    with closing(sqlite3.connect(readonly_uri(path), uri=True)) as db:
        metadata = dict(db.execute("SELECT key, value FROM metadata"))
        if metadata.get("source_sha256") != file_digest(snapshot) or not metadata.get("version"):
            raise ValueError("The gold reference needs a version and the scored snapshot's SHA-256")
        for article, event, topic in db.execute("""
            SELECT article_id, event_id, topic_id FROM assignments
            WHERE status IN ('reviewed_event', 'reviewed_topic')
        """):
            reviewed.add(article)
            if event is not None:
                events[article].add(event)
                if topic is not None:
                    event_topics[event].add(topic)
            if topic is not None:
                topics[article].add(topic)
    return Reference(_unique(events), _unique(topics), _unique(event_topics), {
        "version": metadata["version"], "snapshot_sha256": metadata["source_sha256"],
        "reference_sha256": file_digest(path),
    }, frozenset(reviewed))


def _archive_rows(path, vector_db, model, scored):
    with closing(sqlite3.connect(readonly_uri(path), uri=True)) as db:
        joins, parameters, vector_query = "", (), "NULL"
        if vector_db is not None:
            db.execute("ATTACH DATABASE ? AS cache", (readonly_uri(vector_db),))
            joins = """
                LEFT JOIN cache.articles original ON original.id = a.id
                    AND original.canonical_url = a.canonical_url AND original.title = a.title
                    AND original.description = a.description
                LEFT JOIN cache.embeddings emb ON emb.article_id = original.id AND emb.model = ?
            """
            parameters, vector_query = (model,), "emb.vector"
        for row in db.execute(f"""
            SELECT a.id, a.title, a.description, a.language, a.published_at, a.publication_day,
                   p.domain, p.name, origins.first_seen, {vector_query}
            FROM articles a
            JOIN publishers p ON p.id = a.publisher_id
            LEFT JOIN (
                SELECT article_id, MIN(acquired_at) AS first_seen FROM article_origins GROUP BY article_id
            ) origins ON origins.article_id = a.id
            {joins}
        """, parameters):
            *fields, seen, blob = row
            if seen is None:
                raise ValueError(f"Article {fields[0]} has no recorded acquisition timestamp")
            fields[4] = utc_text(parse_timestamp(fields[4]))
            yield ObservedArticle(*fields, parse_timestamp(seen), scored), blob


def _experiment_vectors(path, articles, model, revision):
    instruction, dimensions = MODELS[model]
    with closing(sqlite3.connect(readonly_uri(path), uri=True)) as db:
        revisions = [row[0] for row in db.execute(
            "SELECT DISTINCT revision FROM embeddings WHERE model = ? AND instruction = ?", (model, instruction),
        )]
        if not revision and len(revisions) == 1:
            revision = revisions[0]
        if revision not in revisions:
            raise ValueError("Specify --cache-revision for the experiment cache")
        vectors = {}
        for identifier, digest, blob in db.execute("""
            SELECT article_id, input_sha256, vector FROM embeddings
            WHERE model = ? AND instruction = ? AND revision = ?
        """, (model, instruction, revision)):
            if identifier not in articles:
                continue
            if len(blob) != 4 * dimensions or digest != input_hash(articles[identifier]):
                raise ValueError(f"Experiment cache input or dimensions changed for article {identifier}")
            vectors[identifier] = normalized(read_vector(blob))
        return vectors, revision


def load_stream(snapshot, history=None, vector_db=None, experiment_cache=None, cache_revision=None,
                *, reviewed_only=False, reference=None):
    embedder = Ollama()
    articles, vectors = {}, {}
    archive = vector_db or (None if experiment_cache else snapshot)
    for path, scored in ((snapshot, True), (history, False)):
        if path is None:
            continue
        for article, blob in _archive_rows(path, archive, embedder.cache_key, scored):
            if article.id in articles:
                raise ValueError(f"Duplicate article ID across snapshot and history: {article.id}")
            if reviewed_only and scored and article.id not in reference.reviewed:
                continue
            articles[article.id] = article
            if blob is not None:
                vectors[article.id] = normalized(read_vector(blob))
    if not articles:
        raise ValueError("No replay articles")
    ordered = sorted(articles.values(), key=lambda article: (article.seen_at, article.id))
    revision = None
    if experiment_cache:
        vectors, revision = _experiment_vectors(experiment_cache, articles, embedder.model, cache_revision)
    missing = [article for article in ordered if article.id not in vectors]
    if missing and (vector_db or experiment_cache):
        raise ValueError(f"The supplied cache lacks {len(missing)} replay article vectors")
    for start in range(0, len(missing), BATCH_SIZE):
        batch = missing[start:start + BATCH_SIZE]
        values = embedder.embed([article.text for article in batch])
        for article, vector in zip(batch, values, strict=True):
            vectors[article.id] = normalized(np.asarray(vector, dtype=np.float32))
    if len({vector.shape for vector in vectors.values()}) != 1:
        raise ValueError("Replay vectors must all use the same dimensions")
    return ordered, vectors, {
        "model": embedder.model, "model_key": embedder.cache_key,
        "experiment_revision": revision, "embedded_for_run": len(missing),
        "time_source": "earliest article_origins.acquired_at, then article ID",
        "reviewed_only": reviewed_only, "history_sha256": file_digest(history) if history else None,
    }

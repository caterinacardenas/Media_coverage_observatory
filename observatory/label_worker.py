"""Persist representative labels for the groups changed by clustering."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import timedelta
from functools import lru_cache

import numpy as np

from .clustering import EmbeddingError, read_vector, vector_bytes
from .labels import (
    Headline, TagFeatures, choose_tags, choose_title, class_tf_idf, clean_title, extract_terms,
    load_generic_labels, mean_tag_score, normalized_features, score_tags, select_tags,
    title_options, topic_terms, unit_vectors,
)
from .models import parse_timestamp, stable_json, utc_now, utc_text

METHOD = "central-title-ctfidf-mmr"
ALGORITHM_REVISION = 1
TITLE_MARGIN = 0.03
TAG_MARGIN = 0.15
TAG_THRESHOLD = 0.20
TAG_WEIGHTS = (0.4, 0.3, 0.3)
TOPIC_WINDOW = timedelta(days=28)
QUEUES = {"events": "pending_event_labels", "topics": "pending_topic_labels"}


class GroupLabeler:
    def __init__(self, archive, embedder, nlp, *, clock=utc_now):
        self.archive = archive
        self.embedder = embedder
        self.nlp = nlp
        self.clock = clock
        self.generic = load_generic_labels()
        self.title_exclusions = self.generic | nlp.Defaults.stop_words
        self.outlets = frozenset()
        self.terms = lru_cache(maxsize=16384)(self._analyze)
        self.version = hashlib.sha256(stable_json({
            "algorithm": ALGORITHM_REVISION,
            "embedding": embedder.cache_key,
            "language_model": nlp.meta.get("version"),
            "generic_words": sorted(self.generic),
            "title_margin": TITLE_MARGIN,
            "tag_margin": TAG_MARGIN,
            "tag_threshold": TAG_THRESHOLD,
            "tag_weights": TAG_WEIGHTS,
        }).encode("utf-8")).hexdigest()[:20]

    def _analyze(self, title):
        return extract_terms(self.nlp(title), self.outlets, self.generic)

    @staticmethod
    def _english(language):
        return language.lower().split("-", 1)[0] == "en"

    def _snapshot(self, version, now):
        with self.archive.transaction() as connection:
            jobs = []
            for table, queue in QUEUES.items():
                jobs.append({
                    row["id"]: row for row in connection.execute(
                        f"""
                        SELECT groups.*, pending.last_article_id
                        FROM {queue} pending JOIN {table} groups ON groups.id = pending.group_id
                        WHERE groups.version = ?
                        ORDER BY groups.id
                        """,
                        (version,),
                    )
                })
            events, topics = jobs
            if not events and not topics:
                return events, topics, frozenset(), []
            collect_topics = any(self._english(row["language"]) for row in topics.values())
            outlets = frozenset(
                " ".join(row["name"].split()).casefold()
                for row in connection.execute("SELECT name FROM publishers")
            )
            members = connection.execute(
                """
                SELECT a.id AS article_id, a.title, a.published_at, e.id AS event_id,
                       t.id AS topic_id, t.language, emb.vector
                FROM topics t
                JOIN events e ON e.topic_id = t.id AND e.version = t.version
                JOIN memberships m ON m.event_id = e.id AND m.version = t.version
                JOIN articles a ON a.id = m.article_id
                LEFT JOIN pending_event_labels pe ON pe.group_id = e.id
                LEFT JOIN pending_topic_labels pt ON pt.group_id = t.id
                LEFT JOIN embeddings emb ON emb.article_id = a.id AND emb.model = :model
                    AND (pe.group_id IS NOT NULL OR pt.group_id IS NOT NULL)
                WHERE t.version = :version AND (
                    pe.group_id IS NOT NULL OR pt.group_id IS NOT NULL
                    OR (:collect_topics AND t.last_at >= :cutoff
                        AND (LOWER(t.language) = 'en' OR LOWER(t.language) LIKE 'en-%'))
                )
                ORDER BY a.published_at, a.id
                """,
                {
                    "model": self.embedder.cache_key, "version": version, "collect_topics": collect_topics,
                    "cutoff": utc_text(now - TOPIC_WINDOW),
                },
            ).fetchall()
        return events, topics, outlets, members

    def _embeddings(self, terms):
        if not terms:
            return {}
        with self.archive.transaction() as connection:
            dimensions = connection.execute(
                "SELECT dimensions FROM embedding_models WHERE id = ?", (self.embedder.cache_key,),
            ).fetchone()["dimensions"]
            vectors = {}
            requested = sorted(terms)
            for first in range(0, len(requested), 400):
                batch = requested[first:first + 400]
                placeholders = ",".join("?" for _ in batch)
                vectors.update({
                    row["term"]: read_vector(row["vector"])
                    for row in connection.execute(
                        f"""
                        SELECT term, vector FROM label_term_embeddings
                        WHERE model = ? AND term IN ({placeholders})
                        """,
                        (self.embedder.cache_key, *batch),
                    )
                })
        missing = sorted(terms - vectors.keys())
        for first in range(0, len(missing), 8):
            batch = missing[first:first + 8]
            try:
                values = np.asarray(self.embedder.embed(batch), dtype=np.float32)
                if values.shape != (len(batch), dimensions):
                    raise ValueError("Unexpected tag vector dimensions")
                normalized = unit_vectors(values)
            except (ValueError, TypeError, OverflowError) as error:
                raise EmbeddingError("Invalid embedding vector for a label tag") from error
            cached = {term: vector_bytes(vector) for term, vector in zip(batch, normalized, strict=True)}
            with self.archive.transaction(write=True) as connection:
                connection.executemany(
                    """
                    INSERT INTO label_term_embeddings VALUES (?, ?, ?)
                    ON CONFLICT(model, term) DO NOTHING
                    """,
                    ((self.embedder.cache_key, term, vector) for term, vector in cached.items()),
                )
            vectors.update({term: read_vector(blob) for term, blob in cached.items()})
        try:
            if any(vector.shape != (dimensions,) for vector in vectors.values()):
                raise ValueError("Unexpected cached tag vector dimensions")
            return {term: unit_vectors(vector) for term, vector in vectors.items()}
        except ValueError as error:
            raise EmbeddingError("Invalid cached embedding vector for a label tag") from error

    def _select(self, events, topics, members):
        event_members, topic_members = defaultdict(list), defaultdict(lambda: defaultdict(set))
        headlines, documents = {}, {}
        collect_topics = any(self._english(row["language"]) for row in topics.values())
        for row in members:
            article_id, event_id, topic_id = (row[key] for key in ("article_id", "event_id", "topic_id"))
            cleaned = clean_title(row["title"], self.outlets)
            if event_id in events or topic_id in topics:
                if row["vector"] is None:
                    raise EmbeddingError("A group article is missing its clustering embedding")
                headlines[article_id] = Headline(
                    article_id, parse_timestamp(row["published_at"]), cleaned, read_vector(row["vector"]),
                )
            if event_id in events:
                event_members[event_id].append(article_id)
            if topic_id in topics or (collect_topics and self._english(row["language"])):
                topic_members[topic_id][event_id].add(article_id)
                if collect_topics and self._english(row["language"]):
                    documents[article_id] = self.terms(cleaned)

        stats = {}
        topic_headlines = {}
        for key, by_event in topic_members.items():
            articles = set().union(*by_event.values())
            if key in topics:
                topic_headlines[key] = [headlines[identifier] for identifier in sorted(articles)]
            if collect_topics and articles <= documents.keys():
                stats[key] = topic_terms({identifier: documents[identifier] for identifier in articles}, by_event)
        frequencies = Counter()
        for document in stats.values():
            frequencies.update(document.counts)
        average_words = sum(document.words for document in stats.values()) / max(1, len(stats))

        results = {}
        for key, job in events.items():
            _, options = title_options([headlines[article] for article in event_members[key]], self.title_exclusions)
            results["events", key] = (job, choose_title(options, job["label_article_id"], TITLE_MARGIN), ())

        candidates = {}
        all_terms = set()
        for key, job in topics.items():
            center, options = title_options(topic_headlines[key], self.title_exclusions)
            title = choose_title(options, job["label_article_id"], TITLE_MARGIN)
            results["topics", key] = (job, title, ())
            document = stats.get(key)
            if document is None:
                continue
            specificity = class_tf_idf(document, frequencies, average_words)
            shortlist = sorted(specificity, key=lambda term: (-specificity[term], term))[:15]
            if not shortlist:
                continue
            previous = tuple(json.loads(job["label_tag_keys"]))
            eligible = set(shortlist) | (set(previous) & specificity.keys())
            all_terms.update(eligible)
            candidates[key] = (center, document, specificity, shortlist, previous, eligible)

        vectors = self._embeddings(all_terms)
        for key, (center, document, specificity, shortlist, previous, eligible) in candidates.items():
            features = {
                term: TagFeatures(float(vectors[term] @ center), document.coverage.get(term, 0), specificity[term])
                for term in eligible
            }
            scores = score_tags(normalized_features(features, shortlist), document.names, vectors, TAG_WEIGHTS)
            proposed = select_tags((scores[term] for term in shortlist), threshold=TAG_THRESHOLD)
            tags = choose_tags(proposed, previous, scores, margin=TAG_MARGIN, threshold=TAG_THRESHOLD)
            job, title, _ = results["topics", key]
            results["topics", key] = (job, title, tags)
        return results

    def process(self, version):
        now = self.clock()
        events, topics, outlets, members = self._snapshot(version, now)
        if not events and not topics:
            return
        if outlets != self.outlets:
            self.outlets = outlets
            self.terms.cache_clear()
        results = self._select(events, topics, members)
        with self.archive.transaction(write=True) as connection:
            for (table, key), (job, title, tags) in results.items():
                matched = connection.execute(
                    f"DELETE FROM {QUEUES[table]} WHERE group_id = ? AND last_article_id = ?",
                    (key, job["last_article_id"]),
                ).rowcount
                if not matched:
                    continue  # Another ingest changed this group while its label was computed.
                connection.execute(
                    f"""
                    UPDATE {table}
                    SET label_title = ?, label_article_id = ?, label_tags = ?, label_method = ?,
                        label_version = ?, label_title_score = ?, label_tags_score = ?, label_updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        title.title if title else None, title.article_id if title else None,
                        stable_json([tag.text for tag in tags]), METHOD, self.version,
                        title.score if title else None, mean_tag_score(tags), utc_text(now), key,
                    ),
                )
                if table == "topics":
                    connection.execute(
                        "UPDATE topics SET label_tag_keys = ? WHERE id = ?",
                        (stable_json([tag.key for tag in tags]), key),
                    )

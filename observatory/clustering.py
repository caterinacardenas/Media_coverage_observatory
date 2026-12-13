"""Assegnazione incrementale di articoli a eventi e di eventi a topic."""

import hashlib
import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np

from .archive import Archive, get_state, label_runtime_ready, set_default, set_state
from .models import Window, parse_timestamp, stable_json, utc_now, utc_text

LOG = logging.getLogger(__name__)
BATCH_SIZE = 64
MAX_INCREMENTAL_ID_SPAN = 4096
STORY_RULES = ("evidence", "anchor", "near")
ALGORITHM_REVISION = "topic-first-event-centroid-3"
LEGACY_ALGORITHM_REVISION = "centroid-anchor-and-title-2"
VERSION_MISMATCH = "Clustering settings changed. Run recluster to build and activate the new version."
TOPICS_WITH_OPENING_EVENT = """
    SELECT candidate.*, opening.id AS opening_event_id, opening.vector_sum AS opening_vector_sum
    FROM topics candidate
    JOIN events opening ON opening.id = (
        SELECT id FROM events WHERE topic_id = candidate.id ORDER BY id LIMIT 1
    )
"""

# Parole frequenti nei titoli che non identificano una vicenda. Il filtro non
# cerca di capire la lingua: elimina solo segnali deboli che nel pilot hanno
# permesso merge fra fatti distinti (per esempio il solo termine "rates").
GENERIC_TITLE_TERMS = {
    "about", "after", "again", "against", "ahead", "amid", "among", "around",
    "before", "behind", "being", "between", "could", "during", "first", "from",
    "have", "into", "latest", "live", "more", "news", "report", "reports",
    "review", "says", "study", "than", "their", "there", "these", "they",
    "this", "those", "through", "today", "under", "update", "updates", "what",
    "when", "where", "which", "while", "with", "would", "rates",
}
TITLE_TERM = re.compile(r"[^\W_][\w’'-]*", re.UNICODE)


class EmbeddingError(RuntimeError):
    pass


class Ollama:
    def __init__(self):
        self.url = os.getenv("OBS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.model = os.getenv("OBS_EMBEDDING_MODEL", "snowflake-arctic-embed:33m").strip()
        revision = os.getenv("OBS_EMBEDDING_REVISION", "").strip()
        self.cache_key = stable_json(["ollama", self.model, revision])

    def embed(self, texts: list[str]):
        payload = json.dumps({"model": self.model, "input": texts, "truncate": True}).encode("utf-8")
        request = Request(f"{self.url}/api/embed", data=payload, headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=90) as response:
                vectors = json.load(response)["embeddings"]
        except HTTPError as error:
            error.close()
            raise EmbeddingError(f"Ollama returned HTTP {error.code} for model {self.model}") from None
        except (URLError, OSError, KeyError, TypeError, ValueError):
            raise EmbeddingError("Ollama is unavailable or returned an invalid embedding response") from None
        return vectors


@dataclass(frozen=True)
class ClusteringSettings:
    event_threshold: float = 0.835
    topic_threshold: float = 0.80
    event_gap_hours: int = 96
    event_span_days: int = 14
    topic_gap_days: int = 28
    event_min_shared_terms: int = 1
    topic_min_shared_terms: int = 0
    event_semantic_override: float = 0.90
    topic_semantic_override: float = 0.90

    def __post_init__(self):
        if not all(0 < threshold <= 1 for threshold in (self.event_threshold, self.topic_threshold)):
            raise ValueError("Clustering thresholds must be greater than zero and at most one")
        if not 0 <= self.event_min_shared_terms <= 10 or not 0 <= self.topic_min_shared_terms <= 10:
            raise ValueError("Shared title term requirements must be between 0 and 10")
        if not self.event_threshold <= self.event_semantic_override <= 1:
            raise ValueError("Event semantic override must be at least the event threshold")
        if not self.topic_threshold <= self.topic_semantic_override <= 1:
            raise ValueError("Topic semantic override must be at least the topic threshold")
        if not 1 <= self.event_gap_hours <= self.event_span_days * 24 <= 24 * 365:
            raise ValueError("Event gap and span must be positive, increasing and at most 365 days")
        if not 1 <= self.topic_gap_days <= 365:
            raise ValueError("Topic gap must be between 1 and 365 days")

    @classmethod
    def from_env(cls):
        defaults = cls()
        return cls(
            event_threshold=float(os.getenv("OBS_EVENT_THRESHOLD", defaults.event_threshold)),
            topic_threshold=float(os.getenv("OBS_TOPIC_THRESHOLD", defaults.topic_threshold)),
            event_gap_hours=int(os.getenv("OBS_EVENT_GAP_HOURS", defaults.event_gap_hours)),
            event_span_days=int(os.getenv("OBS_EVENT_SPAN_DAYS", defaults.event_span_days)),
            topic_gap_days=int(os.getenv("OBS_TOPIC_GAP_DAYS", defaults.topic_gap_days)),
            event_min_shared_terms=int(os.getenv(
                "OBS_EVENT_MIN_SHARED_TERMS", defaults.event_min_shared_terms
            )),
            topic_min_shared_terms=int(os.getenv(
                "OBS_TOPIC_MIN_SHARED_TERMS", defaults.topic_min_shared_terms
            )),
            event_semantic_override=float(os.getenv(
                "OBS_EVENT_SEMANTIC_OVERRIDE", defaults.event_semantic_override
            )),
            topic_semantic_override=float(os.getenv(
                "OBS_TOPIC_SEMANTIC_OVERRIDE", defaults.topic_semantic_override
            )),
        )


def vector_bytes(vector):
    return np.asarray(vector, dtype="<f4").tobytes()


def read_vector(value):
    return np.frombuffer(value, dtype="<f4")


def normalized(vector):
    # In questo spazio il prodotto scalare fra vettori unitari è la similarità coseno.
    length = np.linalg.norm(vector)
    if vector.ndim != 1 or not np.isfinite(length) or length <= 0:
        raise EmbeddingError("Embedding must be a non-zero, finite vector")
    return vector / length


@dataclass
class Cluster:
    id: int
    label: str
    first_at: str
    last_at: str
    anchor: np.ndarray
    vector_sum: np.ndarray
    centroid: np.ndarray
    topic_id: int | None = None
    opening_event_id: int | None = None

    @classmethod
    def from_row(cls, row, *, is_event=False):
        vector_sum = read_vector(row["vector_sum"])
        return cls(
            row["id"], row["label"], row["first_at"], row["last_at"], read_vector(row["anchor"]),
            vector_sum, normalized(vector_sum),
            row["topic_id"] if is_event else None,
        )

    @classmethod
    def from_topic_row(cls, row):
        topic = cls.from_row(row)
        topic.opening_event_id = row["opening_event_id"]
        topic.anchor = normalized(read_vector(row["opening_vector_sum"]))
        return topic

    def add(self, vector_delta, at):
        self.vector_sum = self.vector_sum + vector_delta
        self.centroid = normalized(self.vector_sum)
        self.first_at = min(self.first_at, at)
        self.last_at = max(self.last_at, at)


def title_terms(title):
    return {
        term for term in (match.group(0).casefold().strip("'-’") for match in TITLE_TERM.finditer(title))
        if len(term) >= 4 and term not in GENERIC_TITLE_TERMS and not term.isdecimal()
    }


def _best_match(
    candidates, vector, lower, upper, threshold, span_limits=None, *, title="",
    min_shared_terms=0, semantic_override=1.0,
):
    eligible = [
        cluster for cluster in candidates
        if cluster.last_at >= lower and cluster.first_at <= upper
        and (
            span_limits is None
            or (cluster.first_at >= span_limits[0] and cluster.last_at <= span_limits[1])
        )
    ]
    if not eligible:
        return None, 1.0

    centroid_scores = np.einsum("ij,j->i", np.stack([cluster.centroid for cluster in eligible]), vector)
    return _rank_matches(eligible, centroid_scores, vector, threshold, title, min_shared_terms, semantic_override)


def _rank_matches(eligible, centroid_scores, vector, threshold, title, min_shared_terms, semantic_override):
    # Richiediamo vicinanza anche al primo membro. La sola media può cambiare
    # gradualmente e finire per unire due avvenimenti diversi.
    incoming_terms = title_terms(title) if min_shared_terms else set()
    best, best_score = None, threshold
    for index in np.flatnonzero(centroid_scores >= threshold):
        candidate = eligible[index]
        score = min(1.0, float(centroid_scores[index]), float(np.dot(candidate.anchor, vector)))
        # Una similarità moderata da sola non basta: nel pilot il modello ha
        # avvicinato titoli con forma giornalistica simile ma fatti scollegati.
        # Un punteggio molto alto resta un'uscita per parafrasi senza parole comuni.
        if min_shared_terms and score < semantic_override and len(
            incoming_terms & title_terms(candidate.label)
        ) < min_shared_terms:
            continue
        if score >= threshold and (best is None or score > best_score):
            best, best_score = candidate, score
    return (best, best_score) if best else (None, 1.0)


class Candidates:
    def __init__(self, connection, worker, day, language):
        self.connection = connection
        self.worker = worker
        self.language = language
        window = Window.for_day(date.fromisoformat(day))
        self.events = {
            row["id"]: Cluster.from_row(row, is_event=True)
            for row in self._recent("SELECT candidate.* FROM events candidate", window, worker.event_gap)
        }
        self.topics = {} if worker.topic_assignment in STORY_RULES else {
            row["id"]: Cluster.from_topic_row(row)
            for row in self._recent(TOPICS_WITH_OPENING_EVENT, window, worker.topic_gap)
        }
        self.evidence = None
        if worker.topic_assignment == "evidence":
            from .topic_assignment import TopicEvidence

            self.evidence = TopicEvidence(connection, worker.version, worker.topic_gap)
        elif worker.topic_assignment == "anchor":
            from .topic_assignment import TopicAnchors

            self.evidence = TopicAnchors(connection, worker.version, worker.topic_gap, worker.name_lexicon)
        elif worker.topic_assignment == "near":
            from .topic_assignment import TopicNear

            self.evidence = TopicNear(connection, worker.version, worker.topic_gap, worker.name_lexicon)

    def _recent(self, select, window, gap):
        # Un indice su versione, lingua e ultima attività limita i candidati ai
        # gruppi vicini al giorno elaborato. Non confrontiamo tutti gli articoli.
        return self.connection.execute(
            f"""
            {select}
            WHERE candidate.version = ? AND candidate.language = ?
              AND candidate.last_at >= ? AND candidate.first_at <= ?
            ORDER BY candidate.id
            """,
            (
                self.worker.version, self.language,
                utc_text(window.start - gap), utc_text(window.end + gap),
            ),
        )

    def assign(self, article, vector):
        at = article["published_at"]
        when = parse_timestamp(at)
        settings = self.worker.settings
        event, score = _best_match(
            self.events.values(), vector,
            utc_text(when - self.worker.event_gap), utc_text(when + self.worker.event_gap),
            settings.event_threshold,
            (utc_text(when - self.worker.event_span), utc_text(when + self.worker.event_span)),
            title=article["title"], min_shared_terms=settings.event_min_shared_terms,
            semantic_override=settings.event_semantic_override,
        )
        created = event is None
        near = None
        if created and getattr(self.evidence, "near_threshold", None):
            # Evento che il matcher avrebbe usato con una soglia più larga: resta
            # un evento distinto, ma può indicare il topic (regola near).
            near_gap = min(self.evidence.near_gap, self.worker.event_gap)
            near, _ = _best_match(
                self.events.values(), vector,
                utc_text(when - near_gap), utc_text(when + near_gap),
                self.evidence.near_threshold,
                (utc_text(when - self.worker.event_span), utc_text(when + self.worker.event_span)),
                title=article["title"], min_shared_terms=settings.event_min_shared_terms,
                semantic_override=self.evidence.near_override,
            )
        if created:
            topic, topic_score = (None, 1.0) if self.evidence else _best_match(
                self.topics.values(), vector,
                utc_text(when - self.worker.topic_gap), utc_text(when + self.worker.topic_gap),
                settings.topic_threshold,
                title=article["title"], min_shared_terms=settings.topic_min_shared_terms,
                semantic_override=settings.topic_semantic_override,
            )
            if topic is None:
                topic = self._create("topics", article, vector)
                self.topics[topic.id] = topic
            else:
                topic.add(vector, at)
                self._save("topics", topic)
            event = self._create("events", article, vector, topic.id, topic_score)
            if topic.opening_event_id is None:
                topic.opening_event_id = event.id
            self.events[event.id] = event
        else:
            topic = self.topics.get(event.topic_id)
            if topic is None:
                row = self.connection.execute(
                    f"{TOPICS_WITH_OPENING_EVENT} WHERE candidate.id = ?", (event.topic_id,)
                ).fetchone()
                topic = Cluster.from_topic_row(row)
                self.topics[topic.id] = topic
            old_centroid = event.centroid
            event.add(vector, at)
            # Ogni evento pesa uno nel topic. Dieci articoli sullo stesso fatto
            # aggiornano il vettore di quell'evento, con un solo voto nel topic.
            topic.add(event.centroid - old_centroid, at)
            if event.id == topic.opening_event_id:
                topic.anchor = event.centroid
            self._save("events", event)
            self._save("topics", topic)

        self.connection.execute(
            "INSERT INTO memberships (article_id, version, event_id, score) VALUES (?, ?, ?, ?)",
            (article["id"], self.worker.version, event.id, score),
        )
        changed_topics = {topic.id}
        if near is not None:
            self.evidence.record_near(event.id, near.id)
        if self.evidence:
            moves = self.evidence.observe(event.id, article, utc_now(), created=created)
            if moves:
                # I vettori degli eventi e le membership non cambiano. Le
                # copie dei topic nella cache vanno rilette dopo uno spostamento.
                self.topics.clear()
                for source, target, moved in moves:
                    changed_topics.discard(source)
                    changed_topics.add(target)
                    for identifier in moved:
                        if identifier in self.events:
                            self.events[identifier].topic_id = target
                changed_topics.add(event.topic_id)
        return event.id, changed_topics

    def _create(self, table, article, vector, topic_id=None, topic_score=None):
        at = article["published_at"]
        blob = vector_bytes(vector)
        columns = "version, language, label, first_at, last_at, anchor, vector_sum"
        values = (self.worker.version, self.language, article["title"], at, at, blob, blob)
        if table == "events":
            columns += ", topic_id, topic_score"
            values += (topic_id, topic_score)
        placeholders = ", ".join("?" for _ in values)
        cursor = self.connection.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", values)
        return Cluster(cursor.lastrowid, article["title"], at, at, vector, vector, vector, topic_id)

    def _save(self, table, cluster):
        self.connection.execute(
            f"UPDATE {table} SET first_at = ?, last_at = ?, vector_sum = ? WHERE id = ?",
            (cluster.first_at, cluster.last_at, vector_bytes(cluster.vector_sum), cluster.id),
        )


class ClusterWorker:
    def __init__(self, archive: Archive, settings: ClusteringSettings, embedder, *, labels=None,
                 topic_assignment="legacy"):
        if topic_assignment not in {"legacy", *STORY_RULES}:
            raise ValueError("Set OBS_TOPIC_ASSIGNMENT to legacy, evidence, anchor or near")
        self.archive = archive
        self.settings = settings
        self.embedder = embedder
        self.labels = labels
        self.topic_assignment = topic_assignment
        self.name_lexicon = None
        self.event_gap = timedelta(hours=settings.event_gap_hours)
        self.event_span = timedelta(days=settings.event_span_days)
        self.topic_gap = timedelta(days=settings.topic_gap_days)
        self.model = embedder.cache_key
        self.parameters = stable_json({
            "algorithm": ALGORITHM_REVISION, "model": json.loads(self.model), **asdict(settings),
        })
        self.configured_version = hashlib.sha256(self.parameters.encode("utf-8")).hexdigest()[:20]
        self.version = self.configured_version
        # Unione giornaliera per la vista del giorno: fuori dalla versione, perché
        # non tocca eventi né membership (observatory/event_merges.py).
        from .event_fusion import fusion_max_days, fusion_start
        from .event_merges import merge_threshold

        self.day_merge_threshold = merge_threshold()
        self.touched_days = set()
        # Fusione a giorno chiuso degli eventi uniti (observatory/event_fusion.py).
        self.fusion_from = fusion_start()
        fusion_max_days()  # Un valore non valido ferma l'avvio, non il primo giorno da fondere.
        if self.fusion_from is not None and self.day_merge_threshold is None:
            raise ValueError("Day fusion needs OBS_EVENT_DAY_MERGE: set both or leave OBS_EVENT_DAY_FUSION_FROM empty")

    def verify_active(self):
        with self.archive.transaction() as connection:
            self._resume_version(connection)

    def _resume_version(self, connection, *, record_cutover=False):
        self.version = self.configured_version
        active = get_state(connection, "active_clustering")
        if active in {None, self.version}:
            return active

        # Per il cambio della sola regola topic, continuiamo a usare gli ID
        # correnti e registriamo da quale evento valgono i nuovi parametri.
        key = f"topic_rule_cutover:{active}"
        cutover = get_state(connection, key)
        current = json.loads(self.parameters)
        if cutover is not None:
            if json.loads(cutover)["parameters"] != current:
                raise ValueError(VERSION_MISMATCH)
        else:
            row = connection.execute(
                "SELECT parameters FROM clustering_versions WHERE id = ?", (active,)
            ).fetchone()
            previous = json.loads(row["parameters"]) if row else {}
            event_keys = ("model", *(key for key in current if key.startswith("event_")))
            if previous.get("algorithm") != LEGACY_ALGORITHM_REVISION or any(
                previous.get(key) != current[key] for key in event_keys
            ):
                raise ValueError(VERSION_MISMATCH)
            if record_cutover:
                last_event = connection.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]
                set_state(connection, key, stable_json({
                    "after_event_id": last_event,
                    "activated_at": utc_text(utc_now()),
                    "parameters": current,
                }))
        self.version = active
        return active

    def _check_version(self, connection, previous=None):
        active = get_state(connection, "active_clustering")
        if active not in {None, previous, self.version}:
            raise ValueError(VERSION_MISMATCH)
        return active

    def process(self, *, rebuild=False):
        if rebuild and self.topic_assignment in STORY_RULES:
            raise ValueError("Evidence topic assignment is available for incremental clustering")
        with self.archive.transaction(write=True) as connection:
            if rebuild:
                self.version = self.configured_version
                previous = get_state(connection, "active_clustering")
            else:
                previous = self._resume_version(connection, record_cutover=True)
            connection.execute(
                """
                INSERT INTO clustering_versions (id, parameters, created_at)
                VALUES (?, ?, ?) ON CONFLICT(id) DO NOTHING
                """,
                (self.version, self.parameters, utc_text(utc_now())),
            )
            if not rebuild:
                set_default(connection, "active_clustering", self.version)
            if self.topic_assignment in STORY_RULES:
                from .topic_assignment import index_anchor_history, index_history, load_lexicon

                index_history(connection, self.version)
                if self.topic_assignment in ("anchor", "near"):
                    # Ricarichiamo le statistiche a ogni ciclo: una transazione
                    # annullata non lascia conteggi solo in memoria.
                    self.name_lexicon = load_lexicon(connection)
                    index_anchor_history(connection, self.version, self.name_lexicon)
                connection.execute(
                    "DELETE FROM story_topic_reviews WHERE expires_at < ?", (utc_text(utc_now()),),
                )

        assigned = 0
        while True:
            with self.archive.transaction() as connection:
                batch = self._pending(connection)
            if batch:
                vectors = self._vectors(batch)
                with self.archive.transaction(write=True) as connection:
                    self._check_version(connection, previous)
                    assigned += self._assign_batch(connection, batch, vectors)
                continue

            with self.archive.transaction(write=True) as connection:
                self._check_version(connection, previous)
                if self._pending(connection, limit=1):
                    continue  # Nel frattempo può essere finita un'altra acquisizione.
                set_state(connection, "active_clustering", self.version)
                connection.execute(
                    """
                    UPDATE clustering_versions
                    SET processed_through = COALESCE((SELECT MAX(id) FROM articles), 0)
                    WHERE id = ?
                    """,
                    (self.version,),
                )
                connection.execute(
                    "UPDATE acquisition_runs SET processed_at = ? WHERE processed_at IS NULL",
                    (utc_text(utc_now()),),
                )
                break
        cycle_days = set(self.touched_days)
        self.refresh_day_merges()
        self.fuse_closed_days(cycle_days)
        if self.labels is not None:
            self.labels.process(self.version)
        return assigned

    def refresh_day_merges(self, days=None):
        """Ricalcola event_merges per i giorni toccati dal ciclo (o per quelli indicati)."""
        if self.day_merge_threshold is None:
            return {}
        from .event_merges import refresh_day

        days = sorted(self.touched_days if days is None else days)
        counts = {}
        for day in days:
            try:
                with self.archive.transaction(write=True) as connection:
                    counts[day] = refresh_day(connection, self.version, day, self.model, self.day_merge_threshold)
            except Exception:
                # È solo uno strato di visualizzazione: un errore non deve fermare il ciclo.
                LOG.exception("Day merge refresh failed for %s", day)
        self.touched_days.difference_update(counts)
        return counts

    def fuse_closed_days(self, revisit=(), *, now=None):
        """Fonde gli eventi uniti dei giorni chiusi, se OBS_EVENT_DAY_FUSION_FROM è impostata."""
        if self.fusion_from is None:
            return []
        from .event_fusion import fuse_closed_days

        try:
            return fuse_closed_days(self.archive, self.version, self.model, self.day_merge_threshold,
                                    self.fusion_from, now=now, revisit=revisit)
        except Exception:
            # Ogni giorno è una transazione: un errore lascia il giorno com'era e
            # si riprova al ciclo successivo, senza fermare acquisizione ed etichette.
            LOG.exception("Day fusion failed")
            return []

    def _pending(self, connection, limit=BATCH_SIZE):
        # Gli ID crescono anche quando arriva un articolo pubblicato in passato.
        checkpoint, latest_id = connection.execute(
            """
            SELECT processed_through, COALESCE((SELECT MAX(id) FROM articles), 0)
            FROM clustering_versions WHERE id = ?
            """,
            (self.version,),
        ).fetchone()
        # Con una coda piccola la chiave primaria permette di saltare lo storico
        # e ordinare per data di pubblicazione solo gli articoli da elaborare.
        incremental = checkpoint > 0 and latest_id - checkpoint <= MAX_INCREMENTAL_ID_SPAN
        index_hint = "NOT INDEXED" if incremental else ""
        return connection.execute(
            f"""
            SELECT a.*, emb.vector
            FROM articles a {index_hint}
            LEFT JOIN embeddings emb ON emb.article_id = a.id AND emb.model = ?
            LEFT JOIN memberships m ON m.article_id = a.id AND m.version = ?
            WHERE a.id > ? AND m.article_id IS NULL ORDER BY a.published_at, a.id LIMIT ?
            """,
            (self.model, self.version, checkpoint, limit),
        ).fetchall()

    def _vectors(self, batch):
        missing = [row for row in batch if row["vector"] is None]
        if not missing:
            return {}
        # Ollama gira fuori dalla transazione di scrittura. Se è irraggiungibile,
        # gli articoli già acquisiti rimangono pronti per il tentativo successivo.
        texts = ["\n".join(filter(None, (row["title"], row["description"]))) for row in missing]
        values = self.embedder.embed(texts)
        if not isinstance(values, (list, np.ndarray)) or len(values) != len(missing):
            raise EmbeddingError("Embedding batch size does not match the articles")
        try:
            return {
                row["id"]: normalized(np.asarray(value, dtype=np.float32))
                for row, value in zip(missing, values)
            }
        except (ValueError, TypeError, OverflowError):
            raise EmbeddingError("Model returned an invalid embedding vector") from None

    def _assign_batch(self, connection, batch, vectors):
        model = connection.execute(
            "SELECT dimensions FROM embedding_models WHERE id = ?", (self.model,)
        ).fetchone()
        dimensions = model["dimensions"] if model else len(next(iter(vectors.values())))
        if any(len(vector) != dimensions for vector in vectors.values()):
            raise EmbeddingError("Embedding dimension changed. Set OBS_EMBEDDING_REVISION and recluster.")
        if model is None:
            connection.execute("INSERT INTO embedding_models VALUES (?, ?)", (self.model, dimensions))

        pool, previous_key = None, None
        assigned = 0
        queue_labels = label_runtime_ready(connection)
        for row in batch:
            article_id = row["id"]
            if not connection.execute(
                """
                SELECT 1 FROM articles a
                WHERE a.id = ? AND a.canonical_url = ? AND a.title = ?
                  AND NOT EXISTS (SELECT 1 FROM memberships WHERE article_id = a.id AND version = ?)
                """,
                (article_id, row["canonical_url"], row["title"], self.version),
            ).fetchone():
                continue  # Durante l'embedding l'articolo può essere stato rimosso o assegnato.
            vector = self._save_vector(connection, row, vectors)
            key = (row["publication_day"], row["language"])
            if key != previous_key:
                pool = Candidates(connection, self, *key)
                previous_key = key
            event, topics = pool.assign(row, vector)
            self.touched_days.add(row["publication_day"])
            if queue_labels:
                connection.execute("""
                    INSERT INTO pending_event_labels VALUES (?, ?)
                    ON CONFLICT(group_id) DO UPDATE SET last_article_id = excluded.last_article_id
                """, (event, article_id))
                connection.executemany("""
                    INSERT INTO pending_topic_labels VALUES (?, ?)
                    ON CONFLICT(group_id) DO UPDATE SET last_article_id = excluded.last_article_id
                """, ((topic, article_id) for topic in sorted(topics)))
            assigned += 1
        return assigned

    def _save_vector(self, connection, row, vectors):
        if row["vector"] is not None:
            return read_vector(row["vector"])
        vector = vectors[row["id"]]
        inserted = connection.execute(
            "INSERT INTO embeddings VALUES (?, ?, ?) ON CONFLICT(article_id, model) DO NOTHING",
            (row["id"], self.model, vector_bytes(vector)),
        ).rowcount
        if inserted:
            return vector
        cached = connection.execute(
            "SELECT vector FROM embeddings WHERE article_id = ? AND model = ?", (row["id"], self.model)
        ).fetchone()
        return read_vector(cached["vector"])

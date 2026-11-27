"""Inputs and chronological replay for the offline labeling experiment."""

import json
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path
from time import perf_counter

import numpy as np

from experiments.clustering.benchmark import article_nodes, event_groups, summarize_event
from experiments.clustering.dataset import frozen_corpus, readonly_uri
from experiments.clustering.embeddings import MODELS, MemoryMonitor, Ollama, memory_snapshot, read_cached_vectors
from experiments.clustering.replay import replay_events, replay_topics
from observatory.clustering import ClusteringSettings
from observatory.labels import (
    Headline, TagFeatures, class_tf_idf, clean_title, extract_terms, load_generic_labels,
    normalized_features, title_options, topic_terms, unit_vectors,
)
from observatory.models import parse_timestamp

MODEL = "snowflake-arctic-embed:33m"
FAMILY = "A"
HALF_HOUR = 1800
TOPIC_WINDOW = 28 * 24 * 3600
BATCH_SIZE = 8
RSS_LIMIT_KIB = 1536 * 1024
ROOT = Path(__file__).resolve().parents[1]


def resident_kib():
    with Path("/proc/self/status").open(encoding="utf-8") as status:
        return next(int(line.split()[1]) for line in status if line.startswith("VmRSS:"))


def runtime_path(name):
    directory = Path(os.environ[name]).resolve(strict=True)
    if not directory.is_relative_to(ROOT / "var" / "experiments") or directory == ROOT / "var" / "experiments":
        raise ValueError(f"{name} must be a private directory under var/experiments")
    return directory


def gold_replay_assignments(rows):
    """Preserve annotated events and supply a singleton for each topic-only article."""
    rows = list(rows)
    annotated = {event for _, event, _, _ in rows if event is not None}
    assignments = defaultdict(list)
    singletons = set()
    for article, event, topic, status in rows:
        if event is None and topic is not None and status == "reviewed_topic":
            event = f"topic-only-article:{article}"
            if event in annotated:
                raise ValueError("Synthetic gold event ID conflicts with an annotated event")
            singletons.add(event)
        if event is None:
            raise ValueError("A reviewed gold article is missing an event")
        assignments[article].append((event, topic))
    return dict(assignments), singletons


class Inputs:
    def __init__(self):
        self.directory = runtime_path("LABELS_RUN")
        self.benchmark = runtime_path("LABELS_BENCH")
        snapshot = Path(os.environ["LABELS_SNAPSHOT"]).resolve(strict=True)
        gold = Path(os.environ["LABELS_GOLD"]).resolve(strict=True)
        if any(path == ROOT / "var" / "pilot.sqlite3" or path.name == "pilot.sqlite3" for path in (snapshot, gold)):
            raise ValueError("For benchmark inputs, use the frozen snapshot and its offline gold")
        os.environ["BENCH_SNAPSHOT"] = str(snapshot)
        os.environ["BENCH_GOLD"] = str(gold)
        self.snapshot = snapshot
        self.articles, self.manifest = frozen_corpus(self.benchmark)
        calibration = json.loads((self.benchmark / "calibration.json").read_text(encoding="utf-8"))
        if calibration["input"] != self.manifest:
            raise ValueError("Clustering selection does not match the frozen corpus")
        self.settings = {level: row["settings"] for level, row in calibration["selections"][MODEL][FAMILY].items()}
        self.vectors = read_cached_vectors(self.benchmark, self.articles, MODEL)
        model_info, = (entry for entry in calibration["models"][MODEL] if entry["complete"])
        self.revision = model_info["revision"]
        self.cutoff = self.manifest["calibration_through"]
        with closing(sqlite3.connect(readonly_uri(snapshot), uri=True)) as db:
            self.publishers = {
                " ".join(name.split()).casefold() for name, in db.execute("SELECT name FROM publishers")
            }
            db.execute("ATTACH DATABASE ? AS gold", (readonly_uri(gold),))
            self.gold_assignments, self.gold_singletons = gold_replay_assignments(db.execute("""
                SELECT article_id, event_id, topic_id, status FROM gold.assignments
                WHERE status IN ('reviewed_event', 'reviewed_topic')
                ORDER BY article_id, event_id
            """))
        if self.gold_assignments.keys() != self.vectors.keys():
            raise ValueError("Gold memberships and the reviewed article set do not match")

    def calibration_articles(self):
        return [article for article in self.articles if article.publication_day <= self.cutoff]

    def predicted_assignments(self, articles):
        """Use the same two passes as clustering verification for family A."""
        settings = self.settings["events"]
        events, _, _ = replay_events(articles, self.vectors, ClusteringSettings(
            event_threshold=settings["threshold"],
            event_min_shared_terms=settings["terms"],
            event_semantic_override=settings["paraphrase"],
        ))
        nodes = article_nodes(articles, self.vectors)
        summaries = {event: summarize_event(event, members, nodes)
                     for event, members in event_groups(events).items()}
        topics, _ = replay_topics(summaries, self.settings["topics"], {a.id: a.title for a in articles})
        return {article: [(event, topics[event])] for article, event in events.items()}

    def title_inputs(self, articles):
        import spacy

        model = spacy.load("en_core_web_sm", exclude=["parser"])
        generic = load_generic_labels()
        headlines = {
            article.id: Headline(
                article.id, parse_timestamp(article.published_at),
                clean_title(article.title, self.publishers), self.vectors[article.id],
            )
            for article in articles
        }
        docs = model.pipe((headline.text for headline in headlines.values()), batch_size=64)
        terms = {
            identifier: extract_terms(doc, self.publishers, generic)
            for identifier, doc in zip(headlines, docs, strict=True)
        }
        return headlines, terms, generic | model.Defaults.stop_words


class TermEmbeddings:
    """Read or extend the term-only cache, using the verified article revision."""

    def __init__(self, inputs):
        self.inputs = inputs
        self.instruction, self.dimensions = MODELS[MODEL]
        self.key = (MODEL, inputs.revision, self.instruction)
        self.db = sqlite3.connect(inputs.directory / "terms.sqlite3")
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS term_vectors (
                model TEXT NOT NULL,
                revision TEXT NOT NULL,
                instruction TEXT NOT NULL,
                term TEXT NOT NULL,
                vector BLOB NOT NULL,
                PRIMARY KEY (model, revision, instruction, term)
            ) WITHOUT ROWID
        """)
        self.vectors = {}
        self.ollama = None
        self.computed = 0
        self.peak_combined_kib = 0
        self.last_combined_kib = None

    def close(self):
        self.db.close()

    def resolve(self, terms):
        self.last_combined_kib = None
        missing = sorted(set(terms) - self.vectors.keys())
        for start in range(0, len(missing), 400):
            part = missing[start:start + 400]
            placeholders = ",".join("?" for _ in part)
            for term, blob in self.db.execute(f"""
                SELECT term, vector FROM term_vectors
                WHERE model = ? AND revision = ? AND instruction = ? AND term IN ({placeholders})
            """, self.key + tuple(part)):
                vector = np.frombuffer(blob, dtype="<f4")
                if vector.shape != (self.dimensions,):
                    raise ValueError("Unexpected cached term embedding dimensions")
                self.vectors[term] = unit_vectors(vector)
        missing = [term for term in missing if term not in self.vectors]
        if missing:
            self.fill(missing)
        return self.vectors

    def fill(self, missing):
        if self.ollama is None:
            if "BENCH_OLLAMA_HOST" not in os.environ or "BENCH_OLLAMA_PID" not in os.environ:
                raise ValueError("Cache misses require the isolated Ollama host and PID")
            self.ollama = Ollama(self.inputs.benchmark)
            if self.ollama.revision(MODEL) != self.inputs.revision:
                raise ValueError("Experimental Ollama revision differs from the article cache")
        with MemoryMonitor(self.ollama.pid) as monitor:
            for start in range(0, len(missing), BATCH_SIZE):
                rss, other_runner = memory_snapshot(self.ollama.pid)
                if other_runner or monitor.other_runner or max(rss, monitor.peak_kib) > RSS_LIMIT_KIB:
                    raise ValueError("Ollama memory or single-model limit reached")
                batch = missing[start:start + BATCH_SIZE]
                response = self.ollama.request("embed", {
                    "model": MODEL,
                    "input": [self.instruction + term for term in batch],
                    "truncate": True,
                    "keep_alive": "15s",
                    "options": {"num_gpu": 0, "num_thread": 2},
                }, timeout=90)
                vectors = np.asarray(response["embeddings"], dtype=np.float32)
                if vectors.shape != (len(batch), self.dimensions):
                    raise ValueError("Unexpected term embedding dimensions")
                vectors = unit_vectors(vectors).astype("<f4")
                with self.db:
                    self.db.executemany("""
                        INSERT INTO term_vectors VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(model, revision, instruction, term) DO NOTHING
                    """, (self.key + (term, vector.tobytes())
                          for term, vector in zip(batch, vectors, strict=True)))
                self.vectors.update(zip(batch, (unit_vectors(vector) for vector in vectors), strict=True))
                self.computed += len(batch)
        self.peak_combined_kib = max(self.peak_combined_kib, monitor.peak_kib)
        self.last_combined_kib = monitor.peak_kib
        if monitor.other_runner or monitor.peak_kib > RSS_LIMIT_KIB:
            raise ValueError("Ollama memory or single-model limit reached")


@dataclass
class Group:
    members: dict = field(default_factory=dict)
    events: dict = field(default_factory=lambda: defaultdict(set))
    last_cycle: int = 0

    def add(self, article, cycle, event=None):
        self.members[article] = None
        self.last_cycle = cycle
        if event is not None:
            self.events[event].add(article)


class Groups:
    def __init__(self):
        self.events = {}
        self.topics = {}

    def add(self, articles, at, assignments):
        events, topics = set(), set()
        for article in articles:
            for event, topic in assignments[article.id]:
                if event is None:
                    raise ValueError("A replay article must have an event")
                self.events.setdefault(event, Group()).add(article.id, at)
                events.add(event)
                if topic is not None:
                    self.topics.setdefault(topic, Group()).add(article.id, at, event)
                    topics.add(topic)
        return events, topics


class Collection:
    def __init__(self):
        self.topics = {}
        self.frequencies = Counter()
        self.words = 0

    def discard(self, key):
        previous = self.topics.pop(key, None)
        if previous is not None:
            self.words -= previous.words
            for term, frequency in previous.counts.items():
                self.frequencies[term] -= frequency
                if self.frequencies[term] == 0:
                    del self.frequencies[term]

    def update(self, key, terms):
        self.discard(key)
        self.topics[key] = terms
        self.frequencies.update(terms.counts)
        self.words += terms.words

    def shortlist(self, key):
        specificity = class_tf_idf(self.topics[key], self.frequencies, self.words / len(self.topics))
        return specificity, tuple(sorted(specificity, key=lambda term: (-specificity[term], term))[:15])


@dataclass
class TopicFrame:
    count: int
    options: tuple
    shortlisted: tuple
    features: dict
    names: dict
    coverage: dict


@dataclass
class Frame:
    at: int
    events: dict
    topics: dict
    seconds: float
    python_rss_kib: int
    ollama_combined_peak_kib: int | None


def cycles(articles):
    def bucket(article):
        return int(parse_timestamp(article.published_at).timestamp()) // HALF_HOUR

    for block, batch in groupby(articles, key=bucket):
        yield (block + 1) * HALF_HOUR, tuple(batch)


def prepare_topics(keys, groups, collection, title_data, embeddings, seen=None):
    headlines, _, generic = title_data
    data = {}
    needed = set()
    for key in sorted(keys):
        group = groups.topics[key]
        specificity, shortlist = collection.shortlist(key)
        if seen is None:
            eligible = set(shortlist)
        else:
            seen[key].update(shortlist)
            eligible = seen[key] & collection.topics[key].counts.keys()
        needed.update(eligible)
        data[key] = (group, specificity, shortlist, sorted(eligible))
    vectors = embeddings.resolve(needed)
    frames = {}
    for key, (group, specificity, shortlist, eligible) in data.items():
        center, options = title_options([headlines[article] for article in group.members], generic)
        terms = collection.topics[key]
        features = {
            term: TagFeatures(float(vectors[term] @ center), terms.coverage.get(term, 0), specificity[term])
            for term in eligible
        }
        frames[key] = TopicFrame(
            len(group.events), options, shortlist, normalized_features(features, shortlist),
            terms.names, terms.coverage,
        )
    return frames


def build_frames(articles, assignments, title_data, embeddings):
    headlines, documents, generic = title_data
    groups, collection = Groups(), Collection()
    seen = defaultdict(set)
    frames = []
    for at, batch in cycles(articles):
        started = perf_counter()
        starting_rss = resident_kib()
        events, topics = groups.add(batch, at, assignments)
        for key in list(collection.topics):
            if groups.topics[key].last_cycle < at - TOPIC_WINDOW:
                collection.discard(key)
        for key in sorted(topics):
            group = groups.topics[key]
            collection.update(key, topic_terms({article: documents[article] for article in group.members}, group.events))
        event_options = {
            key: title_options([headlines[article] for article in groups.events[key].members], generic)[1]
            for key in sorted(events)
        }
        frames.append(Frame(
            at, event_options, prepare_topics(topics, groups, collection, title_data, embeddings, seen),
            perf_counter() - started, max(starting_rss, resident_kib()), embeddings.last_combined_kib,
        ))
    return frames, groups

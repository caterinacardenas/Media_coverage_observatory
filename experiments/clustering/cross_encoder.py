"""Score article pairs symmetrically with a local CPU cross-encoder."""

import resource
import sqlite3
import time
from contextlib import closing

import numpy as np

from .embeddings import MemoryMonitor, input_hash, sampled_articles


REVISION = "16ca3b00566e115c71bf39926bf87f68e60ca020"
MAX_LENGTH = 512
BATCH_SIZE = 8


def symmetric_scores(predict, pairs):
    ordered = [ordered_pair for left, right in pairs for ordered_pair in ((left, right), (right, left))]
    logits = np.asarray(predict(ordered), dtype=np.float32).reshape(-1)
    if logits.size != len(ordered) or not np.isfinite(logits).all():
        raise ValueError("Unexpected cross-encoder logits")
    probabilities = np.exp(-np.logaddexp(np.float32(0), -logits))
    return probabilities.reshape(-1, 2).mean(axis=1)


def open_pair_cache(path):
    db = sqlite3.connect(path)
    db.execute("""
        CREATE TABLE IF NOT EXISTS pair_scores (
            revision TEXT NOT NULL,
            max_length INTEGER NOT NULL,
            left_id INTEGER NOT NULL,
            right_id INTEGER NOT NULL,
            left_sha256 TEXT NOT NULL,
            right_sha256 TEXT NOT NULL,
            score REAL NOT NULL CHECK (score BETWEEN 0 AND 1),
            PRIMARY KEY (revision, max_length, left_id, right_id, left_sha256, right_sha256)
        ) WITHOUT ROWID
    """)
    return db


def cached_pair_scores(db, predict, pairs):
    keys, missing, scores = [], {}, {}
    for pair in pairs:
        left, right = sorted(pair, key=lambda article: article.id)
        key = (REVISION, MAX_LENGTH, left.id, right.id, input_hash(left), input_hash(right))
        keys.append(key)
        if key in missing or key in scores:
            continue
        row = db.execute("""
            SELECT score FROM pair_scores
            WHERE revision = ? AND max_length = ? AND left_id = ? AND right_id = ?
              AND left_sha256 = ? AND right_sha256 = ?
        """, key).fetchone()
        if row is None:
            missing[key] = (left.text, right.text)
        else:
            scores[key] = row[0]
    if missing:
        computed = symmetric_scores(predict, list(missing.values()))
        update = dict(zip(missing, (float(score) for score in computed), strict=True))
        with db:
            db.executemany("INSERT INTO pair_scores VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (key + (score,) for key, score in update.items()))
        scores.update(update)
    return [scores[key] for key in keys], len(missing)


class CrossScorer:
    def __init__(self, directory, articles, monitor):
        self.directory = directory
        self.articles = articles
        self.monitor = monitor
        self.db = open_pair_cache(directory / "cross-encoder.sqlite3")
        self.memo = {}
        self.model = None
        self.computed = 0

    def predict(self, ordered):
        if self.monitor.other_runner:
            raise RuntimeError("Ollama inference is active. Cross-encoder suspended.")
        if self.model is None:
            import torch
            from sentence_transformers import CrossEncoder

            torch.set_num_threads(2)
            self.model = CrossEncoder(
                str(self.directory / "minilm" / REVISION), device="cpu", max_length=MAX_LENGTH,
                activation_fn=torch.nn.Identity(), local_files_only=True,
            )
        return self.model.predict(ordered, batch_size=BATCH_SIZE, show_progress_bar=False)

    def collect(self, pairs):
        if self.monitor.other_runner:
            raise RuntimeError("Ollama inference is active. Cross-encoder suspended.")
        missing = sorted(set(pairs) - self.memo.keys())
        for start in range(0, len(missing), 64):
            block = missing[start:start + 64]
            articles = [(self.articles[left], self.articles[right]) for left, right in block]
            values, computed = cached_pair_scores(self.db, self.predict, articles)
            self.memo.update(zip(block, values, strict=True))
            self.computed += computed
        return self.memo

    def close(self):
        self.db.close()


def cost_probe(directory, calibration, count):
    if len(calibration) < 2 * count:
        raise ValueError("Not enough calibration articles for the cross-encoder probe")
    sample = sampled_articles(calibration, 2 * count)
    pairs = list(zip(sample[::2], sample[1::2], strict=True))
    computed = 0
    with MemoryMonitor(None) as monitor:
        if monitor.other_runner:
            raise RuntimeError("Ollama inference is active. Cross-encoder probe suspended.")
        started = time.perf_counter()
        import torch
        from sentence_transformers import CrossEncoder

        torch.set_num_threads(2)
        model = CrossEncoder(
            str(directory / "minilm" / REVISION), device="cpu", max_length=MAX_LENGTH,
            activation_fn=torch.nn.Identity(), local_files_only=True,
        )
        loaded = time.perf_counter()

        def predict(ordered):
            if monitor.other_runner:
                raise RuntimeError("Ollama inference started. Cross-encoder probe suspended.")
            return model.predict(ordered, batch_size=BATCH_SIZE, show_progress_bar=False)

        with closing(open_pair_cache(directory / "cross-encoder.sqlite3")) as db:
            for index in range(0, len(pairs), BATCH_SIZE // 2):
                _, new = cached_pair_scores(db, predict, pairs[index:index + BATCH_SIZE // 2])
                computed += new
        finished = time.perf_counter()
    if monitor.other_runner:
        raise RuntimeError("Ollama inference was detected. Cross-encoder probe suspended.")
    return {
        "revision": REVISION, "pairs": len(pairs), "pairs_computed": computed,
        "directional_predictions": 2 * computed,
        "initialization_seconds": loaded - started, "inference_seconds": finished - loaded,
        "pairs_per_second": computed / (finished - loaded),
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }

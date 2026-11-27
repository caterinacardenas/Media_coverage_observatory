"""Resumable, model-revision-specific embedding cache for experiments."""

import hashlib
import ipaddress
import json
import os
import resource
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import numpy as np


MODELS = {
    "snowflake-arctic-embed:33m": ("", 384),
    "mxbai-embed-large": ("", 1024),
    "embeddinggemma": ("task: clustering | query: ", 768),
}


class Ollama:
    def __init__(self, directory):
        self.url = os.environ["BENCH_OLLAMA_HOST"].rstrip("/")
        if "://" not in self.url:
            self.url = f"http://{self.url}"
        host = urlsplit(self.url)
        if host.scheme != "http" or not host.hostname or not ipaddress.ip_address(
            host.hostname
        ).is_loopback or not host.port or host.username or host.path:
            raise ValueError("BENCH_OLLAMA_HOST must specify a loopback IP and port")
        self.pid = int(os.environ["BENCH_OLLAMA_PID"])
        environ = dict(
            item.split(b"=", 1) for item in Path(f"/proc/{self.pid}/environ").read_bytes().split(b"\0")
            if b"=" in item
        )
        if (
            environ.get(b"OLLAMA_HOST") not in {self.url.encode(), host.netloc.encode()}
            or environ.get(b"OLLAMA_MODELS") != os.fsencode(directory / "ollama-models")
            or environ.get(b"OLLAMA_MAX_LOADED_MODELS") != b"1"
        ):
            raise ValueError("Ollama PID does not match the isolated benchmark server")

    def request(self, path, payload=None, timeout=10):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(self.url + "/api/" + path, data, {"Content-Type": "application/json"})
        with urlopen(request, timeout=timeout) as reply:
            return json.load(reply)

    def revision(self, model):
        tag = model if ":" in model else f"{model}:latest"
        installed = self.request("tags")["models"]
        for item in installed:
            if item["name"] == tag:
                return item["digest"]
        raise ValueError(f"{tag} is missing from the experimental Ollama server")


def memory_snapshot(server_pid):
    output = subprocess.check_output(
        ["ps", "-eo", "pid=,ppid=,rss=,comm="], text=True,
    )
    processes = []
    for line in output.splitlines():
        pid, parent, rss, command = line.split(maxsplit=3)
        processes.append((int(pid), int(parent), int(rss), command))
    children = {server_pid}
    previous_count = 0
    while previous_count != len(children):
        previous_count = len(children)
        children.update(pid for pid, parent, _, _ in processes if parent in children)
    total = sum(rss for pid, _, rss, _ in processes if pid in children or pid == os.getpid())
    other_runner = any(
        command in {"llama-server", "ollama_llama_se"}
        and pid not in children for pid, _, _, command in processes
    )
    return total, other_runner


class MemoryMonitor:
    def __init__(self, server_pid):
        self.server_pid = server_pid
        self.peak_kib = 0
        self.other_runner = False
        self.finished = Event()
        self.thread = Thread(target=self.poll, daemon=True)

    def sample(self):
        rss, other_runner = memory_snapshot(self.server_pid)
        self.peak_kib = max(self.peak_kib, rss)
        self.other_runner |= other_runner

    def poll(self):
        while not self.finished.wait(0.15):
            self.sample()

    def __enter__(self):
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.finished.set()
        self.thread.join()
        self.sample()


def open_cache(path):
    db = sqlite3.connect(path)
    db.execute("""
        CREATE TABLE IF NOT EXISTS embeddings (
            model TEXT NOT NULL,
            revision TEXT NOT NULL,
            instruction TEXT NOT NULL,
            article_id INTEGER NOT NULL,
            input_sha256 TEXT NOT NULL,
            vector BLOB NOT NULL,
            PRIMARY KEY (model, revision, instruction, article_id)
        ) WITHOUT ROWID
    """)
    return db


def input_hash(article):
    return hashlib.sha256(article.text.encode("utf-8")).hexdigest()


def sampled_articles(articles, count):
    ordered = sorted(articles, key=lambda article: (len(article.text), article.id))
    count = min(count, len(ordered))
    return [ordered[(2 * index + 1) * len(ordered) // (2 * count)] for index in range(count)]


def valid_cached_ids(db, key, articles, dimensions):
    hashes = {article.id: input_hash(article) for article in articles}
    cached = set()
    for article_id, digest, size in db.execute("""
        SELECT article_id, input_sha256, length(vector) FROM embeddings
        WHERE model = ? AND revision = ? AND instruction = ?
    """, key):
        if hashes.get(article_id) != digest or size != 4 * dimensions:
            raise ValueError(f"Unexpected article or embedding format in cache for article {article_id}")
        cached.add(article_id)
    return cached


def cache_status(directory, articles):
    path = directory / "embeddings.sqlite3"
    if not path.is_file():
        return {name: [] for name in MODELS}
    result = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        for name, (instruction, dimensions) in MODELS.items():
            revisions = db.execute("""
                SELECT DISTINCT revision FROM embeddings WHERE model = ? AND instruction = ?
                ORDER BY revision
            """, (name, instruction)).fetchall()
            result[name] = []
            for revision, in revisions:
                count = len(valid_cached_ids(db, (name, revision, instruction), articles, dimensions))
                result[name].append({
                    "revision": revision, "texts_cached": count, "expected_texts": len(articles),
                    "complete": count == len(articles),
                })
    return result


def read_cached_vectors(directory, articles, model):
    instruction, dimensions = MODELS[model]
    path = directory / "embeddings.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        revisions = [
            revision for revision, count in db.execute("""
                SELECT revision, COUNT(*) FROM embeddings WHERE model = ? AND instruction = ?
                GROUP BY revision
            """, (model, instruction))
            if count == len(articles)
        ]
        if len(revisions) != 1:
            raise ValueError(f"Expected one complete cache revision for {model}")
        key = (model, revisions[0], instruction)
        valid_cached_ids(db, key, articles, dimensions)
        return {
            article_id: np.frombuffer(vector, dtype="<f4")
            for article_id, vector in db.execute("""
                SELECT article_id, vector FROM embeddings
                WHERE model = ? AND revision = ? AND instruction = ?
            """, key)
        }


def embed_batch(db, ollama, key, dimensions, batch, timeout, threads):
    model, _, instruction = key
    response = ollama.request("embed", {
        "model": model,
        "input": [instruction + article.text for article in batch],
        "truncate": True,
        "keep_alive": "15s",
        "options": {"num_gpu": 0, "num_thread": threads},
    }, timeout=timeout)
    values = np.asarray(response["embeddings"], dtype="<f4")
    if values.shape != (len(batch), dimensions) or not np.isfinite(values).all():
        raise ValueError("Ollama returned unexpected or non-finite vectors")
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        raise ValueError("Ollama returned a vector with an invalid norm")
    values /= norms
    with db:
        db.executemany(
            "INSERT INTO embeddings VALUES (?, ?, ?, ?, ?, ?)",
            (key + (article.id, input_hash(article), vector.tobytes())
             for article, vector in zip(batch, values, strict=True)),
        )
    return response.get("load_duration", 0) / 1e9


def embed(
    directory, articles, model, measure_first, batch_size, threads, deadline,
    *, sample_only=False, rss_limit_mib=2048,
):
    ollama = Ollama(directory)
    instruction, dimensions = MODELS[model]
    revision = ollama.revision(model)
    version = ollama.request("version")["version"]
    key = (model, revision, instruction)
    obtained = 0
    details = []
    peak_kib = 0
    pilot = sampled_articles(articles, measure_first)
    pilot_ids = {article.id for article in pilot}
    groups = [("sample", pilot)]
    if not sample_only:
        groups.append(("remaining", [article for article in articles if article.id not in pilot_ids]))
    with closing(open_cache(directory / "embeddings.sqlite3")) as db:
        cached = valid_cached_ids(db, key, articles, dimensions)
        for stage, group in groups:
            missing = [article for article in group if article.id not in cached]
            if not missing:
                continue
            started = time.perf_counter()
            next_progress = started + 60
            count = 0
            load_seconds = 0.0
            with MemoryMonitor(ollama.pid) as monitor:
                for index in range(0, len(missing), batch_size):
                    if monitor.other_runner:
                        raise RuntimeError("Another Ollama runner is active. Embedding suspended.")
                    if monitor.peak_kib > rss_limit_mib * 1024:
                        raise RuntimeError(f"The embedding process tree exceeded {rss_limit_mib} MiB RSS")
                    remaining = deadline - time.time() if deadline else 180
                    if remaining < 10:
                        break
                    batch = missing[index:index + batch_size]
                    load_seconds += embed_batch(
                        db, ollama, key, dimensions, batch, min(180, remaining), threads,
                    )
                    count += len(batch)
                    now = time.perf_counter()
                    if now >= next_progress:
                        print(json.dumps({
                            "model": model, "stage": stage, "texts_computed": count,
                            "texts_per_second": count / (now - started),
                            "peak_combined_rss_kib": monitor.peak_kib,
                        }), flush=True)
                        next_progress = now + 60
            seconds = time.perf_counter() - started
            obtained += count
            peak_kib = max(peak_kib, monitor.peak_kib)
            details.append({
                "stage": stage, "texts": count, "seconds": seconds,
                "texts_per_second": count / seconds, "load_seconds": load_seconds,
                "peak_combined_rss_kib": monitor.peak_kib,
            })
            print(json.dumps(details[-1]), flush=True)
            if monitor.other_runner:
                raise RuntimeError("Another Ollama runner was detected. Embedding suspended.")
        cached = valid_cached_ids(db, key, articles, dimensions)
    return {
        "model": model, "revision": revision, "instruction": instruction, "ollama": version,
        "dimensions": dimensions, "batch_size": batch_size, "threads": threads,
        "rss_limit_mib": rss_limit_mib,
        "texts_computed": obtained,
        "texts_cached": len(cached), "expected_texts": len(articles), "stages": details,
        "sample_complete": pilot_ids <= cached,
        "complete": len(cached) == len(articles), "peak_combined_rss_kib": peak_kib,
        "peak_client_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }

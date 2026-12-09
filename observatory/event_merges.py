"""Unione giornaliera degli eventi per la vista del giorno.

Il matcher confronta un articolo con il primo articolo dell'evento e con la
media corrente, nell'ordine di arrivo. Lo stesso fatto finisce così spesso in
più eventi. A fine ciclo confrontiamo gli eventi interi di ciascun giorno: due
eventi dello stesso giorno e della stessa lingua sono la stessa storia se i loro
articoli di quel giorno hanno centroidi con coseno >= soglia e i titoli
condividono almeno una parola informativa. Due gruppi si uniscono solo se
restano vicini anche nel loro insieme, e gli eventi fatti solo di live blog o
riepiloghi di più partite non si uniscono a nulla.

Per il giorno in corso è solo uno strato di lettura: memberships, eventi, topic
ed etichette non cambiano. La tabella event_merges dice, per versione e giorno,
in quale evento rappresentativo confluisce ogni evento unito. A giorno chiuso
observatory/event_fusion.py può fondere davvero gli eventi uniti
(OBS_EVENT_DAY_FUSION_FROM). Esperimento e taratura (0.88) in
REGISTRO_ESPERIMENTI.md, 9 dicembre 2026.
"""

import os
import re
from collections import defaultdict

import numpy as np

from .clustering import read_vector, title_terms

MERGE_ENV = "OBS_EVENT_DAY_MERGE"
# Live blog e riepiloghi parlano di più fatti insieme: nel live del 6 dicembre un
# "Premier League LIVE" univa partite diverse in una sola storia di 19 eventi.
# Un evento fatto solo di pagine così resta da solo e non fa da ponte.
MULTI_STORY_TITLE = re.compile(
    r"\blive\b|\band more\b|matchday|round-?up|as it happened|talking points|predictions", re.IGNORECASE,
)


def merge_threshold():
    """Soglia da OBS_EVENT_DAY_MERGE; None se la funzione è spenta (valore vuoto o 0)."""
    value = os.getenv(MERGE_ENV, "").strip()
    if value in {"", "0"}:
        return None
    threshold = float(value)
    if not 0 < threshold <= 1:
        raise ValueError(f"Set {MERGE_ENV} to a similarity between 0 and 1, or 0 to disable")
    return threshold


def merges_ready(connection):
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'event_merges'"
    ).fetchone() is not None


def day_groups(rows, threshold, min_shared_terms=1):
    """rows: (event_id, language, title, publisher_id, vector) degli articoli di un giorno.

    Restituisce {event_id: (story_id, score)} per gli eventi uniti a un altro.
    Il rappresentante è l'evento con più testate, a parità più articoli e ID minore.
    """
    sums, terms, outlets, articles, language = {}, defaultdict(set), defaultdict(set), defaultdict(int), {}
    single_story = defaultdict(bool)
    for event_id, event_language, title, publisher, vector in rows:
        vector = np.asarray(vector, dtype=np.float64)
        sums[event_id] = sums[event_id] + vector if event_id in sums else vector.copy()
        terms[event_id] |= title_terms(title)
        outlets[event_id].add(publisher)
        articles[event_id] += 1
        language[event_id] = event_language
        single_story[event_id] |= not MULTI_STORY_TITLE.search(title)
    parent = {event_id: event_id for event_id in sums}
    group_sums = {event_id: vector.copy() for event_id, vector in sums.items()}
    best = {}

    def root(event_id):
        while parent[event_id] != event_id:
            parent[event_id] = parent[parent[event_id]]
            event_id = parent[event_id]
        return event_id

    by_language = defaultdict(list)
    for event_id in sorted(sums):
        by_language[language[event_id]].append(event_id)
    for events in by_language.values():
        if len(events) < 2:
            continue
        matrix = np.stack([sums[event_id] / np.linalg.norm(sums[event_id]) for event_id in events])
        scores = matrix @ matrix.T
        rows_, columns = np.nonzero(np.triu(scores, 1) >= threshold)
        # Coppie dalla più simile; un'unione vale solo se i due gruppi già formati
        # restano vicini fra loro (niente catene di somiglianze parziali).
        for k in np.argsort(-scores[rows_, columns], kind="stable"):
            left, right = events[rows_[k]], events[columns[k]]
            if len(terms[left] & terms[right]) < min_shared_terms:
                continue
            if not (single_story[left] and single_story[right]):
                continue
            left_root, right_root = root(left), root(right)
            if left_root == right_root:
                continue
            a, b = group_sums[left_root], group_sums[right_root]
            if float(a @ b) / (np.linalg.norm(a) * np.linalg.norm(b)) < threshold:
                continue
            score = float(scores[rows_[k], columns[k]])
            for event_id in (left, right):
                best[event_id] = max(best.get(event_id, 0.0), score)
            parent[left_root] = right_root
            group_sums[right_root] = b + a

    members = defaultdict(list)
    for event_id in sums:
        members[root(event_id)].append(event_id)
    merged = {}
    for group in members.values():
        if len(group) < 2:
            continue
        story = min(group, key=lambda event_id: (-len(outlets[event_id]), -articles[event_id], event_id))
        for event_id in group:
            if event_id != story:
                merged[event_id] = (story, best[event_id])
    return merged


def day_rows(connection, version, day, model):
    """Righe per day_groups: gli articoli del giorno con il loro evento e il vettore."""
    rows = connection.execute(
        """
        SELECT m.event_id, a.language, a.title, a.publisher_id, emb.vector
        FROM articles a
        JOIN memberships m ON m.article_id = a.id AND m.version = ?
        JOIN embeddings emb ON emb.article_id = a.id AND emb.model = ?
        WHERE a.publication_day = ?
        """,
        (version, model, day),
    ).fetchall()
    return [(row[0], row[1], row[2], row[3], read_vector(row[4])) for row in rows]


def refresh_day(connection, version, day, model, threshold, min_shared_terms=1):
    """Ricalcola le unioni di un giorno. Restituisce il numero di eventi uniti."""
    merged = day_groups(day_rows(connection, version, day, model), threshold, min_shared_terms)
    connection.execute("DELETE FROM event_merges WHERE version = ? AND day = ?", (version, day))
    connection.executemany(
        "INSERT INTO event_merges (version, day, event_id, story_id, score) VALUES (?, ?, ?, ?, ?)",
        ((version, day, event_id, story, score) for event_id, (story, score) in sorted(merged.items())),
    )
    return len(merged)


def story_events(connection, version, event_id):
    """Eventi uniti nella storia rappresentata da event_id, in qualunque giorno."""
    if not merges_ready(connection):
        return []
    return [
        row[0] for row in connection.execute(
            "SELECT DISTINCT event_id FROM event_merges WHERE version = ? AND story_id = ? ORDER BY event_id",
            (version, event_id),
        )
    ]


def merged_into(connection, version, event_id):
    """Giorni in cui event_id è confluito in un'altra storia: [(day, story_id)]."""
    if not merges_ready(connection):
        return []
    return connection.execute(
        "SELECT day, story_id FROM event_merges WHERE version = ? AND event_id = ? ORDER BY day",
        (version, event_id),
    ).fetchall()

"""Fusione a giorno chiuso degli eventi uniti dalla vista del giorno.

Decisione del 9 dicembre 2026: un evento è la storia del giorno. L'unione
giornaliera (observatory/event_merges.py) conta come una storia gli eventi dello
stesso giorno che il matcher ha diviso, ma solo nella classifica: eventi e topic
restano separati. Quando un giorno è chiuso, questo modulo rende l'unione reale:

- per ogni gruppo unito resta l'evento con più articoli (a parità, il più vecchio),
  con il suo topic;
- un evento si fonde solo se l'evento risultante copre al massimo
  OBS_EVENT_DAY_FUSION_MAX_DAYS giorni di calendario a Roma (predefinito 3): le
  storie lunghe restano eventi distinti, collegati dal topic;
- gli altri eventi del gruppo gli cedono tutti i loro articoli, anche quelli di
  altri giorni, e vengono eliminati;
- ogni fusione è registrata in event_fusions con gli articoli spostati, l'evento
  e il topic di prima, per controllo e ripristino;
- evento, topic toccati ed etichette vengono ricalcolati come nella pulizia.

Il giorno in corso continua a usare event_merges. Un giorno si considera chiuso
quando a Roma è passata la sua mezzanotte più OBS_EVENT_DAY_FUSION_DELAY_HOURS.
La fusione parte solo dal giorno indicato in OBS_EVENT_DAY_FUSION_FROM: i giorni
precedenti si fondono solo con il comando fuse-days, su decisione dell'operatore.
"""

import json
import logging
import os
from collections import defaultdict
from datetime import date, timedelta

from .archive import get_state, set_state
from .cleanup import _refresh_event, _refresh_labels, _refresh_topic
from .event_merges import day_groups, day_rows, refresh_day
from .models import ROME, days_between, parse_timestamp, utc_now, utc_text

LOG = logging.getLogger(__name__)
FUSION_ENV = "OBS_EVENT_DAY_FUSION_FROM"
DELAY_ENV = "OBS_EVENT_DAY_FUSION_DELAY_HOURS"
DEFAULT_DELAY_HOURS = 6
MAX_DAYS_ENV = "OBS_EVENT_DAY_FUSION_MAX_DAYS"
DEFAULT_MAX_DAYS = 3
# Variante in prova: un evento che il limite di durata tiene separato passa almeno
# nel topic dell'evento che sarebbe rimasto (registrato in event_topic_moves).
RETOPIC_ENV = "OBS_EVENT_DAY_FUSION_RETOPIC"


def fusion_start():
    """Primo giorno da fondere, da OBS_EVENT_DAY_FUSION_FROM; None se la fusione è spenta."""
    value = os.getenv(FUSION_ENV, "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Set {FUSION_ENV} to a day such as 2026-12-10, or leave it empty to disable") from None


def fusion_delay():
    value = os.getenv(DELAY_ENV, "").strip()
    hours = int(value) if value else DEFAULT_DELAY_HOURS
    if not 0 <= hours <= 72:
        raise ValueError(f"Set {DELAY_ENV} to a number of hours between 0 and 72")
    return timedelta(hours=hours)


def fusion_max_days():
    value = os.getenv(MAX_DAYS_ENV, "").strip()
    days = int(value) if value else DEFAULT_MAX_DAYS
    if not 1 <= days <= 365:
        raise ValueError(f"Set {MAX_DAYS_ENV} to a number of days between 1 and 365")
    return days


def fusion_retopic():
    value = os.getenv(RETOPIC_ENV, "0").strip()
    if value not in {"0", "1"}:
        raise ValueError(f"Set {RETOPIC_ENV} to 0 or 1")
    return value == "1"


def span_days(first_at, last_at):
    """Giorni di calendario a Roma coperti da un evento, estremi compresi."""
    return (parse_timestamp(last_at).astimezone(ROME).date()
            - parse_timestamp(first_at).astimezone(ROME).date()).days + 1


def last_closed_day(now, delay):
    """Ultimo giorno civile di Roma la cui mezzanotte finale è passata da almeno delay."""
    return (now - delay).astimezone(ROME).date() - timedelta(days=1)


def state_key(version):
    return f"event_fusion_through:{version}"


def fusion_ready(connection):
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'event_fusions'"
    ).fetchone() is not None


def fused_into(connection, event_id):
    """Evento che oggi contiene event_id, seguendo le fusioni successive; None se non è stato fuso."""
    if not fusion_ready(connection):
        return None
    current, seen = event_id, set()
    while current not in seen:
        seen.add(current)
        row = connection.execute(
            "SELECT story_id FROM event_fusions WHERE event_id = ? ORDER BY id DESC LIMIT 1", (current,),
        ).fetchone()
        if row is None:
            break
        current = row[0]
        if connection.execute("SELECT 1 FROM events WHERE id = ?", (current,)).fetchone():
            return current
    return None


def plan_day(connection, version, day, model, threshold, max_days=None):
    """Gruppi di un giorno: [(survivor, [(absorbed, score)], [(kept_apart, score)])], senza modificare nulla.

    Gli eventi assorbiti si aggiungono dal più simile; uno che porterebbe l'evento
    oltre max_days giorni resta separato (kept_apart) e resta unito solo nella
    vista del giorno, salvo la variante che lo sposta nel topic del sopravvissuto.
    """
    max_days = fusion_max_days() if max_days is None else max_days
    merged = day_groups(day_rows(connection, version, day, model), threshold)
    if not merged:
        return []
    groups = defaultdict(list)
    for event_id, (story, score) in merged.items():
        groups[story].append((event_id, score))
    members = sorted({event for event in merged} | set(groups))
    sizes = dict(connection.execute(
        f"""
        SELECT event_id, COUNT(*) FROM memberships
        WHERE version = ? AND event_id IN ({", ".join("?" for _ in members)})
        GROUP BY event_id
        """,
        (version, *members),
    ).fetchall())
    spans = {row[0]: (row[1], row[2]) for row in connection.execute(
        f"SELECT id, first_at, last_at FROM events WHERE id IN ({', '.join('?' for _ in members)})", members,
    )}
    plan = []
    for story, joined in sorted(groups.items()):
        scores = dict(joined)
        scores[story] = max(scores.values())
        survivor = min(scores, key=lambda event: (-sizes.get(event, 0), event))
        first, last = spans[survivor]
        absorbed, apart = [], []
        for event, score in sorted(scores.items(), key=lambda item: (-item[1], item[0])):
            if event == survivor:
                continue
            low, high = min(first, spans[event][0]), max(last, spans[event][1])
            if span_days(low, high) > max_days:
                apart.append((event, score))
                continue
            first, last = low, high
            absorbed.append((event, score))
        plan.append((survivor, sorted(absorbed), sorted(apart)))
    return plan


def fuse_day(connection, version, day, model, threshold, *, dry_run=False, max_days=None, retopic=None):
    """Fonde gli eventi uniti di un giorno. Restituisce i conteggi della fusione."""
    retopic = fusion_retopic() if retopic is None else retopic
    plan = [group for group in plan_day(connection, version, day, model, threshold, max_days)
            if group[1] or (retopic and group[2])]
    stats = {"day": day, "groups": sum(bool(group[1]) for group in plan), "events_absorbed": 0, "articles_moved": 0,
             "topics_changed": 0, "topics_removed": 0, "kept_apart": 0, "topic_moves": 0}
    if not plan:
        return stats
    fused_at = utc_text(utc_now())
    survivors, topics, days = set(), set(), {day}
    for survivor, absorbed, apart in plan:
        story_topic = connection.execute("SELECT topic_id FROM events WHERE id = ?", (survivor,)).fetchone()[0]
        survivors.add(survivor)
        topics.add(story_topic)
        stats["kept_apart"] += len(apart)
        for event_id, score in apart if retopic else ():
            source = connection.execute("SELECT topic_id FROM events WHERE id = ?", (event_id,)).fetchone()[0]
            if source == story_topic:
                continue
            connection.execute(
                """
                INSERT INTO event_topic_moves (version, day, event_id, story_id, score, topic_id, story_topic_id, moved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (version, day, event_id, survivor, score, source, story_topic, fused_at),
            )
            connection.execute("UPDATE events SET topic_id = ? WHERE id = ?", (story_topic, event_id))
            survivors.add(event_id)
            topics.add(source)
            stats["topic_moves"] += 1
        for event_id, score in absorbed:
            event = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            articles = connection.execute(
                """
                SELECT m.article_id, a.publication_day FROM memberships m JOIN articles a ON a.id = m.article_id
                WHERE m.event_id = ? AND m.version = ? ORDER BY m.article_id
                """,
                (event_id, version),
            ).fetchall()
            stats["events_absorbed"] += 1
            stats["articles_moved"] += len(articles)
            stats["topics_changed"] += event["topic_id"] != story_topic
            topics.add(event["topic_id"])
            days.update(row[1] for row in articles)
            connection.execute(
                """
                INSERT INTO event_fusions (
                    version, day, event_id, story_id, score, topic_id, story_topic_id, label, first_at, last_at,
                    topic_score, anchor, article_ids, fused_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    version, day, event_id, survivor, score, event["topic_id"], story_topic, event["label"],
                    event["first_at"], event["last_at"], event["topic_score"], event["anchor"],
                    json.dumps([row[0] for row in articles]), fused_at,
                ),
            )
            connection.execute(
                "UPDATE memberships SET event_id = ? WHERE event_id = ? AND version = ?",
                (survivor, event_id, version),
            )
            # I riferimenti ad altri eventi passano all'evento che resta; quelli che
            # sarebbero duplicati spariscono con l'evento eliminato.
            connection.execute(
                "UPDATE story_near_links SET near_event_id = ? WHERE near_event_id = ?", (survivor, event_id),
            )
            connection.execute(
                "UPDATE OR IGNORE story_topic_watches SET prior_event_id = ? WHERE prior_event_id = ?",
                (survivor, event_id),
            )
            connection.execute("DELETE FROM events WHERE id = ?", (event_id,))
        if not absorbed:
            continue
        connection.execute("DELETE FROM story_near_links WHERE event_id = ? AND near_event_id = ?", (survivor, survivor))
        connection.execute("DELETE FROM story_topic_watches WHERE event_id = ? AND prior_event_id = ?", (survivor, survivor))
        _refresh_event(connection, survivor)
    for topic in sorted(topics):
        _refresh_topic(connection, topic)
    remaining = {
        row[0] for row in connection.execute(
            f"SELECT id FROM topics WHERE id IN ({', '.join('?' for _ in topics)})", tuple(sorted(topics)),
        )
    }
    stats["topics_removed"] = len(topics - remaining)
    _refresh_labels(connection, sorted(survivors), sorted(remaining))
    for touched in sorted(days):
        refresh_day(connection, version, touched, model, threshold)
    if dry_run:
        connection.rollback()
    return stats


def fuse_closed_days(archive, version, model, threshold, start, *, now=None, delay=None, revisit=()):
    """Fonde i giorni chiusi non ancora fusi da start in poi, più quelli già fusi in revisit.

    revisit raccoglie i giorni chiusi che hanno ricevuto articoli in ritardo: una
    nuova fusione li riallinea. Ogni giorno è una transazione a sé.
    """
    last = last_closed_day(now or utc_now(), fusion_delay() if delay is None else delay)
    with archive.transaction() as connection:
        saved = get_state(connection, state_key(version))
    saved = json.loads(saved) if saved else {}
    # Se il giorno di partenza cambia, si riparte da lì: i giorni già fusi non cambiano più.
    through = (date.fromisoformat(saved["through"]) if saved.get("from") == start.isoformat()
               else start - timedelta(days=1))
    pending = [day for day in days_between(max(start, through + timedelta(days=1)), last)]
    late = sorted({date.fromisoformat(day) for day in revisit} - set(pending))
    late = [day for day in late if start <= day <= min(through, last)]
    results = []
    for day in [*late, *pending]:
        with archive.transaction(write=True) as connection:
            stats = fuse_day(connection, version, day.isoformat(), model, threshold)
            if day > through:
                set_state(connection, state_key(version),
                          json.dumps({"from": start.isoformat(), "through": day.isoformat()}))
        LOG.info("Day fusion %s: %d events absorbed into %d groups, %d articles moved, %d topics changed",
                 day, stats["events_absorbed"], stats["groups"], stats["articles_moved"], stats["topics_changed"])
        results.append(stats)
    return results

"""Run both topic rules over two event streams with as-of scoring."""

from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import timedelta
import json
import random
from time import perf_counter

from observatory.clustering import Cluster
from observatory.models import ROME, day_start, parse_timestamp, utc_text
from observatory.story_evidence import extract_evidence
from .replay import EventReplay
from .retrieval_metrics import RetrievalMetrics
from .story_anchors import NameLexicon, episode_facts
from .story_replay import AnchorTopics, Development, EvidenceTopics, LiveTopics, NearTopics
from .story_score import dashboard_score, gold_stories, primary_bins, snapshot_metrics
from .story_titles import StoryTitles


class TopicStream:
    def __init__(self, mode, settings, dimensions, rules, options):
        self.mode = mode
        self.developments = {}
        self.event_ids = {}
        self.event_for = {}
        self.gold_seen = defaultdict(set)
        self.gold_by_event = defaultdict(set)
        self.rules = []
        self.seconds = Counter()
        self.outcomes = defaultdict(Counter)
        self.statuses = defaultdict(Counter)
        if "live" in rules:
            self.rules.append(LiveTopics(settings))
        base = {k: v for k, v in options.items() if not k.startswith(("anchor_", "near_"))}
        anchored = {k: v for k, v in options.items() if not k.startswith("near_")}
        if "evidence" in rules:
            self.rules.append(EvidenceTopics(settings, dimensions, **base))
        if "evidence_anchor" in rules:
            self.rules.append(AnchorTopics(settings, dimensions, **anchored))
        if "evidence_near" in rules:
            self.rules.append(NearTopics(settings, dimensions, **anchored))
        self.retrieval = None
        if "evidence_expanded" in rules:
            self.rules.append(EvidenceTopics(settings, dimensions, distinct_topics=True, **base))
            self.retrieval = RetrievalMetrics([rule.name for rule in self.rules], options, settings)

    def earlier(self, event, assignments):
        return {
            assignments[member]
            for topic, gold_event in self.gold_by_event[event]
            for member, prior_gold in self.gold_seen[topic]
            if member < event and prior_gold != gold_event and member in assignments
        }

    def _record(self, rule, decisions, now, audit, article_id=None):
        for decision in decisions:
            if self.retrieval is not None:
                self.retrieval.observe(rule, decision)
            self.statuses[rule.name][decision["status"]] += 1
            self.outcomes[rule.name].update(
                item["outcome"] for item in decision.get("correct_earlier_topics", ())
            )
            audit({
                "at": utc_text(now), "event_input": self.mode, "rule": rule.name,
                "incoming_article": article_id, **decision,
            })

    def advance(self, now, audit):
        if self.retrieval is not None:
            self.retrieval.advance(now, self.rules)
        for rule in self.rules:
            if isinstance(rule, EvidenceTopics):
                self._record(rule, rule.advance(now), now, audit)

    def add(self, article, vector, predicted, reference, facts, audit, anchors=frozenset(), episode=None):
        gold = reference.events.get(article.id)
        key = ("gold", gold) if self.mode == "gold" and gold is not None else ("predicted", predicted)
        identifier = self.event_ids.get(key)
        old_center = None
        if identifier is None:
            identifier = len(self.developments) + 1
            self.event_ids[key] = identifier
            at = article.published_at
            event = Development(identifier, article.language, article.seen_at,
                                Cluster(identifier, article.title, at, at, vector, vector, vector))
            self.developments[identifier] = event
        else:
            event = self.developments[identifier]
            old_center = event.cluster.centroid
            event.cluster.add(vector, article.published_at)
        event.articles.append(article.id)
        event.anchors.update(anchors)
        if episode:
            event.matchups.update(episode[0])
            event.scores.update(episode[1])
        self.event_for[article.id] = identifier
        topic = reference.topics.get(article.id)
        if topic is not None and gold is not None:
            self.gold_seen[topic].add((identifier, gold))
            self.gold_by_event[identifier].add((topic, gold))
        if old_center is None and self.retrieval is not None:
            self.retrieval.register(event, article, gold, topic, self.gold_seen, self.developments)
        new_facts = event.add_evidence(facts)
        for rule in self.rules:
            started = perf_counter()
            if isinstance(rule, EvidenceTopics):
                decisions = rule.apply(event, new_facts, article.seen_at, self.earlier)
            else:
                decisions = rule.apply(event, article, vector, old_center, self.earlier)
            self.seconds[rule.name] += perf_counter() - started
            self._record(rule, decisions, article.seen_at, audit, article.id)

    def snapshot(self, articles, reference, bins, gold, labels):
        results = {}
        for rule in self.rules:
            topics = {
                identifier: rule.assignments[event] for identifier, event in self.event_for.items()
            }
            titles = {}
            start, end = bins[0].isoformat(), bins[-1].isoformat()
            in_window = {topics[i] for i in topics if start <= articles[i].publication_day <= end}
            for language_topics in rule.topics.values():
                for topic, story in language_topics.items():
                    if topic not in in_window:
                        continue
                    developments = [self.developments[event].articles for event in sorted(story.events)]
                    members = [i for event in developments for i in event]
                    title_key = (self.mode, rule.name, topic)
                    titles[topic] = (
                        labels.evidence_title(title_key, developments, members)
                        if isinstance(rule, EvidenceTopics) else labels.live(title_key, members)
                    )
            results[rule.name] = {
                **({"retrieval": self.retrieval.summary(rule.name)} if self.retrieval else {}),
                **snapshot_metrics(reference, topics, self.event_for),
                "dashboard": dashboard_score(articles, self.event_for, topics, titles, gold, reference, bins),
                "topic_status_counts": dict(self.statuses[rule.name]),
                "earlier_topic_outcomes": dict(self.outcomes[rule.name]),
                "pending_events": len(rule.pending) if isinstance(rule, EvidenceTopics) else 0,
            }
        return results


def saved_times(ordered):
    """Fixed civil-day cutoffs plus the timestamp of the last scored arrival."""
    arrivals = [article.seen_at for article in ordered if article.scored]
    if not arrivals:
        raise ValueError("No scored articles in replay")
    end = max(arrivals)
    day = min(arrivals).astimezone(ROME).date()
    checkpoints = []
    while (cutoff := day_start(day + timedelta(days=1)) - timedelta(microseconds=1)) < end:
        checkpoints.append(cutoff)
        day += timedelta(days=1)
    return checkpoints + [end]


def _title_pairs(articles, visible, gold, reference, labels, timestamp, rng, sequence):
    pairs, keys = [], []
    by_topic = defaultdict(list)
    for identifier in visible:
        if identifier in reference.topics:
            by_topic[reference.topics[identifier]].append(identifier)
    for story in gold:
        members = by_topic[story]
        events = defaultdict(list)
        for identifier in members:
            if identifier in reference.events:
                events[reference.events[identifier]].append(identifier)
        titles = [
            ("live", labels.live(("review", "live", story), members)),
            ("evidence", labels.evidence_title(("review", "evidence", story), list(events.values()), members)),
        ]
        rng.shuffle(titles)
        sequence += 1
        identifier = f"title-{sequence:04d}"
        pairs.append({
            "id": identifier, "snapshot": timestamp, "articles_seen": len(members),
            "development_headlines": [articles[ids[0]].title for ids in events.values()]
                or [articles[members[0]].title],
            "A": titles[0][1].text, "B": titles[1][1].text,
        })
        keys.append({
            "id": identifier, "gold_topic": story,
            "A": {"rule": titles[0][0], "method": titles[0][1].method},
            "B": {"rule": titles[1][0], "method": titles[1][1].method},
        })
    return pairs, keys, sequence


def run_replay(ordered, vectors, reference, settings, rules, checkpoints, audit, *,
               options, live_label, title_seed, progress=None, retrieval_audit=None):
    if not ordered or not checkpoints:
        raise ValueError("Replay requires articles and at least one checkpoint")
    if any(left >= right for left, right in zip(checkpoints, checkpoints[1:])):
        raise ValueError("Snapshot timestamps must be strictly increasing")
    if checkpoints[0] < ordered[0].seen_at:
        raise ValueError("The first snapshot precedes all known articles")
    dimensions = len(vectors[ordered[0].id])
    articles = {article.id: article for article in ordered}
    facts = {}
    labels = StoryTitles(articles, vectors, facts, live_label=live_label)
    streams = [
        TopicStream(mode, settings, dimensions, rules, options)
        for mode in ("gold", "predicted")
    ]
    events = EventReplay(settings)
    lexicon = NameLexicon()
    visible = {}
    cursor, snapshots, pairs, keys, sequence = 0, [], [], [], 0
    event_seconds = evidence_seconds = scoring_seconds = 0.0
    rng = random.Random(title_seed)
    progress_interval = 5000

    # Il collegamento near può guardare solo agli eventi attivi da poco.
    near_gap = timedelta(hours=options["near_gap_hours"]) if options.get("near_gap_hours") else events.gap

    for checkpoint in checkpoints:
        while cursor < len(ordered) and ordered[cursor].seen_at <= checkpoint:
            article = ordered[cursor]
            vector = vectors[article.id]
            started = perf_counter()
            loose = None
            if options.get("near_threshold") is not None and article.language in events.by_language:
                loose, _ = events.by_language[article.language].match(
                    vector, parse_timestamp(article.published_at), near_gap, options["near_threshold"],
                    span=events.span, title=article.title, terms=settings.event_min_shared_terms,
                    override=options.get("near_override", 0.90),
                )
            predicted = events.add(article, vector)
            event_seconds += perf_counter() - started
            started = perf_counter()
            facts[article.id] = extract_evidence(article)
            lexicon.observe(article)
            anchors = lexicon.anchors(article)
            episode = episode_facts(lexicon, article)
            evidence_seconds += perf_counter() - started
            for stream in streams:
                stream.advance(article.seen_at, audit)
                if loose is not None and loose.id != predicted and stream.mode == "predicted" \
                        and ("predicted", predicted) not in stream.event_ids:
                    for rule in stream.rules:
                        if isinstance(rule, NearTopics):
                            rule.near[len(stream.developments) + 1] = stream.event_ids[("predicted", loose.id)]
                stream.add(article, vector, predicted, reference, facts[article.id], audit, anchors, episode)
            visible[article.id] = None
            cursor += 1
            if progress and cursor % progress_interval == 0:
                progress(f"Replayed {cursor}/{len(ordered)} arrivals")
        for stream in streams:
            stream.advance(checkpoint, audit)
        started = perf_counter()
        stamp = utc_text(checkpoint)
        bins = primary_bins(checkpoint.astimezone(ROME).date())
        gold = gold_stories(articles, visible, reference, bins)
        snapshots.append({
            "at": stamp, "arrived_articles": cursor,
            "scored_snapshot_articles_seen": sum(articles[i].scored for i in visible),
            "window": [bins[0].isoformat(), bins[-1].isoformat()],
            "results": {stream.mode: stream.snapshot(articles, reference, bins, gold, labels) for stream in streams},
        })
        if {"live", "evidence"}.issubset(rules):
            batch, batch_key, sequence = _title_pairs(articles, visible, gold, reference, labels, stamp, rng, sequence)
            pairs.extend(batch)
            keys.extend(batch_key)
        scoring_seconds += perf_counter() - started
        if progress:
            progress(f"Scored {stamp} after {cursor} articles")
    if retrieval_audit is not None:
        for stream in streams:
            if stream.retrieval is not None:
                for record in stream.retrieval.records():
                    retrieval_audit("cohort", {"event_input": stream.mode, **record})
            for event in stream.developments.values():
                retrieval_audit("developments", {
                    "event_input": stream.mode, "event": event.id, "article_ids": event.articles,
                })
    rng.shuffle(pairs)
    rng.shuffle(keys)
    return {
        "settings": asdict(settings), "prototype_settings": options, "live_label": live_label,
        "reference": reference.metadata, "snapshots": snapshots, "title_pairs": len(pairs),
        "seconds": {
            "article_to_event": event_seconds, "evidence_extraction": evidence_seconds,
            "rule": {stream.mode: dict(stream.seconds) for stream in streams}, "snapshot_scoring": scoring_seconds,
        },
    }, pairs, keys


def write_jsonl(stream, record):
    stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")

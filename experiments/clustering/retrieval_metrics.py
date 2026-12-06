"""Measure as-of retrieval and attachment on a fixed cohort of incoming events."""

from collections import deque
from datetime import timedelta

from observatory.models import utc_text


class RetrievalMetrics:
    def __init__(self, names, options, settings):
        self.names = names
        self.review = timedelta(hours=options["review_hours"])
        self.gap = timedelta(days=settings.topic_gap_days)
        self.rows = {}
        self.open = deque()

    def register(self, event, article, gold_event, gold_topic, gold_seen, developments):
        if gold_topic is None or gold_event is None:
            return
        at = event.publication_time
        lower, upper = utc_text(at - self.gap), utc_text(at + self.gap)
        earlier = sorted({
            identifier for identifier, other_gold in gold_seen[gold_topic]
            if identifier < event.id and other_gold != gold_event
            and developments[identifier].language == event.language
            and developments[identifier].cluster.last_at >= lower
            and developments[identifier].cluster.first_at <= upper
        })
        if not earlier:
            return
        self.rows[event.id] = {
            "event": event.id, "opening_article": article.id, "gold_event": gold_event,
            "gold_topic": gold_topic, "opened_at": utc_text(event.seen), "earlier_events": earlier,
            "first": {}, "retrieved_earlier_events": {name: set() for name in self.names},
            "after_review": {},
        }
        self.open.append((event.seen + self.review, event.id))

    def observe(self, rule, decision):
        row = self.rows.get(decision["event"])
        if row is None or row["after_review"] or "candidates" not in decision:
            return
        retrieved_topics = {item["topic"] for item in decision["candidates"]}
        targets = {identifier: rule.assignments[identifier] for identifier in row["earlier_events"]}
        retrieved = {member for member, topic in targets.items() if topic in retrieved_topics}
        row["retrieved_earlier_events"][rule.name].update(retrieved)
        row["first"].setdefault(rule.name, {
            "retrieved": bool(retrieved),
            "retrieved_earlier_events": sorted(retrieved),
            "attached": decision["status"] == "attached" and decision["topic"] in targets.values(),
        })

    def advance(self, now, rules):
        while self.open and self.open[0][0] < now:
            deadline, identifier = self.open.popleft()
            row = self.rows[identifier]
            row["review_deadline"] = utc_text(deadline)
            for rule in rules:
                topic = rule.assignments[identifier]
                row["after_review"][rule.name] = {
                    "retrieved": bool(row["retrieved_earlier_events"][rule.name]),
                    "attached": any(rule.assignments[earlier] == topic for earlier in row["earlier_events"]),
                }

    def summary(self, name):
        mature = [row for row in self.rows.values() if row["after_review"]]
        all_rows = self.rows.values()

        def counts(rows, stage):
            return {
                "eligible": len(rows),
                "retrieved": sum(row[stage][name]["retrieved"] for row in rows),
                "attached": sum(row[stage][name]["attached"] for row in rows),
            }

        return {
            "first_all": counts(all_rows, "first"),
            "first_with_completed_review": counts(mature, "first"),
            "after_review": counts(mature, "after_review"),
            "right_censored": len(all_rows) - len(mature),
        }

    def records(self):
        for row in self.rows.values():
            yield {
                **row, "retrieved_earlier_events": {
                    name: sorted(members) for name, members in row["retrieved_earlier_events"].items()
                },
            }

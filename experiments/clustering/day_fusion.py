"""Day fusion inside the event replay, as observatory/event_fusion.py does on the archive.

Articles are fed in stream order. Once the stream passes the close of a local day
(midnight in Rome plus a delay), the events joined by the day merge on that day are
fused: the event with most articles stays and receives all articles of the others,
which leave the matcher's candidate index. Later articles therefore meet the fused
events, as in production.
"""

from collections import defaultdict
from datetime import date, timedelta

import numpy as np

from observatory.clustering import normalized
from observatory.event_fusion import span_days
from observatory.event_merges import day_groups
from observatory.models import day_start, parse_timestamp


class DayFusion:
    def __init__(self, replay, threshold, delay=timedelta(hours=6), max_days=3, retopic=False):
        self.replay = replay
        self.max_days = max_days
        # Variant: an event kept apart by the span limit takes the survivor's topic.
        self.retopic = retopic
        self.moved_to = {}
        self.decisions = []
        self.threshold = threshold
        self.delay = delay
        self.rows = defaultdict(list)
        self.members = defaultdict(list)
        self.language = {}
        self.absorbed = {}
        self.fused_days = set()
        self.stats = []

    def observe(self, article, vector, event):
        self.rows[article.publication_day].append((article.id, article.language, article.title,
                                                   article.publisher_id, vector))
        self.members[event].append(article.id)
        self.language[event] = article.language

    def close(self, now):
        """Fuse every observed day whose close time is not after now, oldest first."""
        when = parse_timestamp(now) if isinstance(now, str) else now
        for day in sorted(self.rows):
            if day in self.fused_days:
                continue
            if day_start(date.fromisoformat(day) + timedelta(days=1)) + self.delay > when:
                break
            self.fuse_day(day)

    def _decide(self, kind, day, event, survivor, score):
        self.decisions.append({"kind": kind, "day": day, "event": event, "survivor": survivor, "score": score,
                               "event_articles": list(self.members[event]),
                               "survivor_articles": list(self.members[survivor])})

    def resolve(self, event):
        while event in self.absorbed:
            event = self.absorbed[event]
        return event

    def topic_holder(self, event):
        """Event whose topic this event's articles end up in: absorptions, then topic moves."""
        seen = set()
        event = self.resolve(event)
        while event in self.moved_to and event not in seen:
            seen.add(event)
            event = self.resolve(self.moved_to[event])
        return event

    def fuse_day(self, day):
        self.fused_days.add(day)
        assignments = self.replay.assignments
        rows = [(assignments[article], language, title, publisher, vector)
                for article, language, title, publisher, vector in self.rows[day]]
        merged = day_groups(rows, self.threshold)
        groups = defaultdict(dict)
        for event, (story, score) in merged.items():
            groups[story][event] = score
        absorbed = moved = skipped = 0
        for story, scores in groups.items():
            scores[story] = max(scores.values())
            survivor = min(scores, key=lambda event: (-len(self.members[event]), event))
            target = self.replay.clusters[survivor]
            # Same order and span rule as observatory/event_fusion.py: most similar first.
            for event, _ in sorted(scores.items(), key=lambda item: (-item[1], item[0])):
                if event == survivor:
                    continue
                cluster = self.replay.clusters[event]
                if span_days(min(target.first_at, cluster.first_at),
                             max(target.last_at, cluster.last_at)) > self.max_days:
                    skipped += 1
                    if self.retopic:
                        self.moved_to[event] = survivor
                        self._decide("move", day, event, survivor, scores[event])
                    continue
                self._decide("fuse", day, event, survivor, scores[event])
                target.vector_sum = target.vector_sum + cluster.vector_sum
                target.centroid = normalized(target.vector_sum)
                target.first_at = min(target.first_at, cluster.first_at)
                target.last_at = max(target.last_at, cluster.last_at)
                for article in self.members.pop(event):
                    assignments[article] = survivor
                    self.members[survivor].append(article)
                    moved += 1
                index = self.replay.by_language[self.language[event]]
                # The absorbed event stays in the index but can never be eligible again.
                index.windows[index.positions[event]] = (np.inf, -np.inf)
                self.absorbed[event] = survivor
                absorbed += 1
            self.replay.by_language[self.language[survivor]].store(target)
        self.stats.append({"day": day, "groups": len(groups), "events_absorbed": absorbed, "articles_moved": moved,
                           "skipped_for_span": skipped})

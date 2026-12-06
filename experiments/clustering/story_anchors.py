"""Causal name anchors for the experimental anchor-supported story rule.

An anchor is a proper name or alphanumeric identifier ("Leny Yoro", "COP31",
"Section 301") read from a headline and the first sentence of its description.
Properness is learned online from how each word is capitalized in the middle of
description sentences seen so far, so the replay never looks at later articles.
"""

from bisect import bisect_left
from collections import Counter, defaultdict
import re

from observatory.story_evidence import BOILERPLATE

WORD = re.compile(r"[^\W_]+(?:[’'.-][^\W_]+)*")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
PART = re.compile(r"[|:;!?,\"“”‘’()\[\]]|\.\s|\s[–—-]\s")
STOP = frozenset("""
    a an and are as at be by for from has have he her his in is it its new of on or over
    says said she that the their they this to was were will with after amid before than
    """.split())
GENERIC = frozenset("""
    monday tuesday wednesday thursday friday saturday sunday january february march april may june
    july august september october november december live news update updates report reports video
    watch photos breaking exclusive opinion analysis explained preview review president minister
    government police court world national international state city new year day week
    """.split())
LEAD_CHARS = 420


class NameLexicon:
    """Online capitalization statistics for English description text."""

    def __init__(self, *, minimum=3, ratio=0.85):
        self.capitalized, self.total = Counter(), Counter()
        self.minimum, self.ratio = minimum, ratio

    def observe(self, article):
        if not article.language.startswith("en"):
            return
        for sentence in SENTENCE.split(article.description or ""):
            for word in WORD.findall(sentence)[1:]:
                key = word.casefold()
                self.total[key] += 1
                self.capitalized[key] += word[0].isupper() or any(c.isdigit() for c in word)

    def proper(self, key):
        seen = self.total[key]
        return (
            seen >= self.minimum and self.capitalized[key] >= self.ratio * seen
            and key not in STOP and key not in GENERIC and len(key) > 2 and not key.isdigit()
        )

    def anchors(self, article):
        if not article.language.startswith("en"):
            return frozenset()
        lead = SENTENCE.split(article.description or "", maxsplit=1)[0][:LEAD_CHARS]
        found = set()
        for text in (BOILERPLATE.sub("|", article.title), lead):
            for part in PART.split(text):
                words = [word.casefold() for word in WORD.findall(part)]
                flags = [
                    self.proper(word) or bool(re.search(r"\d", word) and re.search(r"[^\W\d_]", word))
                    for word in words
                ]
                run = []
                for word, flag in zip(words + [""], flags + [False]):
                    if flag:
                        run.append(word)
                        continue
                    if run:
                        # A multiword name is one anchor; its parts are kept only alone.
                        found.add(" ".join(run))
                        if len(run) > 1:
                            found.update(run)
                    run = []
        return frozenset(found)


class AnchorIndex:
    """Which events carry an anchor, with first-seen times for windowed frequency."""

    def __init__(self):
        self.times = defaultdict(list)
        self.events = defaultdict(list)

    def add(self, anchor, event_id, seen):
        self.times[anchor].append(seen.timestamp())
        self.events[anchor].append(event_id)

    def frequency(self, anchor, now, window):
        times = self.times.get(anchor, ())
        return len(times) - bisect_left(times, (now - window).timestamp())

    def recent_events(self, anchor, now, window):
        times = self.times.get(anchor, ())
        start = bisect_left(times, (now - window).timestamp())
        return self.events[anchor][start:]


def distinct(anchors):
    """Collapse a name and its own parts so "vladimir putin" counts once."""
    return {anchor for anchor in anchors if not any(
        anchor != other and anchor in other.split() for other in anchors
    )}

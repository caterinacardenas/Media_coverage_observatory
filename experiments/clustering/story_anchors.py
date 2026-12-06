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

    def name_part(self, key):
        """Looser test for words inside a name, such as "State" in "Golden State"."""
        seen = self.total[key]
        return seen >= self.minimum and self.capitalized[key] >= self.ratio * seen and key not in STOP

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


MATCH = frozenset("""
    vs vs. v v. versus beat beats defeat defeats defeated edge edges edged thrash thrashes thrashed
    stun stuns stunned down downs downed face faces host hosts hosted against over sink sinks sank
    rout routs routed top tops topped
    """.split())
SCORE = re.compile(r"(?<![\d.,:/])(\d{1,3})\s?[-–]\s?(\d{1,3})(?![\d.,:/%]|\s?(?:pm|am)\b|[^\W\d_])", re.I)


def episode_facts(lexicon, article):
    """Matchups and scorelines that tell one sporting episode from another.

    A matchup is an unordered pair of name runs joined by a match verb
    ("Celtics beat Warriors"); a scoreline is an unordered pair of numbers.
    """
    if not article.language.startswith("en"):
        return frozenset(), frozenset()
    lead = SENTENCE.split(article.description or "", maxsplit=1)[0][:LEAD_CHARS]
    matchups, scores = set(), set()
    for text in (BOILERPLATE.sub("|", article.title), lead):
        for left, right in SCORE.findall(text):
            if int(left) < 200 and int(right) < 200:
                scores.add(tuple(sorted((int(left), int(right)))))
        for part in PART.split(text):
            tokens = [word.casefold() for word in WORD.findall(part)]
            for i in range(1, len(tokens) - 1):
                if tokens[i] in MATCH and lexicon.proper(tokens[i - 1]) and lexicon.proper(tokens[i + 1]):
                    left = _run(tokens, i - 1, -1, lexicon)
                    right = _run(tokens, i + 1, 1, lexicon)
                    if left != right:
                        matchups.add(frozenset((left, right)))
    return frozenset(matchups), frozenset(scores)


def _run(tokens, start, step, lexicon):
    run = [tokens[start]]
    index = start + step
    while 0 <= index < len(tokens) and lexicon.name_part(tokens[index]) and tokens[index] not in MATCH:
        run.append(tokens[index])
        index += step
    return " ".join(run if step > 0 else reversed(run))


def _same_side(left, right):
    # "Warriors", "Golden State Warriors" and "Golden" name the same side.
    return bool(set(left.split()) & set(right.split()))


def _same_matchup(left, right):
    first, second = sorted(left), sorted(right)
    if len(first) != 2 or len(second) != 2:
        return False
    return ((_same_side(first[0], second[0]) and _same_side(first[1], second[1]))
            or (_same_side(first[0], second[1]) and _same_side(first[1], second[0])))


def episode_conflict(left, right):
    """Different opponents for a shared side, or reported scores that never agree."""
    left_matchups, left_scores = left
    right_matchups, right_scores = right
    if left_scores and right_scores and not left_scores & right_scores:
        return "different_score"
    if left_matchups and right_matchups and not any(
        _same_matchup(a, b) for a in left_matchups for b in right_matchups
    ):
        if any(_same_side(x, y) for a in left_matchups for b in right_matchups for x in a for y in b):
            return "different_opponent"
    return None

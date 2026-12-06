"""Name anchors for event-to-topic links.

An anchor is a proper name or an alphanumeric identifier ("Leny Yoro", "COP31")
read from a headline and the first sentence of its description. A word counts as
a name when, in description text seen so far, it is capitalized in the middle of
sentences nearly every time. The statistics grow with the archive, so an article
is judged only with what was known when it arrived.
"""

from collections import Counter
import re

from .story_evidence import BOILERPLATE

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
        for key, capitalized in self.observations(article):
            self.total[key] += 1
            self.capitalized[key] += capitalized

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

    def observations(self, article):
        """Capitalization observations from one article, as (word, capitalized) pairs."""
        if not article.language.startswith("en"):
            return []
        return [
            (word.casefold(), word[0].isupper() or any(c.isdigit() for c in word))
            for sentence in SENTENCE.split(article.description or "")
            for word in WORD.findall(sentence)[1:]
        ]


def distinct(anchors):
    """Collapse a name and its own parts so "vladimir putin" counts once."""
    return {anchor for anchor in anchors if not any(
        anchor != other and anchor in other.split() for other in anchors
    )}


def specific(anchor):
    """A multiword name or an identifier with digits, not a bare common surname."""
    return " " in anchor or any(c.isdigit() for c in anchor)

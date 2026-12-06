"""Stable subject titles for replay and blinded title trials."""

from collections import defaultdict
from dataclasses import dataclass
import re

from observatory.labels import Headline, choose_title, clean_title, load_generic_labels, title_options
from observatory.models import parse_timestamp
from observatory.story_evidence import BOILERPLATE
from observatory.label_worker import TITLE_MARGIN


PHRASE_ACTION = re.compile(
    r"\b(?:says?|said|could|will|must|hits?|calls?|faces?|amid|after|ahead of|as|"
    r"approves?|rejects?|appeals?|blocks?|opens?|starts?|ends?|wins?|loses?|"
    r"funds?|allocates?|debates?|unveils?|announces?|passes?|strikes?|struck)\b", re.I,
)


def subject_phrases(title):
    """Collect short contiguous headline phrases for extractive title fallback."""
    title = BOILERPLATE.sub("|", title)
    phrases = {}
    for part in re.split(r"[|:;!?]|\s+[–—-]\s+", PHRASE_ACTION.sub("|", title)):
        words = re.findall(r"[^\W_]+(?:[’'-][^\W_]+)*", part)
        for start in range(len(words)):
            for size in range(2, min(5, len(words) - start) + 1):
                phrase = words[start:start + size]
                if (phrase[0].casefold() in {"the", "a", "an", "to", "of", "for", "in", "on", "and", "new"}
                        or phrase[-1].casefold() in {"the", "a", "an", "to", "of", "for", "in", "on", "and"}
                        or not any(word[0].isupper() or any(c.isdigit() for c in word) for word in phrase)):
                    continue
                display = " ".join(phrase)
                phrases[display.casefold()] = display
    return phrases


@dataclass(frozen=True)
class Title:
    text: str
    method: str
    subject: tuple = ()


class StoryTitles:
    def __init__(self, articles, vectors, evidence, *, live_label="opening"):
        self.articles = articles
        self.vectors = vectors
        self.evidence = evidence
        self.live_label = live_label
        self.generic = load_generic_labels()
        self.previous = {}
        self.representatives = {}
        self.phrases = {}

    def live(self, identifier, members):
        if self.live_label == "opening":
            return Title(self.articles[min(members, key=self.order)].title, "opening_headline")
        headlines = [
            Headline(article.id, parse_timestamp(article.published_at),
                     clean_title(article.title, {article.publisher_name.casefold()}), self.vectors[article.id])
            for article in (self.articles[i] for i in members)
        ]
        _, choices = title_options(headlines, self.generic)
        selected = choose_title(choices, self.representatives.get(identifier), TITLE_MARGIN)
        if selected is None:
            return Title(headlines[0].text, "opening_headline")
        self.representatives[identifier] = selected.article_id
        return Title(selected.text, "representative_headline")

    def order(self, identifier):
        return self.articles[identifier].seen_at, identifier

    def evidence_title(self, identifier, developments, members):
        previous = self.previous.get(identifier)
        supported = self._subject(developments, previous)
        if supported is None:
            supported = self._phrase(developments, previous)
        if supported is None:
            supported = previous if previous and previous.method == "headline_fallback" else self._fallback(members)
        self.previous[identifier] = supported
        return supported

    def _subject(self, developments, previous):
        per_event, names = [], {}
        for members in developments:
            candidates = {}
            for identifier in members:
                for fact in self.evidence[identifier]:
                    candidates.setdefault(fact.key, fact.subject)
            per_event.append(candidates.keys())
            for key, name in candidates.items():
                names.setdefault(key, name)
        common = set.intersection(*(set(keys) for keys in per_event)) if per_event else set()
        if not common:
            return None
        rank = {"fixture_date": 0, "docket": 1, "ruling": 2, "budget": 3, "edition": 4, "fixture_round": 5}
        key = min(common, key=lambda key: (rank[key[0]], key))
        if previous and previous.subject in common and rank[previous.subject[0]] <= rank[key[0]]:
            return previous
        return Title(names[key], "shared_identifier", key)

    def _phrase(self, developments, previous):
        by_phrase, names = defaultdict(set), {}
        if len(developments) < 2:
            return None
        for event, articles in enumerate(developments):
            for identifier in articles:
                if identifier not in self.phrases:
                    self.phrases[identifier] = subject_phrases(self.articles[identifier].title)
                for key, name in self.phrases[identifier].items():
                    by_phrase[key].add(event)
                    names.setdefault(key, name)
        shared = [key for key, events in by_phrase.items() if len(events) == len(developments)]
        if not shared:
            return None
        if previous and previous.method == "shared_phrase" and previous.subject[0] in shared:
            return previous
        key = min(shared, key=lambda phrase: (-len(phrase.split()), phrase))
        return Title(names[key], "shared_phrase", (key,))

    def _fallback(self, members):
        article = self.articles[min(members, key=self.order)]
        headline = clean_title(article.title, {article.publisher_name.casefold()})
        before_guide = BOILERPLATE.split(headline, maxsplit=1)[0].strip(" ,:-")
        words = (before_guide or headline).split()
        title = " ".join(words[:10]).rstrip(" ,:-")
        if len(words) > 10:
            title += "…"
        return Title(title, "headline_fallback")

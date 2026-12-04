"""Representative headlines and extractive tags for events and topics."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from math import log1p
from pathlib import Path
import re

import numpy as np


GENERIC_LABELS = Path(__file__).with_name("generic_labels.txt")
TITLE_PREFIX = re.compile(r"^(?:live|watch|opinion|analysis|video|update)\s*:\s*", re.IGNORECASE)
OUTLET_SEPARATOR = re.compile(r"\s*[|｜]\s*|\s+[-–—]\s+")
WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*")
POSSESSIVE_SUFFIX = re.compile(r"\s*['’]s?$")
ENTITY_TYPES = {"PERSON", "ORG", "GPE", "LOC", "FAC", "EVENT"}
IGNORED_ENTITIES = {"DATE", "TIME", "MONEY", "PERCENT", "QUANTITY", "CARDINAL", "ORDINAL"}
TAG_POS = {"NOUN", "PROPN", "ADJ"}


def load_generic_labels():
    return frozenset(GENERIC_LABELS.read_text(encoding="utf-8").splitlines())


def clean_title(title, publisher_names):
    """Remove editorial prefixes and suffixes matching case-folded outlet names."""
    title = " ".join(title.split())
    while match := TITLE_PREFIX.match(title):
        title = title[match.end():]
    while True:
        for separator in reversed(list(OUTLET_SEPARATOR.finditer(title))):
            if title[separator.end():].casefold() in publisher_names:
                title = title[:separator.start()]
                break
        else:
            return title


def unit_vectors(vectors):
    values = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(values, axis=-1, keepdims=True)
    if not np.isfinite(norms).all() or np.any(norms == 0):
        raise ValueError("Label embeddings must be finite, non-zero vectors")
    return values / norms


@dataclass(frozen=True)
class Headline:
    article_id: int
    published_at: datetime
    text: str
    vector: np.ndarray


@dataclass(frozen=True)
class TitleChoice:
    article_id: int
    title: str
    score: float


def title_options(headlines, generic_words):
    """Return the group center and eligible titles in descending cosine order."""
    vectors = unit_vectors([headline.vector for headline in headlines])
    center = unit_vectors(vectors.mean(axis=0))
    similarities = np.clip(vectors @ center, -1, 1)
    options = []
    for headline, similarity in zip(headlines, similarities, strict=True):
        words = WORD.findall(headline.text.casefold())
        if len(words) >= 4 and any(
            word not in generic_words and any(character.isalpha() for character in word)
            for word in words
        ):
            options.append((TitleChoice(headline.article_id, headline.text, float(similarity)), headline.published_at))
    options.sort(key=lambda entry: (-round(entry[0].score, 12), entry[1], entry[0].article_id))
    return center, tuple(choice for choice, _ in options)


def choose_title(options, previous_id=None, margin=0.02):
    if not options:
        return None
    best = options[0]
    for current in options:
        if current.article_id == previous_id and best.score - current.score < margin - 1e-12:
            return current
    return best


@dataclass(frozen=True)
class Term:
    key: str
    text: str
    proper: bool


@dataclass(frozen=True)
class TitleTerms:
    words: int
    terms: tuple[Term, ...]
    entity_components: frozenset[str]


def extract_terms(doc, publisher_names, generic_words, *, valid_entity=None):
    """Extract candidates from one parsed English title."""
    terms, blocked, ignored = [], set(), set()
    for start, token in enumerate(doc):
        if not token.is_punct:
            for end in range(start + 1, len(doc) + 1):
                if doc[start:end].text.casefold() in publisher_names:
                    ignored.update(range(start, end))
    for entity in doc.ents:
        text = " ".join(entity.text.split())
        key = text.casefold()
        words = WORD.findall(key)
        if entity.label_ in IGNORED_ENTITIES or key in publisher_names:
            ignored.update(range(entity.start, entity.end))
        elif (
            entity.label_ in ENTITY_TYPES and len(words) >= 2
            and ignored.isdisjoint(range(entity.start, entity.end))
            and (valid_entity is None or valid_entity(entity))
        ):
            ignored.update(range(entity.start, entity.end))
            if key not in generic_words and any(
                len(word) > 2 and word not in generic_words for word in words
            ):
                if words[0] == "the" and len(words) > 2:
                    key = key.removeprefix("the ")
                terms.append(Term(key, text, True))
                blocked.update(token.lemma_.casefold() for token in entity if token.lemma_)

    for token in doc:
        if token.i in ignored or token.pos_ not in TAG_POS or token.is_stop or token.like_num:
            continue
        key = token.lemma_.casefold()
        if (
            len(key) <= 2 or not WORD.fullmatch(key) or not key.isalpha()
            or key in generic_words or key in publisher_names or token.text.casefold() in publisher_names
        ):
            continue
        proper = token.pos_ == "PROPN"
        terms.append(Term(key, token.text if proper else key, proper))
    return TitleTerms(len(WORD.findall(doc.text)), tuple(terms), frozenset(blocked))


@dataclass(frozen=True)
class TopicTerms:
    words: int
    counts: Counter
    names: dict[str, str]
    coverage: dict[str, float]
    event_support: dict = field(default_factory=dict)


def _possessive_aliases(keys):
    return {
        key: base for key in keys
        if (base := POSSESSIVE_SUFFIX.sub("", key)) != key and base in keys
    }


def deduplicate_possessive_tags(tags):
    """Keep the original spelling and order of names after removing possessive duplicates."""
    aliases = _possessive_aliases({tag.casefold() for tag in tags})
    return [tag for tag in tags if tag.casefold() not in aliases]


def topic_terms(documents, events):
    blocked = set().union(*(document.entity_components for document in documents.values()))
    aliases = _possessive_aliases({
        term.key for document in documents.values() for term in document.terms
        if term.proper and term.key not in blocked
    })
    counts = Counter()
    proper_names = defaultdict(Counter)
    article_terms = {}
    for identifier, document in documents.items():
        keys = set()
        for term in document.terms:
            if term.key not in blocked:
                key = aliases.get(term.key, term.key)
                counts[key] += 1
                keys.add(key)
                if term.proper and term.key == key:
                    proper_names[term.key][term.text] += 1
        article_terms[identifier] = keys
    event_support = defaultdict(set)
    for event, members in events.items():
        for key in set().union(*(article_terms[identifier] for identifier in members)):
            event_support[key].add(event)
    names = {
        key: min(spellings, key=lambda spelling: (-spellings[spelling], spelling))
        for key, spellings in proper_names.items()
    }
    coverage = {key: len(support) / len(events) for key, support in event_support.items()}
    return TopicTerms(sum(document.words for document in documents.values()), counts, names, coverage, dict(event_support))


def class_tf_idf(topic, total_frequencies, average_words):
    if not topic.words:
        return {}
    return {
        key: count / topic.words * log1p(average_words / total_frequencies[key])
        for key, count in topic.counts.items()
    }


@dataclass(frozen=True)
class TagFeatures:
    proximity: float
    coverage: float
    specificity: float


@dataclass(frozen=True)
class ScoredTag:
    key: str
    text: str
    score: float
    vector: np.ndarray


def normalized_features(features, shortlisted):
    """Scale previous and shortlisted tags using the current shortlist's bounds."""
    if not shortlisted:
        return {}
    columns = zip(
        *((features[key].proximity, features[key].coverage, features[key].specificity)
          for key in shortlisted),
        strict=True,
    )
    bounds = [(min(column), max(column)) for column in columns]

    def scale(value, lower, upper):
        if upper - lower < 1e-12:
            return 0.5
        return min(1.0, max(0.0, (value - lower) / (upper - lower)))

    return {
        key: tuple(
            scale(value, lower, upper)
            for value, (lower, upper) in zip(
                (item.proximity, item.coverage, item.specificity), bounds, strict=True
            )
        )
        for key, item in features.items()
    }


def score_tags(features, names, vectors, weights):
    return {
        key: ScoredTag(
            key, names.get(key, key), sum(weight * value for weight, value in zip(weights, values, strict=True)),
            vectors[key],
        )
        for key, values in features.items()
    }


def select_tags(candidates, *, target=3, minimum=2, threshold=0.3, diversity=0.7, redundant=None):
    remaining = {tag.key: tag for tag in candidates}
    if sum(tag.score >= threshold for tag in remaining.values()) < minimum:
        return ()
    selected = [min(remaining.values(), key=lambda tag: (-tag.score, tag.key))]
    remaining.pop(selected[0].key)
    while len(selected) < target and remaining:
        if redundant is not None:
            remaining = {
                key: tag for key, tag in remaining.items() if not redundant(key, selected[-1].key)
            }
            if not remaining:
                break

        def rank(tag):
            similarity = max(float(tag.vector @ prior.vector) for prior in selected)
            return (-(diversity * tag.score - (1 - diversity) * similarity), tag.key)

        chosen = min(remaining.values(), key=rank)
        if chosen.score < threshold:
            break
        selected.append(chosen)
        remaining.pop(chosen.key)
    if len(selected) < minimum:
        return ()
    return tuple(sorted(selected, key=lambda tag: (-tag.score, tag.key)))


def mean_tag_score(tags):
    return sum(tag.score for tag in tags) / len(tags) if tags else None


def choose_tags(proposed, previous_keys, scores, *, margin=0.1, minimum=2, threshold=0.3):
    """Re-score the stored keys on the current topic before applying hysteresis."""
    if len(previous_keys) < minimum or any(key not in scores for key in previous_keys):
        return proposed
    previous = tuple(sorted((scores[key] for key in previous_keys), key=lambda tag: (-tag.score, tag.key)))
    if not proposed:
        return previous if all(tag.score >= threshold for tag in previous) else ()
    if set(previous_keys) != {tag.key for tag in proposed}:
        old_score, new_score = mean_tag_score(previous), mean_tag_score(proposed)
        if new_score > old_score and new_score + 1e-12 >= old_score * (1 + margin):
            return proposed
    return previous

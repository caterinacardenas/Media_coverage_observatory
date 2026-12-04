"""Extract topic phrases and count equivalent wording across distinct events."""

import re
from math import ceil

from .labels import (
    ENTITY_TYPES, IGNORED_ENTITIES, POSSESSIVE_SUFFIX, TAG_POS, WORD, TagFeatures, Term, TitleTerms,
    extract_terms, normalized_features, score_tags, select_tags,
)


UNRESOLVED_TOPIC_TAG = "Topic to review"
SEMANTIC_SIMILARITY = 0.90
SINGLE_EVENT_SUPPLEMENT_THRESHOLD = 0.50
GENERIC_SINGLE_EVENT_SUPPLEMENTS = {"issue", "matter", "problem", "thing", "topic"}
CONNECTORS = {"of", "to"}
NAMED_OCCASIONS = {"black friday": "Black Friday", "cyber monday": "Cyber Monday"}
FORMAT_WORDS = {"accepted", "best", "guide", "highlight", "paper", "prediction", "preview", "recap", "roundup", "study", "top"}
WATCH_GUIDE = re.compile(
    r"\b(?:where|how) to watch\b|\blive[ -]?streams?\b|\btv channels?\b|\bkick[ -]?off times?\b|\bline[ -]?ups?\b",
    re.IGNORECASE,
)
WATCH_FORMAT_WORDS = {"channel", "kick", "kickoff", "kick-off", "line", "line-up", "lineup", "stream", "streaming", "time", "tv"}
MATCHUP = re.compile(r"\bvs?\.?(?=\s)", re.IGNORECASE)
FOOTBALL = re.compile(
    r"\b(?:football|soccer|premier league|serie [ab]|la ?liga|segunda divisi[oó]n|bundesliga|ligue [12]"
    r"|champions league|europa league|fifa|uefa)\b",
    re.IGNORECASE,
)
SPORT = re.compile(
    r"\b(?:nba|nfl|nhl|mlb|wnba|cricket|rugby|kick[ -]?off|line[ -]?ups?)\b",
    re.IGNORECASE,
)
EQUIVALENT_WORDING = {
    "job cut": "layoff",
    "soccer fixture": "football fixture",
    "football schedule": "football fixture",
    "soccer schedule": "football fixture",
}
OPPOSITES = (
    ({"raise", "rise", "increase", "gain", "hike"}, {"fall", "decrease", "drop", "cut", "loss"}),
    ({"men", "male"}, {"women", "female"}),
)


def _named_phrase(entity):
    return len(WORD.findall(entity.text)) <= 5 and not any(
        token.pos_ in {"VERB", "AUX"} or token.text in {":", ",", ";"} for token in entity
    )


def extract_concepts(doc, publishers, generic):
    """Keep specific nouns, named entities and short phrases attested in the title."""
    excluded = generic | FORMAT_WORDS
    watch_guide = WATCH_GUIDE.search(doc.text)
    if watch_guide:
        excluded |= WATCH_FORMAT_WORDS
    excluded_tokens = excluded | publishers
    base = extract_terms(doc, publishers, excluded, valid_entity=_named_phrase)
    noun_keys = {token.lemma_.casefold() for token in doc if token.pos_ in {"NOUN", "PROPN"}}
    terms = {}
    for term in base.terms:
        if not term.proper and term.key not in noun_keys:
            continue
        key = POSSESSIVE_SUFFIX.sub("", term.key.replace("’", "'"))
        name = POSSESSIVE_SUFFIX.sub("", term.text)
        if key and key not in excluded_tokens:
            terms[key] = Term(key, name, term.proper)

    entities = {
        index: entity for entity in doc.ents
        if entity.label_ in IGNORED_ENTITIES or (entity.label_ in ENTITY_TYPES and _named_phrase(entity))
        for index in range(entity.start, entity.end)
    }
    for start, first in enumerate(doc):
        if first.pos_ not in TAG_POS or first.is_stop:
            continue
        for end in range(start + 2, min(len(doc), start + 5) + 1):
            span = doc[start:end]
            if span[-1].pos_ not in {"NOUN", "PROPN"}:
                continue
            surface = " ".join(span.text.split())
            text = surface.casefold()
            if name := NAMED_OCCASIONS.get(text):
                terms[text] = Term(text, name, True)
                continue
            if text in publishers or any(
                entity.label_ in IGNORED_ENTITIES or (
                    entity.label_ in ENTITY_TYPES and (entity.start < start or entity.end > end)
                )
                for index in range(start, end)
                if (entity := entities.get(index)) is not None
            ):
                continue
            keys = [token.lemma_.casefold() for token in span]
            content = [token for token in span if token.pos_ in TAG_POS]
            connectors = [token.text.casefold() for token in span if token.pos_ not in TAG_POS]
            if not (2 <= len(content) <= 3) or connectors not in ([], ["of"], ["to"], ["of", "the"], ["to", "the"]):
                continue
            if any(
                not token.is_alpha or token.is_stop or token.lemma_.casefold() in excluded_tokens
                or token.text.casefold() in excluded_tokens
                for token in content
            ):
                continue
            key = " ".join(keys)
            proper = any(token.pos_ == "PROPN" for token in content)
            terms.setdefault(key, Term(key, surface if proper else key, proper))

    football = watch_guide and FOOTBALL.search(doc.text)
    if watch_guide and MATCHUP.search(doc.text) and (football or SPORT.search(doc.text)):
        terms["match broadcast"] = Term("match broadcast", "Match broadcasts", True)
        if football:
            terms["football fixture"] = Term("football fixture", "Football fixtures", True)

    # Avoid a standalone word from an occasion the tagger only partly recognized.
    occasion_words = {word for key in terms if key in NAMED_OCCASIONS for word in key.split()}
    return TitleTerms(base.words, tuple(terms.values()), base.entity_components | occasion_words)


def _signature(key):
    words = EQUIVALENT_WORDING.get(key, key).split()
    for index, word in enumerate(words):
        if word in CONNECTORS:
            object_words = [part for part in words[index + 1:] if part != "the"]
            return tuple(object_words + words[:index])
    return tuple(words)


def _related_fragment(first, second):
    short, long = sorted((_signature(first), _signature(second)), key=len)
    return len(short) < len(long) and all(
        word in long or (word.endswith("s") and word[:-1] in long) or f"{word}s" in long
        for word in short
    )


def concept_shortlist(document, specificity):
    def by_coverage(key):
        return -document.coverage[key], -len(key.split()), -specificity[key], key

    specific = sorted(specificity, key=lambda key: (-specificity[key], key))[:12]
    recurring = sorted(specificity, key=by_coverage)[:12]
    return set(specific) | set(recurring)


def stabilize_topic_tags(proposed, previous, supported, *, target, margin):
    """Keep supported tags and apply hysteresis only to tags being replaced."""
    selected = {}
    for key in previous:
        if key in supported and not any(_related_fragment(key, prior) for prior in selected):
            selected[key] = supported[key]
            if len(selected) == target:
                break

    for candidate in proposed:
        if candidate.key in selected:
            continue
        replaced = [tag for key, tag in selected.items() if _related_fragment(candidate.key, key)]
        if not replaced and len(selected) == target:
            replaced = [min(selected.values(), key=lambda tag: (tag.score, tag.key))]
        if any(
            candidate.score <= tag.score or candidate.score + 1e-12 < tag.score * (1 + margin)
            for tag in replaced
        ):
            continue
        for tag in replaced:
            del selected[tag.key]
        selected[candidate.key] = candidate

    return tuple(sorted(selected.values(), key=lambda tag: (-tag.score, tag.key)))


def rank_topic_concepts(document, specificity, shortlist, previous, vectors, center, *,
                        events, weights, threshold, margin):
    """Group equivalent candidates, then score each concept using its union of events."""
    if not shortlist:
        return ()

    def similar(first, second):
        if _signature(first) == _signature(second):
            return True
        first_words, second_words = (
            {POSSESSIVE_SUFFIX.sub("", word.replace("’", "'")) for word in WORD.findall(term)}
            for term in (first, second)
        )
        shared = first_words & second_words
        if first in document.names and second in document.names and not shared:
            return False
        if any((first_words & positive and second_words & negative)
               or (first_words & negative and second_words & positive)
               for positive, negative in OPPOSITES):
            return False
        return float(vectors[first] @ vectors[second]) >= SEMANTIC_SIMILARITY

    def anchor_order(key):
        return -document.coverage[key], -len(key.split()), -specificity[key], key

    groups = {}
    aliases = {}
    for key in sorted(vectors, key=anchor_order):
        # Requiring agreement with the entire group avoids chains of related but distinct terms.
        anchor = next((term for term, members in groups.items() if all(similar(key, other) for other in members)), key)
        groups.setdefault(anchor, []).append(key)
        aliases[key] = anchor

    coverage = {
        key: len(set().union(*(document.event_support[term] for term in group)))
        for key, group in groups.items()
    }
    features = {
        key: TagFeatures(
            float(vectors[key] @ center),
            coverage[key] / events,
            max(specificity[term] for term in group),
        )
        for key, group in groups.items()
    }
    candidates = {aliases[key] for key in shortlist}
    scores = score_tags(normalized_features(features, sorted(candidates)), document.names, vectors, weights)
    support_minimum = 1 if events == 1 else max(2, ceil(events * 0.08))
    recurring = {key for key, count in coverage.items() if count >= support_minimum}
    # One evidenced tag is allowed even if every concept appears in a single event.
    primary = min(recurring & candidates or candidates, key=lambda key: (-scores[key].score, anchor_order(key)))
    target = 2 if events == 1 else 3
    supplement_threshold = max(threshold, SINGLE_EVENT_SUPPLEMENT_THRESHOLD) if events == 1 else threshold
    supported = {primary} | {
        key for key in recurring
        if scores[key].score >= supplement_threshold
        and (events > 1 or key not in GENERIC_SINGLE_EVENT_SUPPLEMENTS)
    }
    proposed = select_tags(
        (scores[key] for key in supported & candidates), target=target, minimum=1,
        threshold=threshold, redundant=_related_fragment,
    ) or (scores[primary],)
    distinct_previous = tuple(dict.fromkeys(aliases.get(key, key) for key in previous))
    return stabilize_topic_tags(
        proposed, distinct_previous, {key: scores[key] for key in supported}, target=target, margin=margin,
    )

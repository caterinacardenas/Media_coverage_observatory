import unittest

import numpy as np

from observatory.labels import ScoredTag, Term, TitleTerms, load_generic_labels, topic_terms, unit_vectors
from observatory.topic_concepts import extract_concepts, rank_topic_concepts, stabilize_topic_tags


class TopicConceptTests(unittest.TestCase):
    def test_equivalent_phrases_contribute_support_across_events(self):
        keys = ("air pollution", "polluted air", "industrial shutdown")
        terms = [
            TitleTerms(5, (Term(key, key, False),), frozenset())
            for key in (*keys, keys[1])
        ]
        document = topic_terms(dict(enumerate(terms)), {1: {0}, 2: {1, 3}, 3: {2}})
        self.assertEqual(document.event_support["polluted air"], {2})
        vectors = dict(zip(keys, unit_vectors([[1, 0], [1, 0.3], [0, 1]]), strict=True))
        tags = rank_topic_concepts(
            document, dict.fromkeys(keys, 1), set(keys), ("polluted air",), vectors, vectors[keys[0]],
            events=3, weights=(0.3, 0.5, 0.2), threshold=0.20, margin=0.15,
        )
        self.assertEqual([tag.key for tag in tags], ["air pollution"])

    def test_reordered_phrase_counts_as_one_concept_even_without_embedding_match(self):
        keys = ("red sea access", "access to the red sea")
        terms = {
            index: TitleTerms(6, (Term(key, key.title(), True),), frozenset())
            for index, key in enumerate(keys)
        }
        document = topic_terms(terms, {0: {0}, 1: {1}})
        vectors = dict(zip(keys, unit_vectors([[1, 0], [0, 1]]), strict=True))
        tags = rank_topic_concepts(
            document, dict.fromkeys(keys, 1), set(keys), (), vectors, unit_vectors([1, 1]),
            events=2, weights=(0.3, 0.5, 0.2), threshold=0.20, margin=0.15,
        )
        self.assertEqual(len(tags), 1)

    def test_single_event_can_have_two_distinct_tags_but_excludes_a_weak_second(self):
        keys = ("iloilo city", "seafarer support", "regional office", "problem")
        document = topic_terms({
            1: TitleTerms(12, tuple(Term(key, key, False) for key in keys), frozenset()),
        }, {1: {1}})
        vectors = dict(zip(keys, unit_vectors([[1, 0, 0], [1, 1, 0], [0, 0, 1], [4, 0, 3]]), strict=True))

        def rank(candidates):
            return rank_topic_concepts(
                document, dict.fromkeys(candidates, 1), set(candidates), (),
                {key: vectors[key] for key in candidates}, vectors[keys[0]],
                events=1, weights=(0.3, 0.5, 0.2), threshold=0.20, margin=0.15,
            )

        self.assertEqual([tag.key for tag in rank(keys)], list(keys[:2]))
        self.assertEqual([tag.key for tag in rank((keys[0], keys[2], keys[3]))], [keys[0]])

    def test_stability_allows_a_second_tag_and_applies_margin_to_the_tag_replaced(self):
        vector = np.array([1.0, 0.0])
        first = ScoredTag("breast cancer", "Breast cancer", 0.85, vector)
        second = ScoredTag("endocrine treatment", "Endocrine treatment", 0.56, vector)
        similar_gain = ScoredTag("treatment options", "Treatment options", 0.60, vector)
        larger_gain = ScoredTag("treatment options", "Treatment options", 0.70, vector)

        def keep(proposed, previous, supported):
            return stabilize_topic_tags(
                proposed, previous, {tag.key: tag for tag in supported}, target=2, margin=0.15,
            )

        self.assertEqual(keep((first, second), (first.key,), (first, second)), (first, second))
        prior = (first.key, second.key)
        self.assertEqual(keep((first, similar_gain), prior, (first, second, similar_gain)), (first, second))
        self.assertEqual(keep((first, larger_gain), prior, (first, second, larger_gain)), (first, larger_gain))
        self.assertEqual(keep((first, similar_gain), prior, (first, similar_gain)), (first, similar_gain))

    def test_extracts_phrases_and_interprets_football_guides_in_context(self):
        try:
            import spacy

            model = spacy.load("en_core_web_sm", exclude=["parser"])
        except (ImportError, OSError):
            self.skipTest("Install en_core_web_sm from requirements-experiments.txt")

        def extracted(title):
            document = extract_concepts(model(title), set(), load_generic_labels())
            return {term.key for term in document.terms}

        self.assertIn("black hole", extracted("Physicists observe black holes"))
        self.assertIn("black friday", extracted("Black Friday deal roundup"))
        self.assertIn("apple watch", extracted("Apple Watch's finest models"))
        football = extracted("How to watch Arsenal vs Liverpool: Premier League live stream and kick-off time")
        self.assertTrue({"football fixture", "match broadcast"} <= football)
        self.assertTrue({"stream", "kick", "time"}.isdisjoint(football))
        basketball = extracted("How to watch Knicks vs Celtics: NBA live stream")
        self.assertNotIn("football fixture", basketball)
        court = extracted("How to watch Smith v. Jones: Supreme Court live stream")
        self.assertNotIn("match broadcast", court)
        self.assertIn("stream", extracted("Toxic spill enters a stream near the factory"))

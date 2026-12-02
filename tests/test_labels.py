import unittest
from collections import Counter
from datetime import UTC, datetime
from math import log
from types import SimpleNamespace

import numpy as np

from observatory.labels import (
    Headline, ScoredTag, Term, TitleTerms, TopicTerms, choose_tags, choose_title, class_tf_idf,
    clean_title, deduplicate_possessive_tags, extract_terms, load_generic_labels, select_tags,
    title_options, topic_terms,
)


class TitleTests(unittest.TestCase):
    def test_cleans_known_outlets_and_editorial_prefixes(self):
        outlets = {"reuters", "bbc news", "the guardian", "sample - news"}
        expectations = {
            "  LIVE:  WATCH: The spacecraft  finally lands - Reuters ": "The spacecraft finally lands",
            "Opinion: The spacecraft finally lands | BBC News": "The spacecraft finally lands",
            "The spacecraft finally lands – The Guardian": "The spacecraft finally lands",
            "The spacecraft finally lands|BBC NEWS": "The spacecraft finally lands",
            "The spacecraft finally lands - Sample - News": "The spacecraft finally lands",
            "The spacecraft finally lands — Reuters | BBC News": "The spacecraft finally lands",
            "The spacecraft finally lands - Unknown": "The spacecraft finally lands - Unknown",
            "Reuters publishes a summer investigation": "Reuters publishes a summer investigation",
        }
        for original, clean in expectations.items():
            with self.subTest(title=original):
                self.assertEqual(clean_title(original, outlets), clean)

    @staticmethod
    def headline(identifier, day, title, vector):
        return Headline(identifier, datetime(2026, 11, day, tzinfo=UTC), title, np.array(vector))

    def test_center_uses_all_unit_vectors_and_ties_use_date_then_id(self):
        headlines = [
            self.headline(1, 6, "Mars rover discovers ancient clay", [20, 0]),
            self.headline(3, 5, "Mars rover explores ancient valleys", [2, 0]),
            self.headline(2, 5, "Mars rover reaches rocky valley", [1, 0]),
            self.headline(4, 4, "Ancient fossils", [0, 1]),
            self.headline(5, 4, "Latest news update today", [0, 1]),
        ]
        center, options = title_options(headlines, load_generic_labels())
        np.testing.assert_allclose(center, np.array([3, 2]) / np.sqrt(13))
        self.assertEqual([item.article_id for item in options], [2, 3, 1])
        self.assertEqual(choose_title(options).article_id, 2)
        self.assertIsNone(choose_title(title_options(headlines[-2:], load_generic_labels())[1]))

    def test_title_hysteresis_uses_current_cosines(self):
        headlines = [
            self.headline(1, 4, "Rover lands near Martian valley", [1, 0]),
            self.headline(2, 5, "Mars rover discovers ancient clay", [1, 0.6]),
            self.headline(3, 6, "Rover begins a new chapter", [1, 0.6]),
        ]
        _, options = title_options(headlines, ())
        self.assertGreater(options[0].score, options[-1].score)
        gap = options[0].score - options[-1].score
        self.assertEqual(choose_title(options, 1, gap + 0.01).article_id, 1)
        self.assertEqual(choose_title(options, 1, gap).article_id, 2)
        self.assertEqual(choose_title(options, 91, 0.99).article_id, 2)


class TagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import spacy
        except ImportError:
            cls.spacy = None
        else:
            cls.spacy = spacy

    def test_extraction_lemmas_entities_and_generic_words(self):
        if self.spacy is None:
            self.skipTest("Install requirements-experiments.txt for the spaCy test")
        from spacy.tokens import Doc, Span

        nlp = self.spacy.blank("en")
        words = ["Jensen", "Huang", "backs", "vaccines", "in", "New", "York", "on", "Monday",
                 "Reuters", "reports", "new", "government", "news", "at", "2", "pm"]
        pos = ["PROPN", "PROPN", "VERB", "NOUN", "ADP", "PROPN", "PROPN", "ADP", "PROPN",
               "PROPN", "VERB", "ADJ", "NOUN", "NOUN", "ADP", "NUM", "NOUN"]
        lemmas = [word.lower() for word in words]
        lemmas[2], lemmas[3], lemmas[10] = "back", "vaccine", "report"
        doc = Doc(nlp.vocab, words=words, pos=pos, lemmas=lemmas)
        doc.ents = [
            Span(doc, 0, 2, "PERSON"), Span(doc, 5, 7, "GPE"), Span(doc, 8, 9, "DATE"),
            Span(doc, 9, 10, "ORG"), Span(doc, 15, 17, "TIME"),
        ]
        terms = extract_terms(doc, {"reuters"}, load_generic_labels())
        self.assertEqual(
            {(term.key, term.text) for term in terms.terms},
            {("jensen huang", "Jensen Huang"), ("new york", "New York"), ("vaccine", "vaccine")},
        )
        self.assertTrue({"jensen", "huang", "new", "york"} <= terms.entity_components)
        try:
            model = self.spacy.load("en_core_web_sm", exclude=["parser"])
        except OSError:
            self.skipTest("Install en_core_web_sm to verify the real pipeline")
        parsed = extract_terms(model("The European Union funds vaccines for children"), set(), set())
        self.assertIn("vaccine", {term.key for term in parsed.terms})
        self.assertIn("european union", {term.key for term in parsed.terms})

    def test_topic_counts_each_title_once_and_coverage_per_event(self):
        documents = {
            1: TitleTerms(5, (Term("jensen huang", "JENSEN HUANG", True),
                              Term("chip", "chip", False)), frozenset({"jensen", "huang"})),
            2: TitleTerms(5, (Term("jensen huang", "Jensen Huang", True),
                              Term("huang", "Huang", True)), frozenset()),
            3: TitleTerms(5, (Term("jensen huang", "Jensen Huang", True),), frozenset()),
        }
        result = topic_terms(documents, {"event A": {1, 2}, "event B": {1, 3}, "event C": {3}})
        self.assertEqual(result.words, 15)
        self.assertEqual(result.counts, {"jensen huang": 3, "chip": 1})
        self.assertEqual(result.coverage, {"jensen huang": 1, "chip": 2 / 3})
        self.assertEqual(result.names, {"jensen huang": "Jensen Huang"})

    def test_c_tf_idf_matches_a_hand_calculated_example(self):
        topic = TopicTerms(10, Counter({"apple": 2, "orange": 1}), {}, {})
        result = class_tf_idf(topic, {"apple": 4, "orange": 1}, 8)
        self.assertAlmostEqual(result["apple"], 0.2 * log(3))
        self.assertAlmostEqual(result["orange"], 0.1 * log(9))
        self.assertEqual(class_tf_idf(TopicTerms(0, Counter(), {}, {}), {}, 8), {})

    def test_possessive_names_share_frequency_and_event_coverage(self):
        names = ["Huw Edwards'", "Huw Edwards", "Mauricio Pochettino’s", "Mauricio Pochettino", "McDonald’s"]
        documents = {
            index: TitleTerms(6, (Term(name.casefold(), name, True),), frozenset())
            for index, name in enumerate(names)
        }
        result = topic_terms(documents, {"a": {0, 3}, "b": {1, 2, 4}})
        self.assertEqual(result.counts, {"huw edwards": 2, "mauricio pochettino": 2, "mcdonald’s": 1})
        self.assertEqual(result.coverage, {"huw edwards": 1, "mauricio pochettino": 1, "mcdonald’s": 0.5})
        self.assertEqual(result.names, {
            "huw edwards": "Huw Edwards",
            "mauricio pochettino": "Mauricio Pochettino",
            "mcdonald’s": "McDonald’s",
        })

    def test_saved_tags_keep_names_without_possessive_duplicates(self):
        self.assertEqual(
            deduplicate_possessive_tags([
                "Huw Edwards", "HUW EDWARDS’", "BBC", "Mauricio Pochettino's", "Mauricio Pochettino",
                "McDonald's", "D’Angelo",
            ]),
            ["Huw Edwards", "BBC", "Mauricio Pochettino", "McDonald's", "D’Angelo"],
        )

    @staticmethod
    def tag(key, score, vector=(1, 0)):
        return ScoredTag(key, key, score, np.asarray(vector))

    def test_mmr_prefers_different_tags_and_stops_at_threshold(self):
        tags = (
            self.tag("apple", 1),
            self.tag("apples", 0.93),
            self.tag("orchard", 0.85, (0, 1)),
            self.tag("tree", 0.19, (0, 1)),
        )
        self.assertEqual([tag.key for tag in select_tags(tags, target=2)], ["apple", "orchard"])
        self.assertEqual(len(select_tags(tags, threshold=0.8)), 3)
        self.assertEqual(select_tags(tags, threshold=0.9), ())
        self.assertEqual(select_tags(tags, threshold=0.99), ())
        self.assertEqual(select_tags(()), ())

    def test_tag_hysteresis_compares_current_set_scores(self):
        old = ("apple", "orchard")
        apple, orchard = self.tag("apple", 0.50), self.tag("orchard", 0.50)
        tree, farm = self.tag("tree", 0.55), self.tag("farm", 0.54)
        scores = {tag.key: tag for tag in (apple, orchard, tree, farm)}
        self.assertEqual({tag.key for tag in choose_tags((tree, farm), old, scores)}, set(old))
        farm = self.tag("farm", 0.55)
        scores["farm"] = farm
        self.assertEqual(choose_tags((tree, farm), old, scores), (tree, farm))
        self.assertEqual(choose_tags((), old, {"apple": apple}), ())


class LabelReplayTests(unittest.TestCase):
    def test_replay_gives_each_topic_only_article_a_distinct_singleton_event(self):
        from experiments.label_benchmark import Groups, gold_replay_assignments

        assignments, singletons = gold_replay_assignments([
            (1, "annotated-a", "topic", "reviewed_event"),
            (1, "annotated-b", "topic", "reviewed_event"),
            (2, None, "topic", "reviewed_topic"),
            (3, None, "topic", "reviewed_topic"),
            (4, None, "other-topic", "reviewed_topic"),
            (5, "standalone-event", None, "reviewed_event"),
        ])
        self.assertEqual(assignments[1], [("annotated-a", "topic"), ("annotated-b", "topic")])
        self.assertEqual(len(singletons), 3)
        groups = Groups()
        groups.add((SimpleNamespace(id=identifier) for identifier in assignments), 1800, assignments)
        self.assertEqual(groups.topics["topic"].events, {
            "annotated-a": {1}, "annotated-b": {1},
            assignments[2][0][0]: {2}, assignments[3][0][0]: {3},
        })
        self.assertEqual(groups.topics["other-topic"].events, {assignments[4][0][0]: {4}})
        self.assertEqual(set(groups.events["standalone-event"].members), {5})
        self.assertEqual({key for key in groups.events if key in singletons}, singletons)
        self.assertTrue(all(len(groups.events[key].members) == 1 for key in singletons))

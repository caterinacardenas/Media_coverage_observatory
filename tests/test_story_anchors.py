from datetime import timedelta
from math import cos, radians, sin
import unittest

import numpy as np

from experiments.clustering.story_anchors import (
    AnchorIndex, NameLexicon, distinct, episode_conflict, episode_facts,
)
from experiments.clustering.story_benchmark import run_replay
from experiments.clustering.story_input import Reference
from observatory.clustering import ClusteringSettings
from tests.test_story_replay import START, article

# Mid-sentence capitalized mentions teach the lexicon which words are names.
PRIMER = (
    "Officials said Leny Yoro and Manchester United spoke. Then Leny Yoro met Manchester United again. "
    "Fans saw Leny Yoro with Manchester United at Anfield and Anfield staff."
)


def replay(items, event_for, story_for, angles=None, **anchor):
    reference = Reference(event_for, story_for, {e: story_for[i] for i, e in event_for.items()}, {})
    vectors = {}
    for item in items:
        angle = radians((angles or {}).get(item.id, 0))
        vectors[item.id] = np.array([cos(angle), sin(angle)], dtype=np.float32)
    audit = []
    run_replay(
        items, vectors, reference, ClusteringSettings(), ("evidence", "evidence_anchor"),
        [START + timedelta(hours=max(i.id for i in items))], audit.append,
        options={"review_hours": 48, "neighbors": 10, "similarity": 0.65, **anchor},
        live_label="opening", title_seed=3,
    )
    return audit


def decision(audit, rule, incoming):
    return next(row for row in audit if row["rule"] == rule and row["event_input"] == "gold"
                and row["incoming_article"] == incoming)


class NameLexiconTests(unittest.TestCase):
    def test_names_are_learned_online_and_kept_whole(self):
        lexicon = NameLexicon()
        headline = article(9, 0, "Leny Yoro ban overturned by Manchester United appeal")
        self.assertEqual(lexicon.anchors(headline), frozenset())
        lexicon.observe(article(1, 0, "Primer", description=PRIMER))
        anchors = lexicon.anchors(headline)
        self.assertIn("leny yoro", anchors)
        self.assertIn("manchester united", anchors)
        self.assertNotIn("ban", anchors)
        self.assertEqual(distinct(anchors), {"leny yoro", "manchester united"})

    def test_alphanumeric_identifiers_need_no_capitalization_history(self):
        anchors = NameLexicon().anchors(article(1, 0, "Talks at COP31 stall over Section 301 tariffs"))
        self.assertIn("cop31", anchors)
        self.assertNotIn("301", anchors)

    def test_window_frequency_counts_only_recent_events(self):
        index = AnchorIndex()
        index.add("yoro", 1, START)
        index.add("yoro", 2, START + timedelta(days=10))
        self.assertEqual(index.frequency("yoro", START + timedelta(days=11), timedelta(days=7)), 1)
        self.assertEqual(index.recent_events("yoro", START + timedelta(days=11), timedelta(days=7)), [2])


class AnchorRuleTests(unittest.TestCase):
    def items(self, follow_up):
        return [
            article(1, 0, "Primer", description=PRIMER, publisher="p"),
            article(2, 1, "Leny Yoro sent off as Manchester United lose at Anfield"),
            article(3, 2, follow_up, publisher="b"),
        ]

    def test_two_shared_rare_names_link_a_close_follow_up(self):
        audit = replay(
            self.items("Manchester United to appeal Leny Yoro red card"),
            {1: 1, 2: 2, 3: 3}, {1: 9, 2: 1, 3: 1}, angles={1: 180, 3: 30},
        )
        self.assertEqual(decision(audit, "evidence", 3)["status"], "pending")
        linked = decision(audit, "evidence_anchor", 3)
        self.assertEqual(linked["reason"], "shared_anchor")
        self.assertEqual(linked["topic"], 2)
        record = next(c for c in linked["candidates"] if c["topic"] == 2)
        self.assertEqual(record["anchor"]["anchors"], ["leny yoro", "manchester united"])

    def test_one_shared_name_is_not_enough(self):
        audit = replay(
            self.items("Manchester United confirm January transfer budget"),
            {1: 1, 2: 2, 3: 3}, {1: 9, 2: 1, 3: 2}, angles={1: 180, 3: 10},
        )
        self.assertEqual(decision(audit, "evidence_anchor", 3)["status"], "pending")

    def test_distant_text_with_the_same_names_is_not_linked(self):
        audit = replay(
            self.items("Manchester United to appeal Leny Yoro red card"),
            {1: 1, 2: 2, 3: 3}, {1: 9, 2: 1, 3: 2}, angles={1: 180, 3: 60},
        )
        self.assertEqual(decision(audit, "evidence_anchor", 3)["status"], "pending")

    def test_frequent_names_do_not_count(self):
        audit = replay(
            self.items("Manchester United to appeal Leny Yoro red card"),
            {1: 1, 2: 2, 3: 3}, {1: 9, 2: 1, 3: 1}, angles={1: 180, 3: 30}, anchor_df=0,
        )
        self.assertEqual(decision(audit, "evidence_anchor", 3)["status"], "pending")


TEAMS = "Boston Celtics, Golden State Warriors, Sacramento Kings"


class EpisodeTests(unittest.TestCase):
    def setUp(self):
        self.lexicon = NameLexicon()
        self.lexicon.observe(article(1, 0, "x", description=" ".join(f"Then {TEAMS} played." for _ in range(3))))

    def facts(self, title, description=""):
        return episode_facts(self.lexicon, article(2, 0, title, description=description))

    def test_different_opponent_for_a_shared_team_conflicts(self):
        first = self.facts("Boston Celtics beat Golden State Warriors")
        second = self.facts("Boston Celtics edge Sacramento Kings in overtime")
        self.assertEqual(episode_conflict(first, second), "different_opponent")

    def test_partial_team_names_describe_the_same_matchup(self):
        first = self.facts("Boston Celtics beat Golden State Warriors")
        second = self.facts("Celtics vs Warriors: what we learned")
        self.assertIsNone(episode_conflict(first, second))

    def test_scores_must_agree_in_either_order(self):
        self.assertIsNone(episode_conflict(self.facts("Celtics 110-102 Warriors"), self.facts("Warriors lose 102-110")))
        self.assertEqual(episode_conflict(self.facts("Celtics win 110-102"), self.facts("Celtics win 99-90")),
                         "different_score")

    def test_seasons_times_and_compounds_are_not_scores(self):
        self.assertEqual(self.facts("2026-27 preview at 7-30pm after a 41-point night")[1], frozenset())


class ProportionalLimitTests(unittest.TestCase):
    def test_share_scales_the_rarity_limit_with_recent_events(self):
        from experiments.clustering.story_replay import AnchorTopics
        from observatory.clustering import ClusteringSettings
        rule = AnchorTopics(ClusteringSettings(), 2, anchor_share=0.01)
        rule.event_times = [(START + timedelta(days=d)).timestamp() for d in range(0, 40) for _ in range(10)]
        self.assertEqual(rule._limit(START + timedelta(days=39)), 2)
        self.assertEqual(AnchorTopics(ClusteringSettings(), 2, anchor_df=7)._limit(START), 7)


if __name__ == "__main__":
    unittest.main()

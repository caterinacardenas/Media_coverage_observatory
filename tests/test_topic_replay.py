from datetime import UTC, datetime, timedelta
from math import cos, radians, sin
import unittest

import numpy as np

from experiments.clustering.dataset import Article
from experiments.clustering.topic_replay import TopicMatch, TopicReplay, TopicTrial
from observatory.clustering import ClusteringSettings
from observatory.models import utc_text


START = datetime(2026, 11, 4, tzinfo=UTC)
RULE = TopicMatch(0.76, 0.86, 0.76)


def add(replay, identifier, hours, angle):
    at = START + timedelta(hours=hours)
    article = Article(identifier, "Orion acquisition update", "", "en", utc_text(at), at.date().isoformat())
    vector = np.array([cos(radians(angle)), sin(radians(angle))], dtype=np.float32)
    replay.add(article, vector)


class TopicReplayTests(unittest.TestCase):
    def test_recent_member_can_link_a_development_far_from_the_topic_anchor(self):
        baseline, recent = TopicTrial(), TopicTrial(RULE)
        replay = TopicReplay({1: 1, 2: 2, 3: 3}, ClusteringSettings(), [baseline, recent])
        add(replay, 1, 0, 0)
        add(replay, 2, 1, 30)
        add(replay, 3, 2, 52)
        self.assertEqual(baseline.assignments, {1: 1, 2: 1, 3: 3})
        self.assertEqual(recent.assignments, {1: 1, 2: 1, 3: 1})

    def test_retry_uses_new_evidence_and_moves_only_the_singleton(self):
        recent, retry = TopicTrial(RULE), TopicTrial(RULE, retry=True)
        replay = TopicReplay({1: 1, 2: 2, 3: 2, 4: 2}, ClusteringSettings(), [recent, retry])
        add(replay, 1, 0, 0)
        add(replay, 2, 1, 45)
        self.assertEqual(retry.assignments[2], 2)

        add(replay, 3, 2, 0)
        add(replay, 4, 3, 0)
        self.assertEqual(recent.assignments[2], 2)
        self.assertEqual(retry.assignments, {1: 1, 2: 1})
        self.assertEqual(dict(retry.sizes), {1: 2})
        self.assertEqual((retry.attempts, retry.moves), (1, 1))
        self.assertCountEqual(retry.topics["en"], [1])
        np.testing.assert_allclose(
            retry.topics["en"][1].vector_sum,
            replay.events["en"][1].centroid + replay.events["en"][2].centroid,
        )

    def test_deadline_is_processed_before_later_articles(self):
        retry = TopicTrial(RULE, retry=True)
        replay = TopicReplay({1: 1, 2: 1}, ClusteringSettings(), [retry])
        add(replay, 1, 0, 0)
        replay.flush(START + timedelta(hours=23))
        self.assertEqual(retry.attempts, 0)
        add(replay, 2, 25, 45)
        self.assertEqual((retry.attempts, retry.moves), (1, 0))
        self.assertEqual(retry.assignments, {1: 1})

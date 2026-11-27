from contextlib import closing
import unittest

from experiments.clustering.cross_encoder import (
    cached_pair_scores, open_pair_cache, symmetric_scores,
)
from experiments.clustering.dataset import Article


class CrossEncoderTests(unittest.TestCase):
    def test_applies_sigmoid_before_averaging_both_orders(self):
        calls = []

        def predict(pairs):
            calls.extend(pairs)
            return [2.0 if pair == ("first", "second") else 0.0 for pair in pairs]

        forward = symmetric_scores(predict, [("first", "second")])
        reverse = symmetric_scores(predict, [("second", "first")])

        self.assertEqual(calls, [
            ("first", "second"), ("second", "first"),
            ("second", "first"), ("first", "second"),
        ])
        self.assertAlmostEqual(float(forward[0]), (0.88079708 + 0.5) / 2)
        self.assertEqual(float(forward[0]), float(reverse[0]))

    def test_reuses_cached_score_for_reverse_order(self):
        left = Article(1, "Title A", "Description", "en", "", "")
        right = Article(2, "Title B", "Description", "en", "", "")

        def predict(pairs):
            self.assertEqual(len(pairs), 2)
            return [2.0, 0.0]

        with closing(open_pair_cache(":memory:")) as db:
            original, computed = cached_pair_scores(db, predict, [(left, right)])
            self.assertEqual(computed, 1)
            reverse, computed = cached_pair_scores(db, predict, [(right, left)])
            self.assertEqual(computed, 0)
            self.assertEqual(original, reverse)

import unittest

from experiments.clustering.bootstrap import percentile_intervals
from experiments.clustering.metrics import clustering_metrics, curated_pairs
from experiments.clustering.report import recommendation


class BenchmarkMetricsTests(unittest.TestCase):
    def test_merge_metrics(self):
        result = clustering_metrics({1: "a", 2: "a", 3: "b"}, {1: 0, 2: 0, 3: 0})
        self.assertEqual(result["pairwise"]["tp"], 1)
        self.assertEqual(result["pairwise"]["fp"], 2)
        self.assertAlmostEqual(result["bcubed"]["precision"], 5 / 9)
        self.assertEqual(result["bcubed"]["recall"], 1)
        self.assertAlmostEqual(result["bcubed"]["f05"], 25 / 41)
        self.assertEqual(result["ari"], 0)
        self.assertEqual(result["v_measure"], 0)
        self.assertEqual(result["mixed_predicted_groups"], 1)

    def test_split_and_singletons(self):
        result = clustering_metrics({1: "a", 2: "a", 3: "b"}, {1: 1, 2: 2, 3: 3})
        self.assertEqual(result["split_gold_groups"], 1)
        self.assertEqual(result["singleton_share"], 1)
        self.assertEqual(result["bcubed"]["precision"], 1)
        self.assertAlmostEqual(result["bcubed"]["recall"], 2 / 3)

    def test_ambiguous_pair_is_excluded_and_counted(self):
        result = curated_pairs([(1, 2, "same"), (1, 3, "ambiguous")], {1: 8, 2: 8, 3: 8})
        self.assertEqual((result["pairs"], result["ambiguous"], result["fp"]), (1, 1, 0))

    def test_bootstrap_preserves_a_perfect_partition(self):
        gold = {1: "a", 2: "a", 3: "b", 4: "c"}
        predicted = {1: 5, 2: 5, 3: 6, 4: 7}
        result = percentile_intervals(gold, predicted, gold, 50, 42)
        for metric in ("pairwise_f1", "bcubed_f05", "ari", "v_measure"):
            self.assertAlmostEqual(result[metric][0], 1)
            self.assertAlmostEqual(result[metric][1], 1)

    def test_recommendation_prefers_the_simpler_model_with_an_overlapping_interval(self):
        def record(model, family, point, interval):
            return {"model": model, "family": family,
                    "events": {"bcubed": {"f05": point}, "ci95": {"bcubed_f05": interval}},
                    "costs": {"holdout_active_cycles": {"mean_seconds": 1}, "peak_replay_rss_kib": 100}}

        best_point = record("mxbai-embed-large", "D-locked", 0.97, [0.95, 0.98])
        tied = record("snowflake-arctic-embed:33m", "A", 0.96, [0.94, 0.97])
        outside = record("embeddinggemma", "A", 0.90, [0.89, 0.92])
        selected, best, candidates = recommendation(
            [best_point, tied, outside],
            {"mxbai-embed-large": 2.5, "snowflake-arctic-embed:33m": 18, "embeddinggemma": 4.4},
        )
        self.assertIs(selected, tied)
        self.assertIs(best, best_point)
        self.assertEqual(candidates, [best_point, tied])

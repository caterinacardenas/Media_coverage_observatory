import unittest

import numpy as np

from experiments.clustering.graph import Node, TemporalNeighbors, constrain_span, graph_trace, run_graph


HOUR = 3600


def node(identifier, hour, vector=(1.0, 0.0), language="en"):
    return Node(identifier, language, hour * HOUR, hour * HOUR,
                np.asarray(vector, dtype=np.float32), identifier)


class BenchmarkGraphTests(unittest.TestCase):
    def test_edges_require_reciprocity_language_and_time(self):
        index = TemporalNeighbors(0.70, 96 * HOUR, [1])
        added, _ = index.update({
            1: node(1, 0), 2: node(2, 1, (0.8, 0.6)),
            3: node(3, 1, language="it"), 4: node(4, 98),
        }, ())[1]
        self.assertEqual([(edge.left, edge.right) for edge in added], [(1, 2)])
        added, removed = index.update({5: node(5, 2)}, ())[1]
        self.assertEqual([(edge.left, edge.right) for edge in added], [(1, 5)])
        self.assertEqual(removed, [(1, 2)])

    def test_changed_event_loses_obsolete_topic_edge(self):
        index = TemporalNeighbors(0.70, 28 * 24 * HOUR, [2])
        index.update({1: node(1, 0), 2: node(2, 1)}, ())
        added, removed = index.update({1: node(1, 0, (0.0, 1.0))}, ())[2]
        self.assertEqual(added, [])
        self.assertEqual(removed, [(1, 2)])

    def test_locked_articles_keep_ids_through_renumbering(self):
        batches = [
            (HOUR, {1: node(1, 0), 2: node(2, 0, (0.0, 1.0))}, ()),
            (14 * HOUR, {3: node(3, 14), 4: node(4, 14), 5: node(5, 14)}, ()),
        ]
        trace = list(graph_trace(batches, 0.70, 96 * HOUR, [5]))
        result = run_graph(
            trace, {"minimum": 0.70, "resolution": 0.25, "k": 5, "movable_hours": 12},
            42, save_history=True,
        )
        self.assertEqual(result.pinned, 2)
        self.assertEqual(result.moved, 0)
        for identifier in (1, 2):
            self.assertEqual(result.history[0][1][identifier], result.assignments[identifier])
        self.assertEqual(result.assignments[1], result.assignments[3])
        self.assertNotEqual(result.assignments[1], result.assignments[2])

    def test_a_temporal_chain_cannot_extend_a_fixed_event_past_fourteen_days(self):
        nodes = {i: node(i, (i - 1) * 96) for i in range(1, 6)}
        groups = constrain_span([[1, 2, 3, 4, 5]], nodes, {1, 2}, 14 * 24 * HOUR)
        self.assertEqual(groups, [[1, 2, 3, 4], [5]])

    def test_inline_and_cached_cross_scores_produce_the_same_partition(self):
        batches = [(HOUR, {1: node(1, 0), 2: node(2, 0, (0.8, 0.6))}, ())]
        trace = list(graph_trace(batches, 0.70, 96 * HOUR, [5]))
        settings = {"minimum": 0.70, "resolution": 0.25, "k": 5, "movable_hours": 12,
                    "paraphrase": 0.90, "cross_threshold": 0.50}
        scores = {(1, 2): 0.8}
        fetched = []

        def score_pairs(pairs):
            fetched.extend(pairs)
            return {pair: scores[pair] for pair in pairs}

        calibrated = run_graph(trace, settings, 42, scores=scores)
        measured = run_graph(trace, settings, 42, score_pairs=score_pairs)
        self.assertEqual(fetched, [(1, 2)])
        self.assertEqual(calibrated.assignments, measured.assignments)

from datetime import UTC, datetime, timedelta
from math import cos, radians, sin
import json
import unittest

import numpy as np

from experiments.clustering.story_benchmark import run_replay
from experiments.clustering.story_input import ObservedArticle, Reference
from observatory.clustering import ClusteringSettings
from observatory.models import utc_text
from observatory.story_evidence import extract_evidence


START = datetime(2026, 11, 12, 12, tzinfo=UTC)


def article(identifier, hour, title, *, description="", day=12, publisher="a"):
    published = START.replace(day=day)
    return ObservedArticle(
        identifier, title, description, "en", utc_text(published), published.date().isoformat(),
        publisher, publisher.upper(), START + timedelta(hours=hour), True,
    )


def evaluate(articles, event_for, story_for, checkpoints, *, angles=None, review_hours=48, rules=("live", "evidence"), neighbors=10):
    event_topics = {event: story_for[i] for i, event in event_for.items() if i in story_for}
    reference = Reference(event_for, story_for, event_topics, {})
    vectors = {}
    for item in articles:
        angle = radians((angles or {}).get(item.id, 0))
        vectors[item.id] = np.array([cos(angle), sin(angle)], dtype=np.float32)
    audit = []
    results, title_pairs, title_keys = run_replay(
        articles, vectors, reference, ClusteringSettings(), rules,
        [START + timedelta(hours=hour) for hour in checkpoints], audit.append,
        options={"review_hours": review_hours, "neighbors": neighbors, "similarity": 0.65},
        live_label="opening", title_seed=3,
    )
    return results["snapshots"], audit, title_pairs, title_keys


class StoryReplayTests(unittest.TestCase):
    def test_unrelated_viewing_guides_have_no_attachment_evidence(self):
        items = [
            article(1, 0, "Where to watch Arsenal vs Chelsea in the Premier League on November 10"),
            article(2, 1, "How to watch Liverpool vs Everton in the Premier League on November 10"),
        ]
        snapshots, audit, _, _ = evaluate(items, {1: 1, 2: 2}, {1: 1, 2: 2}, [1])
        rules = snapshots[0]["results"]["gold"]
        self.assertEqual(rules["live"]["article_topics"]["mixed_units"], 1)
        self.assertEqual(rules["evidence"]["article_topics"]["mixed_units"], 0)
        decision = next(row for row in audit if row["rule"] == "evidence" and row["event_input"] == "gold"
                        and row["incoming_article"] == 2)
        self.assertEqual(decision["status"], "pending")
        self.assertEqual(decision["candidates"][0]["via"], ["recent_event"])
        self.assertEqual(decision["candidates"][0]["evidence"], [])

    def test_a_single_paraphrased_follow_up_can_link_via_exact_reference(self):
        items = [
            article(1, 0, "New York court struck down the congestion charge on November 3"),
            article(2, 1, "City appeals November 3 ruling that blocked New York’s downtown toll"),
        ]
        snapshots, audit, _, _ = evaluate(items, {1: 1, 2: 2}, {1: 1, 2: 1}, [1], angles={2: 70})
        score = snapshots[0]["results"]["gold"]["evidence"]["event_topics"]
        self.assertEqual(score["fragmented_units"], 0)
        decision = next(row for row in audit if row["rule"] == "evidence" and row["event_input"] == "gold"
                        and row["incoming_article"] == 2)
        self.assertEqual(decision["reason"], "concrete_continuation")
        self.assertEqual(decision["candidates"][0]["via"], ["identifier"])
        self.assertEqual({e["article_id"] for e in decision["candidates"][0]["evidence"]}, {1, 2})
        self.assertEqual(decision["correct_earlier_topics"][0]["outcome"], "attached")

    def test_late_evidence_moves_the_entire_event_and_keeps_the_budget_title(self):
        items = [
            article(1, 0, "Ghana’s 2027 budget expands education funding"),
            article(2, 1, "Ghana announces a prison allocation", day=11),
            article(3, 2, "Prison funding confirmed in Ghana", day=11),
            article(4, 3, "Ministry explains prison allocation",
                    description="Ghana allocates prison funding in its 2027 budget.", day=12, publisher="b"),
            article(5, 25, "Parliament debates Ghana’s 2027 budget", day=12, publisher="b"),
        ]
        snapshots, audit, pairs, keys = evaluate(
            items, {1: 10, 2: 11, 3: 11, 4: 11, 5: 12}, dict.fromkeys(range(1, 6), 7),
            [0, 2, 3, 25], angles={2: 35, 3: 35, 4: 35, 5: 70},
        )
        pages = [snapshot["results"]["gold"]["evidence"]["dashboard"][0] for snapshot in snapshots]
        self.assertEqual([page["missing_articles"] for page in pages], [0, 1, 0, 0])
        self.assertEqual([page["page_articles"] for page in pages], [1, 2, 4, 5])
        self.assertEqual([pages[i]["page_title"] for i in (0, 2, 3)], ["Ghana’s 2027 budget"] * 3)
        final_bins = {row["day"]: row for row in pages[-1]["bins"]}
        self.assertEqual((final_bins["2026-11-11"]["page_articles"], final_bins["2026-11-11"]["page_outlets"]), (2, 1))
        self.assertEqual((final_bins["2026-11-12"]["page_articles"], final_bins["2026-11-12"]["page_outlets"]), (3, 2))
        self.assertTrue(pages[-1]["peak_bin_correct"])
        self.assertTrue(pages[-1]["peak_contributor_identifiable"])
        self.assertEqual(len(pairs), len(keys))
        self.assertEqual({pair["id"] for pair in pairs}, {key["id"] for key in keys})
        self.assertTrue(all("rule" not in pair and "gold_topic" not in pair for pair in pairs))
        self.assertTrue(any(row["event_input"] == "gold" and row["rule"] == "evidence"
                            and row["incoming_article"] == 4 and row.get("reason") == "shared_identifier"
                            for row in audit))

    def test_late_article_does_not_change_membership_after_the_review_deadline(self):
        items = [
            article(1, 0, "Ghana’s 2027 budget expands education funding"),
            article(2, 1, "Ghana announces a prison allocation"),
            article(3, 27, "Ghana allocates prison funding in its 2027 budget"),
        ]
        snapshots, audit, _, _ = evaluate(
            items, {1: 1, 2: 2, 3: 2}, {1: 1, 2: 1, 3: 1}, [1, 26, 27],
            review_hours=24, rules=("evidence",),
        )
        self.assertEqual(snapshots[-1]["results"]["gold"]["evidence"]["article_topics"]["fragmented_units"], 1)
        expiry = [row for row in audit if row["event_input"] == "gold" and row["event"] == 2
                  and row["reason"] == "review_window_elapsed"]
        self.assertEqual(len(expiry), 1)
        self.assertEqual(expiry[0]["at"], utc_text(START + timedelta(hours=26)))

    def test_conflicting_fixture_date_blocks_shared_round(self):
        items = [
            article(1, 0, "Arsenal vs Chelsea postponed in Premier League matchday 12 on November 10"),
            article(2, 1, "Arsenal beats Chelsea in Premier League matchday 12 on November 11"),
        ]
        snapshots, audit, _, _ = evaluate(items, {1: 1, 2: 2}, {1: 1, 2: 2}, [1], rules=("evidence",))
        decision = next(row for row in audit if row["event_input"] == "gold" and row["incoming_article"] == 2)
        self.assertEqual(decision["reason"], "conflicting_identifiers")
        self.assertEqual(decision["candidates"][0]["evidence"][0]["kind"], "fixture_date")
        self.assertEqual(snapshots[0]["results"]["gold"]["evidence"]["event_topics"]["mixed_units"], 0)

    def test_page_scoring_includes_unjudged_articles_and_deduplicates_outlets(self):
        items = [
            article(1, 0, "Ghana budget news about schools"),
            article(2, 1, "Ghana budget news about prisons"),
            article(3, 2, "Ghana budget news about debate", publisher="b"),
            article(4, 3, "Ghana budget news about local taxes", publisher="b"),
        ]
        snapshots, _, _, _ = evaluate(items, {1: 1, 2: 2, 3: 3}, {1: 5, 2: 5, 3: 6}, [3], rules=("live",))
        page = snapshots[0]["results"]["gold"]["live"]["dashboard"][0]
        self.assertEqual((page["gold_articles"], page["page_articles"]), (2, 4))
        self.assertEqual((page["unrelated_articles"], page["unjudged_extra_articles"]), (1, 1))
        self.assertEqual(page["outlet_absolute_bin_error"], 1)

    def test_exact_docket_is_scoped_to_the_named_court(self):
        items = [
            article(1, 0, "California Supreme Court dismisses Case No. 24-1234"),
            article(2, 1, "Ontario Supreme Court hears Case No. 24-1234"),
            article(3, 2, "California Supreme Court orders Case No. 24-1234 reopened"),
        ]
        self.assertNotEqual(extract_evidence(items[0])[0].key, extract_evidence(items[1])[0].key)
        snapshots, _, _, _ = evaluate(items, {1: 1, 2: 2, 3: 3}, {1: 1, 2: 2, 3: 1}, [2], rules=("evidence",))
        self.assertEqual(snapshots[0]["results"]["gold"]["evidence"]["event_topics"]["pairwise"]["f1"], 1)

    def test_named_edition_and_reported_action_are_both_required(self):
        items = [
            article(1, 0, "Delegates open COP31 climate negotiations"),
            article(2, 1, "COP31 climate conference reaches agreement on emissions"),
            article(3, 2, "New mayor resigns after COP31 climate agreement"),
            article(4, 3, "COP32 climate conference host announced"),
        ]
        snapshots, audit, _, _ = evaluate(
            items, {i: i for i in range(1, 5)}, {1: 1, 2: 1, 3: 3, 4: 4},
            [3], rules=("evidence",),
        )
        self.assertEqual(snapshots[0]["results"]["gold"]["evidence"]["article_topics"]["pairwise"]["f1"], 1)
        self.assertFalse(extract_evidence(items[2]))
        decisions = [row for row in audit if row["event_input"] == "gold" and row["incoming_article"] == 4]
        self.assertEqual(decisions[0]["reason"], "conflicting_identifiers")

    def test_pending_candidates_can_be_reconsidered_when_earlier_evidence_changes(self):
        items = [
            article(1, 0, "New York court considers the downtown toll"),
            article(2, 1, "City appeals November 3 ruling that blocked New York’s downtown toll"),
            article(3, 2, "New York court struck down the congestion charge on November 3", day=10),
        ]
        snapshots, audit, _, _ = evaluate(items, {1: 1, 2: 2, 3: 1}, {1: 5, 2: 5, 3: 5},
                                         [1, 2], rules=("evidence",))
        self.assertEqual(snapshots[0]["results"]["gold"]["evidence"]["article_topics"]["fragmented_units"], 1)
        self.assertEqual(snapshots[1]["results"]["gold"]["evidence"]["article_topics"]["fragmented_units"], 0)
        self.assertTrue(any(row["event_input"] == "gold" and row.get("moved_events") == [2]
                            and row["incoming_article"] == 3 for row in audit))

    def test_title_refines_from_round_to_date_when_both_developments_report_it(self):
        items = [
            article(1, 0, "Arsenal vs Chelsea postponed in Premier League matchday 12"),
            article(2, 1, "Arsenal beats Chelsea in Premier League matchday 12 on November 10"),
            article(3, 2, "Arsenal vs Chelsea postponed in Premier League matchday 12 on November 10"),
        ]
        snapshots, _, _, _ = evaluate(items, {1: 1, 2: 2, 3: 1}, {1: 1, 2: 1, 3: 1},
                                     [1, 2], rules=("evidence",))
        titles = [item["results"]["gold"]["evidence"]["dashboard"][0]["page_title"] for item in snapshots]
        self.assertIn("round 12", titles[0])
        self.assertIn("November 10, 2026", titles[1])

    def test_indexed_match_uses_worker_time_window_anchor_and_tie_break(self):
        from experiments.clustering.replay import ClusterIndex
        from observatory.clustering import Cluster, _best_match

        gap = timedelta(days=1)
        vector = np.array([1.0, 0.0], dtype=np.float32)
        different_anchor = np.array([0.6, 0.8], dtype=np.float32)
        today = utc_text(START)
        yesterday = utc_text(START - gap)
        too_old = utc_text(START - 2 * gap)
        clusters = [
            Cluster(1, "Ghana budget", too_old, too_old, vector, vector, vector),
            Cluster(2, "Ghana budget", today, today, different_anchor, vector, vector),
            Cluster(3, "Ghana budget", yesterday, yesterday, vector, vector, vector),
            Cluster(4, "Ghana budget", today, today, vector, vector, vector),
        ]
        index = ClusterIndex(vector)
        for cluster in clusters:
            index.store(cluster)
        ranked, score = index.match(vector, START, gap, 0.8, title="Ghana budget", terms=1)
        live, expected = _best_match(
            clusters, vector, yesterday, utc_text(START + gap), 0.8, title="Ghana budget", min_shared_terms=1,
        )
        self.assertEqual((ranked.id, score), (live.id, expected))
        self.assertEqual(ranked.id, 3)

    def test_expansion_surfaces_continuation_when_nearby_events_share_one_topic(self):
        items = [
            article(1, 0, "New York court struck down the congestion charge on November 3"),
            article(2, 1, "Ghana’s 2027 budget expands education funding"),
            article(3, 2, "Parliament debates Ghana’s 2027 budget"),
            article(4, 3, "City appeals November 3 ruling that blocked New York’s downtown toll"),
        ]
        snapshots, audit, _, _ = evaluate(
            items, {i: i for i in range(1, 5)}, {1: 1, 2: 2, 3: 2, 4: 1},
            [3], angles={1: 40}, rules=("evidence", "evidence_expanded"), neighbors=2,
        )
        decisions = {row["rule"]: row for row in audit if row["event_input"] == "gold" and row["event"] == 4}
        # Exact retrieval already covers every pair the gate can accept. Use a
        # shortened prefix to assert the distinct-topic path on the same vectors.
        for rule, row in decisions.items():
            direct = next(candidate for candidate in row["candidates"] if candidate["topic"] == 1)
            self.assertEqual(direct["via"], ["identifier"])
            self.assertEqual(row["reason"], "concrete_continuation")
        rules = snapshots[0]["results"]["gold"]
        self.assertEqual(rules["evidence"]["article_topics"], rules["evidence_expanded"]["article_topics"])

        items[3] = article(4, 3, "City appeals ruling blocking downtown toll")
        _, audit, _, _ = evaluate(
            items, {i: i for i in range(1, 5)}, {1: 1, 2: 2, 3: 2, 4: 1},
            [3], angles={1: 40}, rules=("evidence", "evidence_expanded"), neighbors=2,
        )
        decisions = {row["rule"]: row for row in audit if row["event_input"] == "gold" and row["event"] == 4}
        self.assertNotIn(1, [candidate["topic"] for candidate in decisions["evidence"]["candidates"]])
        widened = next(candidate for candidate in decisions["evidence_expanded"]["candidates"] if candidate["topic"] == 1)
        self.assertEqual(widened["via"], ["recent_event_expansion"])
        self.assertEqual(widened["outcome"], "no_action_link")

    def test_expansion_rejects_highly_similar_unrelated_coverage(self):
        items = [
            article(1, 0, "Ghana’s 2027 budget expands education funding"),
            article(2, 1, "Parliament debates Ghana’s 2027 budget"),
            article(3, 2, "Where to watch Arsenal vs Chelsea in the Premier League on November 10"),
            article(4, 3, "How to watch Liverpool vs Everton in the Premier League on November 10"),
        ]
        _, audit, _, _ = evaluate(
            items, {i: i for i in range(1, 5)}, {1: 1, 2: 1, 3: 3, 4: 4},
            [3], rules=("evidence", "evidence_expanded"), neighbors=2,
        )
        row = next(item for item in audit if item["rule"] == "evidence_expanded"
                   and item["event_input"] == "gold" and item["event"] == 4)
        unrelated = next(candidate for candidate in row["candidates"] if candidate["topic"] == 3)
        self.assertEqual(unrelated["via"], ["recent_event_expansion"])
        self.assertEqual(unrelated["similarity"], 1.0)
        self.assertEqual(unrelated["outcome"], "no_action_link")
        self.assertEqual(row["status"], "pending")

    def test_retrieval_counts_each_event_once_and_censors_open_reviews(self):
        items = [
            article(1, 0, "Ghana’s 2027 budget expands education funding"),
            article(2, 1, "Ghana announces a prison allocation"),
            article(3, 2, "Ghana allocates prison funding in its 2027 budget"),
        ]
        snapshots, _, _, _ = evaluate(
            items, {1: 1, 2: 2, 3: 2}, {1: 1, 2: 1, 3: 1}, [2, 27], review_hours=24,
            rules=("evidence", "evidence_expanded"),
        )
        for snapshot, censored in zip(snapshots, (1, 0), strict=True):
            for rule in ("evidence", "evidence_expanded"):
                metric = snapshot["results"]["gold"][rule]["retrieval"]
                self.assertEqual(metric["first_all"], {"eligible": 1, "retrieved": 1, "attached": 0})
                self.assertEqual(metric["right_censored"], censored)
                self.assertEqual(metric["after_review"], {"eligible": 1-censored, "retrieved": 1-censored,
                                                          "attached": 1-censored})

import tempfile
import unittest
from pathlib import Path

from experiments.label_review import (
    completed_groups, create_app, freeze_sample, load_sample, prepare_summary, ratings,
)


class LabelReviewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "review.sqlite3"
        self.records = []
        self.details = {}
        self.protocol = {
            "seed": 42, "requested": {"topic": 4, "event": 4}, "overlap": 0.2, "format": 1,
        }
        identifier = 0
        for origin in ("gold", "predicted"):
            for kind, count in (("topic", 3), ("event", 4)):
                for group in range(count):
                    members = []
                    for _ in range(3 if kind == "topic" else 1):
                        identifier += 1
                        members.append(identifier)
                        self.details[identifier] = {
                            "title": f"Report on sample article {identifier}",
                            "description": "Synthetic description",
                            "publisher": "Example Press",
                            "published": "18/11/2026 · 12:00",
                            "url": "https://example.test/article",
                        }
                    self.records.append({
                        "origin": origin, "kind": kind, "group": group, "article_ids": members,
                        "events": {str(member): [member] for member in members} if kind == "topic" else {},
                        "inferred_event_count": 0,
                        "baseline_title": "A first report on the mission",
                        "label_title": "Mission control tracks the spacecraft",
                        "label_tags": ["Spacecraft", "mission"] if kind == "topic" else [],
                    })
        self.records.append({**self.records[0], "group": 9, "events": {"one": self.records[0]["article_ids"]}})
        self.sample = freeze_sample(self.database, self.records, self.details, self.protocol)
        self.first, self.second = self.sample["reviewers"]
        self.client = create_app(self.database).test_client()

    def group(self, identifier):
        return next(case for case in self.sample["groups"] if case["id"] == identifier)

    @staticmethod
    def review_url(reviewer, identifier):
        position = next(index for index, row in enumerate(reviewer["assignments"], 1) if row["group"] == identifier)
        return f"/r/{reviewer['token']}/groups/{position}"

    def test_sample_is_balanced_frozen_and_shared_by_the_two_reviewers(self):
        summary = prepare_summary(self.sample)
        self.assertEqual(summary["sample"], {
            "topic": {"gold": 2, "predicted": 2}, "event": {"gold": 2, "predicted": 2},
        })
        self.assertEqual(summary["overlap"], {"topic": 1, "event": 1})
        self.assertEqual(summary["reviewer_1"], 8)
        self.assertEqual(summary["reviewer_2"], 2)
        self.assertNotEqual(self.first["token"], self.second["token"])
        self.assertTrue(all(group["event_count"] >= 3 for group in self.sample["groups"] if group["kind"] == "topic"))
        self.assertEqual(freeze_sample(self.database, [], {}, self.protocol), load_sample(self.database))
        with self.assertRaisesRegex(ValueError, "different inputs"):
            freeze_sample(self.database, [], {}, {**self.protocol, "seed": 99})

    def test_blind_page_shows_tags_and_only_the_right_questions(self):
        topic = next(case for case in self.sample["groups"] if case["kind"] == "topic")
        response = self.client.get(self.review_url(self.first, topic["id"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        page = response.get_data(as_text=True)
        self.assertIn("Spacecraft · mission", page)
        self.assertEqual(page.count("I tag aggiungono informazione utile"), 1)
        self.assertEqual(page.count("L’etichetta rappresenta il gruppo?"), 3)
        self.assertIn("Synthetic description", page)
        self.assertNotIn("title_tags", page)
        self.assertNotIn(topic["origin"], page)
        self.assertNotIn(self.second["token"], page)
        self.assertEqual(self.client.get("/r/wrong/groups/1").status_code, 404)

        event = next(case for case in self.sample["groups"] if case["kind"] == "event")
        page = self.client.get(self.review_url(self.first, event["id"])).get_data(as_text=True)
        self.assertEqual(page.count("L’etichetta rappresenta il gruppo?"), 2)
        self.assertNotIn("I tag aggiungono informazione utile", page)
        self.assertIn(["title", "title_tags"], [choice["methods"] for choice in event["variants"]])
        self.assertEqual(completed_groups(self.database, 1), set())

    def test_only_complete_manual_ratings_are_saved_and_sessions_are_independent(self):
        topic = next(self.group(row["group"]) for row in self.second["assignments"]
                     if self.group(row["group"])["kind"] == "topic")
        first_url = self.review_url(self.first, topic["id"])
        second_url = self.review_url(self.second, topic["id"])
        form = {}
        for choice in topic["variants"]:
            identifier = choice["id"]
            form[f"{identifier}-representative"] = "partly"
            form[f"{identifier}-generic"] = "0"
            if choice["tags"]:
                form[f"{identifier}-tags_useful"] = "1"
        missing_tag_answer = {key: value for key, value in form.items() if not key.endswith("-tags_useful")}
        self.assertEqual(self.client.post(first_url, data=missing_tag_answer).status_code, 400)
        self.assertEqual(completed_groups(self.database, 1), set())
        self.assertEqual(self.client.post(first_url, data=form).status_code, 303)
        self.assertEqual(completed_groups(self.database, 1), {topic["id"]})
        self.assertEqual(ratings(self.database, 2, topic["id"]), {})
        self.assertIn("Valutazione salvata", self.client.get(first_url).get_data(as_text=True))
        self.assertNotIn("Valutazione salvata", self.client.get(second_url).get_data(as_text=True))
        self.assertEqual(self.client.post(first_url, data=form).status_code, 303)
        self.assertEqual(len(ratings(self.database, 1, topic["id"])), 3)

    def test_topic_with_identical_variants_has_one_card_per_distinct_label(self):
        row = next(item for item in self.records if item["kind"] == "topic")
        row = {**row, "label_title": row["baseline_title"], "label_tags": []}
        new_path = self.database.with_name("duplicates.sqlite3")
        sample = freeze_sample(new_path, [row], self.details, self.protocol)
        case, = sample["groups"]
        choice, = case["variants"]
        self.assertEqual(choice["methods"], ["current", "title", "title_tags"])

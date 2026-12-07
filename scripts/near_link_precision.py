#!/usr/bin/env python3
"""Judge each event -> topic link of a story replay against the annotated topics.

Reads the ``decisions.jsonl`` written by ``scripts/benchmark_stories.py`` and follows
the predicted-event stream of one rule. Each event is represented by its opening
article. A link is correct when the destination topic already holds an event whose
opening article has the same annotated topic (the same annotated event included);
wrong when it holds annotated events of other topics only; unknown when it holds no
annotated opening article. The measure is approximate but comparable across rules.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3


def annotated_topics(reference):
    with closing(sqlite3.connect(f"file:{reference}?mode=ro", uri=True)) as db:
        return dict(db.execute("""
            SELECT article_id, topic_id FROM assignments
            WHERE status IN ('reviewed_event', 'reviewed_topic') AND topic_id IS NOT NULL
        """))


def judge(decisions, gold, rule):
    opening, topic_of, members, links = {}, {}, defaultdict(set), Counter()

    def verdict(topic, wanted):
        found = {gold.get(opening[event]) for event in members[topic]} - {None}
        return "unknown" if not found else "correct" if wanted in found else "wrong"

    with decisions.open(encoding="utf-8") as lines:
        for line in lines:
            record = json.loads(line)
            if record.get("rule") != rule or record["event_input"] != "predicted":
                continue
            event = record["event"]
            if event not in opening:
                opening[event], topic_of[event] = record["incoming_article"], event
                members[event].add(event)
            if record["status"] != "attached" or "candidates" not in record:
                continue
            wanted = gold.get(opening[event])
            if wanted is not None:
                links[record["reason"], verdict(record["topic"], wanted)] += 1
            for moved in record["moved_events"] or [event]:
                members[topic_of[moved]].discard(moved)
                topic_of[moved] = record["topic"]
                members[record["topic"]].add(moved)
    return links


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("decisions", type=Path, help="decisions.jsonl from benchmark_stories.py")
    parser.add_argument("--gold", type=Path, required=True, help="Annotated reference.sqlite3")
    parser.add_argument("--rule", default="evidence_near", help="Replay rule name, e.g. evidence_anchor")
    args = parser.parse_args()
    links = judge(args.decisions, annotated_topics(args.gold), args.rule)
    total = Counter()
    for (reason, verdict), count in sorted(links.items()):
        total[verdict] += count
        print(f"{reason:24} {verdict:8} {count}")
    judged = total["correct"] + total["wrong"]
    if judged:
        print(f"precision {total['correct'] / judged:.1%} ({total['correct']} correct, {total['wrong']} wrong, "
              f"{total['unknown']} unknown)")


if __name__ == "__main__":
    main()

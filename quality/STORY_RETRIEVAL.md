# Story membership retrieval experiment

> **Archived report (6 December 2026).** Recovered from the `story-retrieval` worktree, which was removed on 6 December 2026; the full worktree is archived on the server at `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z/story-retrieval.tar.gz`. Its replay commands refer to that worktree.

## Change

The original evidence rule already ranks recent individual event centroids
by cosine similarity. At a cutoff of 0.65 it keeps the top ten events,
then maps them to topics and adds the topics found by exact evidence key.
Several of those ten events can belong to one topic.

`--rule retrieval` runs the original evidence rule and one opt-in variant
in the same replay. The variant keeps the full original shortlist. It
ranks up to 50 prior events using the same language, 28-day publication
eligibility window, score, floor, and tie-breaking. From ranks 11 through
50 it adds the highest-ranked event from up to ten additional topics,
skipping topics already represented by the original shortlist or the
exact index. The decision audit marks these additions as
`recent_event_expansion`.

The exact index includes every extracted key. The attachment gate requires
a shared key, with the follow-up role check for a ruling. This means a
candidate carrying recognized decisive evidence is already discoverable
through exact retrieval. Wider similarity retrieval can get more cases
to the gate. The experiment measures whether it recovers attachments
through changes in which provisional events are reconsidered. The gate,
conflict veto, and 48-hour review policy are the same in both variants.

## Replay commands

Run from the `story-retrieval` worktree. The settings file is the
`settings` object from the existing v364 `scores.json`, copied verbatim as
a standalone JSON object. The v13 settings were checked for equality.

```bash
MCO_ROOT="$(cd ../../.. && pwd -P)"
export OPENBLAS_NUM_THREADS=1
export OBS_EMBEDDING_MODEL=snowflake-arctic-embed:33m
export OBS_EMBEDDING_REVISION=''

data=../../datasets/topics-validation-2026-11-22--26
"$MCO_ROOT/.venv/bin/python" scripts/benchmark_stories.py \
  --rule retrieval --settings ../story-retrieval-settings.json \
  --review-hours 48 --neighbors 10 --similarity 0.65 \
  --snapshot "$data/articles.sqlite3" \
  --gold "$data/clustering-reference/reference.sqlite3" \
  --history "$data/replay-history.sqlite3" \
  --embedding-archive ../labels-live-1e8078c/before-live-migration.sqlite3 \
  --output ../story-retrieval-v364

data=../../datasets/articles-benchmark-2026-11-19
"$MCO_ROOT/.venv/bin/python" scripts/benchmark_stories.py \
  --rule retrieval --settings ../story-retrieval-settings.json \
  --review-hours 48 --neighbors 10 --similarity 0.65 \
  --snapshot "$data/articles.sqlite3" \
  --gold "$data/clustering-reference/reference.sqlite3" \
  --experiment-cache ../clustering-v13/embeddings.sqlite3 \
  --reviewed-only --output ../story-retrieval-v13
```

Use new output directories when repeating the commands. Both rules receive
the same first-seen article stream, the same gold or predicted event
assignments, and the same checkpoints as the previous report. Both archived
references are development fixtures.

## Counting rules

The opportunity cohort counts a runtime event once. Its opening article
must have an unambiguous gold event and topic, and an earlier runtime
event in the same language and time window must already carry an article
from a distinct gold event in that story. That list of earlier runtime
events is fixed at opening for both rules. Retrieving any of their current
topics counts as one success. The first-decision table counts direct
attachments. The completed-review table counts any retrieval during the
window and co-membership with any eligible earlier event at the deadline.
Events whose deadlines have yet to pass at a checkpoint are right-censored.

The distinct-gold-event pair scores give each gold event one vote for its
majority predicted topic, using the same article projection as the original
benchmark. Each unordered pair has two distinct gold event IDs.
Precision divides correct links by predicted links, and recall divides
correct links by reference links. Links inherited from an input event
already containing articles from several gold events count in this
end-to-end measure. Article pair scores use the same compared article IDs
as the original benchmark.

Dashboard scores use the final checkpoint's fixed gold top ten and the
same matched-page and publication-day definitions as the original report.
[Original benchmark and metric definitions](STORY_REPLAY.md)

## Results

The wider shortlist recovered zero attachments. The two variants made
identical moves in acquisition order and had identical partition and page
metrics at every checkpoint for both inputs. The original evidence scores
also reproduced the previous report at every checkpoint.

| Reference and event input | Stage | Eligible events | Correct earlier topic retrieved, original → wider | Correct attachment, original → wider |
| --- | --- | ---: | ---: | ---: |
| v364 predicted | First decision | 841 | 732 → 769 | 3 → 3 |
| v364 predicted | First decision, completed-review subset | 464 | 397 → 423 | 1 → 1 |
| v364 predicted | After 48 hours | 464 | 397 → 423 | 1 → 1 |
| v13 predicted | First decision | 800 | 770 → 779 | 2 → 2 |
| v13 predicted | Archive cutoff | 800 | 770 → 779 | 2 → 2 |
| v364 gold | First decision | 1,301 | 1,148 → 1,206 | 4 → 4 |
| v364 gold | First decision, completed-review subset | 730 | 649 → 682 | 2 → 2 |
| v364 gold | After 48 hours | 730 | 649 → 682 | 3 → 3 |
| v13 gold | First decision | 891 | 863 → 873 | 2 → 2 |
| v13 gold | Archive cutoff | 891 | 863 → 873 | 2 → 2 |

The v364 cutoff leaves 377 predicted and 571 gold opportunities
right-censored. All v13 opportunities are right-censored because the
recorded arrival span is under 48 hours. The cutoff rows summarize the
decisions observed by the end of its archive.

| Reference and event input | Scoring unit | Precision, original → wider | Recall, original → wider |
| --- | --- | --- | --- |
| v364 predicted | Distinct gold event pairs | 35.25% (571/1,620) → same | 8.25% (571/6,925) → same |
| v364 predicted | Article pairs | 75.91% (8,343/10,990) → same | 17.04% (8,343/48,966) → same |
| v13 predicted | Distinct gold event pairs | 88.00% (264/300) → same | 2.80% (264/9,428) → same |
| v13 predicted | Article pairs | 96.69% (4,174/4,317) → same | 9.23% (4,174/45,208) → same |
| v364 gold | Distinct gold event pairs | 81.82% (9/11) → same | 0.13% (9/6,925) → same |
| v364 gold | Article pairs | 99.07% (10,733/10,834) → same | 21.92% (10,733/48,966) → same |
| v13 gold | Distinct gold event pairs | 50.00% (3/6) → same | 0.03% (3/9,428) → same |
| v13 gold | Article pairs | 99.84% (5,001/5,009) → same | 11.06% (5,001/45,208) → same |

Each cell below shows original → wider, summed across the matched pages
for the ten leading stories at the final checkpoint.

| Dashboard metric | v364 predicted | v13 predicted | v364 gold | v13 gold |
| --- | ---: | ---: | ---: | ---: |
| Missing articles | 572 → 572 | 377 → 377 | 524 → 524 | 360 → 360 |
| Known unrelated articles | 1 → 1 | 2 → 2 | 0 → 0 | 0 → 0 |
| Extra articles without a usable reference | 32 → 32 | 0 → 0 | 21 → 21 | 0 → 0 |
| Absolute article error across publication-day bins | 589 → 589 | 375 → 375 | 541 → 541 | 360 → 360 |
| Absolute outlet error across publication-day bins | 362 → 362 | 286 → 286 | 344 → 344 | 276 → 276 |
| Identifiable peak-driving events | 2/10 → 2/10 | 5/10 → 5/10 | 7/10 → 7/10 | 7/10 → 7/10 |

The wider variant performed 160,582 additional candidate checks in the
v364 predicted stream and 53,248 in v13, counting repeat decisions. Its
predicted-stream rule processing took about 7% and 13% longer respectively.
The full test suite passed 71 tests. A regression test shows the extra
semantic route surfacing a genuine follow-up without the dated ruling
reference required by the gate. With that reference present, the original
already gets the link through the exact index. A cosine-1.0 unrelated
football guide reached the wider shortlist and remained pending.

## Review of missed links

I checked 30 distinct incoming gold developments from eight of the final
v364 leading stories in the predicted-event stream. I sampled
round-robin by story, shuffling within each story with seed 364. Each
had a complete review window and remained unattached to an eligible
earlier event. I used the first decision where a correct candidate reached
the wider gate, or the opening decision when no such decision occurred.
The review reads the incoming event and up to three prior comparator
events, using only titles and descriptions already seen at that decision.
The gold story determines eligibility and sampling. The assessments use
the article text to judge whether the link is specific.

| Assessment | Cases |
| --- | ---: |
| Correct earlier topic still outside retrieval | 2 |
| Reached the gate with a specific link the extractor missed | 19 |
| Reached the gate with insufficient evidence in the inspected text | 8 |
| Reached the gate with recognized support for multiple separate pages | 1 |

The last case was a COP31 development that had support for six earlier
pages and stayed pending under the ambiguity rule. The recurrence worth
testing is fixture references in previews, injury reports, lineups, and
post-match coverage. For example, the Liverpool–Manchester United
reports identify the same Anfield fixture through the teams and 4–0
score, or through the teams and Pochettino’s first match in charge.
A narrow next test could require the same teams and corroborated fixture
date, round, or venue and score within the short match window, with
conflicting fixture identifiers and viewing-guide boilerplate retaining
their existing treatment.

Keep the original retrieval for assignment. The expanded search is useful
as a diagnostic, but the measured increase in correct candidates did
not recover coverage. Prioritize a tightly scoped fixture-reference
extractor in the next development experiment and require improved
missing-article counts at comparable known-unrelated counts.

[Recorded 30-case assessments](../../story-retrieval-v364/missed-link-review.json) ·
[v364 scores](../../story-retrieval-v364/scores.json) ·
[v13 scores](../../story-retrieval-v13/scores.json)

# Story membership and title replay

> **Archived report (6 December 2026).** Recovered from the `story-prototype` worktree, which was removed on 6 December 2026; the full worktree is archived on the server at `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z/story-prototype.tar.gz`. The replay harness now lives on `main` in `experiments/clustering/story_*.py` and `scripts/benchmark_stories.py`.

The prototype runs in replay. The Observatory worker keeps its existing event
and topic assignment rule. Each run feeds the selected topic rules the same
two chronological streams, one using annotated event IDs and one using the
worker's article-to-event matcher.

## Run on a frozen week

Use the repository's Python environment. The snapshot and annotation databases
are opened read-only. Configure `OBS_OLLAMA_URL` and `OBS_EMBEDDING_MODEL` if
the snapshot has uncached vectors and an operator has started Ollama.

```bash
OPENBLAS_NUM_THREADS=1 python scripts/benchmark_stories.py \
  --snapshot "$BENCH_SNAPSHOT" \
  --gold "$BENCH_GOLD" \
  --output "var/experiments/story-week" \
  --rule both \
  --review-hours 48
```

- `--snapshot` takes a frozen Observatory SQLite archive with `articles`,
  `publishers`, and `article_origins`. The replay uses the earliest recorded
  `acquired_at` per article and breaks timestamp ties by article ID. It uses
  publication time for matching windows and publication day for dashboard bins. The optional
  `--history` archive uses the same schema and disjoint article IDs.
- `--gold` takes the versioned annotation SQLite database with
  `metadata(key, value)` rows for `version` and `source_sha256`, and the
  `assignments(article_id, event_id, topic_id, status, evidence)` view.
  The source digest must match the scored archive. Use the existing manual
  annotation procedure. [Annotation guide](MANUAL_CLUSTERING.md)
- `--embedding-archive` takes a frozen worker archive covering the replay
  articles, including `articles`, `embeddings`, and the same model cache
  key used by the worker. A second option is `--experiment-cache` with
  the experiment cache's revision and input hashes. Use `--reviewed-only`
  when the experiment cache only covers reviewed articles. The resulting page
  scores describe that restricted corpus.
- Repeat `--at` with offset-aware timestamps to use fixed checkpoints.
  Otherwise, the evaluator saves each end of day in Europe/Rome from the
  first scored acquisition and at the final scored acquisition. Each
  checkpoint includes arrivals up to its timestamp.
- `--rule live` or `--rule evidence` selects one topic rule. A run with
  `--rule both` also exports blinded titles. Live defaults to the opening
  headline. `--live-label representative` uses the existing central
  headline selector and switching margin at each checkpoint. Worker
  thresholds come from `ClusteringSettings` and the usual `OBS_*`
  variables, or from a JSON settings file passed through `--settings`.

## Read the results

`scores.json` includes pairwise and B-cubed topic precision and recall at
each checkpoint. Event-level metrics give one vote to each visible gold
event, using the topic containing the most of its visible articles.
Article-level metrics compare identical unambiguous gold-topic article IDs
across the two event inputs. Fragmentation counts units outside the largest
predicted fragment of their gold story. Mixing counts units outside the
dominant gold story on their predicted page. History, excluded articles,
and articles without a unique gold event receive proxy events from the
worker replay in the gold-input stream. An article with a unique gold topic
can contribute to article scoring and coverage even if it has no unique
gold event.

For the dashboard evaluation, gold ranking and matching use seen articles
in the trailing seven civil days. The report scores the actual predicted
memberships in that window using the dashboard's ranking and topic detail
queries. A page's extra articles can be labeled as belonging to another
story or lack a usable reference. The report shows both, along with missing
articles, signed daily article and distinct-outlet errors, and absolute bin
errors. Visibility means the page is in the dashboard's top ten, with a
separate flag for the top-five chart. Peaks are ranked by article count
with earliest-day tie-breaking. Peak event identification requires one of
the two displayed event headlines to come from a leading gold event at
the gold peak and that gold event to account for a majority of the
displayed event's articles in the bin.

`decisions.jsonl` records selected topics, rejected and pending candidates,
retrieval routes, the source field and article ID for evidence, and the fate
of each observable correct earlier topic. A provisional standalone event
can be reviewed for 48 hours after first sight by default. A qualifying
update moves the whole development, including any developments already
confirmed against it. Pages derive counts from the resulting event
memberships, so each article enters a publication bin once. The gate
supports specific English identifiers and ruling references extracted at
the reported action. Embedding similarity retrieves candidates. Exact
identifiers and explicit ruling references control attachment.

Share `title-pairs.jsonl` with reviewers. Each pair uses the same visible
articles and development headlines for a gold story at one checkpoint.
Reviewers can rate both alternatives for story scope and whether their
wording distinguishes the story from similar ones. Keep
`title-key.jsonl` separate during review. It maps randomized A/B labels to
the rule and generation method, including the headline fallback for
stories without an extractable English subject.

## Existing fixtures

Use a new output directory on each run. These commands use the locally
available frozen data and existing Snowflake vectors. Set `MCO_ROOT` to the
checkout that contains `var/datasets` and `.venv`, then run from the worktree
containing this document.

```bash
data="$MCO_ROOT/var/datasets/topics-validation-2026-11-22--26"
OPENBLAS_NUM_THREADS=1 "$MCO_ROOT/.venv/bin/python" scripts/benchmark_stories.py \
  --snapshot "$data/articles.sqlite3" \
  --gold "$data/clustering-reference/reference.sqlite3" \
  --history "$data/replay-history.sqlite3" \
  --embedding-archive "$MCO_ROOT/var/experiments/labels-live-1e8078c/before-live-migration.sqlite3" \
  --output "$MCO_ROOT/var/experiments/story-benchmark-v364"
```

```bash
data="$MCO_ROOT/var/datasets/articles-benchmark-2026-11-19"
OPENBLAS_NUM_THREADS=1 "$MCO_ROOT/.venv/bin/python" scripts/benchmark_stories.py \
  --snapshot "$data/articles.sqlite3" \
  --gold "$data/clustering-reference/reference.sqlite3" \
  --experiment-cache "$MCO_ROOT/var/experiments/clustering-v13/embeddings.sqlite3" \
  --reviewed-only \
  --output "$MCO_ROOT/var/experiments/story-benchmark-v13"
```

## Results on existing data

A fresh annotated week was unavailable. These are development results on
two existing references. The extraction rules include numbered editions of
named events, a family identified during inspection of the v364 corpus.
Title pairs are ready for human review.

The v364 run processed 16,329 scored-archive arrivals and 9,864 history
arrivals across six checkpoints. The final partition has 14,219
unambiguous gold-topic articles and 9,697 gold events eligible for topic
scoring. The v13 run used 8,253 reviewed arrivals across two checkpoints.
It has 3,149 articles and 1,664 events eligible for topic scoring. All runs
reused cached Snowflake vectors and the default repository topic threshold
of 0.80.

| Reference | Event input | Scoring unit | Live precision | Live recall | Evidence precision | Evidence recall | Fragmentation, live → evidence | Mixing, live → evidence |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v364 | Gold | Gold event | 13.39% | 30.58% | 81.82% | 0.13% | 6.49% → 13.36% | 19.33% → 0.02% |
| v364 | Predicted | Gold event projection | 10.99% | 32.10% | 35.25% | 8.25% | 6.08% → 9.84% | 21.33% → 7.41% |
| v364 | Gold | Article ID | 37.93% | 50.32% | 99.07% | 21.92% | 7.83% → 14.86% | 18.81% → 0.40% |
| v364 | Predicted | Article ID | 30.17% | 44.11% | 75.91% | 17.04% | 9.47% → 16.72% | 20.83% → 7.43% |
| v13 | Gold | Gold event | 65.99% | 13.13% | 50.00% | 0.03% | 31.19% → 53.43% | 7.87% → 0.06% |
| v13 | Predicted | Gold event projection | 74.29% | 21.15% | 88.00% | 2.80% | 27.58% → 44.95% | 7.75% → 1.56% |
| v13 | Gold | Article ID | 78.56% | 25.30% | 99.84% | 11.06% | 26.74% → 42.52% | 6.89% → 0.06% |
| v13 | Predicted | Article ID | 81.85% | 28.99% | 96.69% | 9.23% | 26.48% → 46.21% | 7.11% → 1.56% |

Precision and recall in this table are pairwise at the final checkpoint.
The evidence rule has narrow coverage. For example, in the v364 gold
stream, only 5 correct earlier topic comparisons ended in attachment,
while 4,578 were not retrieved, 2,392 lacked action-link evidence, and 9
were left pending with support for multiple topics. These counts include
retries and count topic comparisons.

| Final v364 top-ten matched pages | Gold input live | Gold input evidence | Predicted input live | Predicted input evidence |
| --- | ---: | ---: | ---: | ---: |
| Missing articles | 331 | 524 | 365 | 572 |
| Unrelated articles with a gold label | 72 | 0 | 139 | 1 |
| Extra articles without a usable gold label | 118 | 21 | 157 | 32 |
| Absolute article error, summed across bins | 385 | 541 | 503 | 589 |
| Absolute outlet error, summed across bins | 239 | 344 | 322 | 362 |
| Pages visible in the top ten | 4 | 3 | 4 | 3 |
| Pages with the correct peak bin | 6 | 7 | 6 | 5 |
| Pages with the peak contributor identifiable | 7 | 7 | 6 | 2 |

The v364 run took 246 seconds and peaked at about 478 MiB RSS, including
both event inputs, both rules, snapshot evaluation, and decision logging.
The v13 run took 59 seconds and peaked at about 308 MiB RSS. The v364 run
produced 60 title pairs and the v13 run produced 20.

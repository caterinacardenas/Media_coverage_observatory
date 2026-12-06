# Story membership verification replay

> **Archived report (6 December 2026).** Recovered from the `story-verifier` worktree, which was removed on 6 December 2026; the full worktree is archived on the server at `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z/story-verifier.tar.gz`. The verifier code (`--rule verification`) was not ported to `main`; its replay commands refer to that worktree.

The story verifier is selectable with `scripts/benchmark_stories.py --rule verification`. This mode runs `evidence` and `evidence_verified` side by side. Both use the original exact-identifier index and the original top ten recent event neighbors at cosine 0.65. The event inputs, topic time window, title generation and dashboard scoring come from the prior experiment. The live worker keeps its existing assignment rule.

## What the verifier sees

The existing gate evaluates all candidates first and retains precedence, including when several identifier-supported topics leave the event pending. A candidate with conflicting identifiers cannot reach the verifier. When the gate finds zero supported candidates, the text verifier examines each eligible candidate from the original shortlist. It uses the incoming development and up to two retrieved earlier developments per candidate, favoring the closest retrieved events. For each development it keeps the opening article and the latest article with distinct text. Each title and description is bounded to its first 360 characters.

A cheap text check chooses one comparison per candidate. The selected article pair must share at least four distinct content tokens after stop-word and viewing-template filtering, including a token of seven or more characters. The shared tokens must account for at least half the shorter token set. This bounds model calls on the CPU and leaves cases with little lexical overlap pending. The anchor check alone cannot authorize an attachment.

The local instruction model receives the two articles' IDs and their as-of headlines and descriptions. It classifies the relationship as `same_story`, `different_story` or `insufficient_evidence`. A positive response must name the episode and cite one submitted field per side. The citation slots resolve to specific submitted article IDs and verbatim passages. The validator rejects invalid slots, empty evidence and repeated article IDs. At least two episode tokens must be in both citations, and each citation must cover at least 75% of the episode's content tokens. The decision log records the model, output, submitted texts and cited passages. The validator checks grounding in those inputs. The substantive judgment of whether the passages refer to the same episode comes from the model.

Exactly one supported candidate is required for a move. Zero or multiple supported candidates stay in the same 48-hour provisional review. The verified variant also retries when the available bounded text changes on the incoming event or one of its watched earlier developments. A move uses the existing topic reassignment, so the development's articles migrate together. The verifier's inputs contain only article IDs and text. The gold-event stream supplies the annotated grouping of visible articles, and scoring consults the story labels after assignment.

## Scoring

A new attachment is a verifier-triggered move whose two cited articles belonged to separate topics under the baseline at that decision. The direct judgment compares the cited articles' annotated event and story IDs. Two distinct annotated events in the same story are correct. Two distinct annotated events in different stories are reference conflicts. Same-event links and citations without usable references are counted separately. Direct precision divides correct links by correct plus cross-story links. This measures the cited connection per action. The overall event and article pair scores also capture effects elsewhere on a page, including mixing inherited from predicted events.

Each final-window table uses the same fixed top ten reference stories, ranked by article count in the dashboard's seven-day primary window. Each story is matched to the actual page containing the most of its articles. Absolute bin errors are summed across publication days and matched pages. Known unrelated and unjudged articles are shown separately. A peak driver is identifiable when the rendered peak lists a runtime event with the reference contributor as a majority and a headline from that contributor. Both benchmark datasets are development fixtures.

## Results

Both comparisons reproduced the previous evidence rule at every saved checkpoint, including the first-seen ordering, article and event pair metrics, and matched-page scores. v13 scored two checkpoints from 8,253 arrivals. v364 scored six from 26,193 arrivals, including 9,864 articles of earlier history. The tests passed all 84 cases. The shipped worker is unaffected.

The model was `qwen3:0.6b` on Ollama 0.30.10 with digest `7df6b6e09427a769808717c0a93cadc4ae99ed4eb8bf5ca557c90846becea435`. The isolated verifier used three CPU threads, temperature zero, seed 17, a 2,048-token context, and at most 26 generated tokens.

The first table counts direct moves, judged by the cited articles. The event and article tables show the whole partition at the final checkpoint. The ten matched pages in each stream use the same fixed gold stories under both rules.

| Fixture and event input | New moves | Correct distinct moves | Cross-story moves | Same reference event | Unjudged | Direct precision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v364 predicted | 173 | 14 | 7 | 35 | 117 | 66.67% (14/21) |
| v13 predicted | 41 | 11 | 2 | 16 | 12 | 84.62% (11/13) |
| v364 gold | 321 | 56 | 64 | 0 | 201 | 46.67% (56/120) |
| v13 gold | 38 | 19 | 3 | 0 | 16 | 86.36% (19/22) |

| Fixture and event input | Unit | Precision before → after | Recall before → after |
| --- | --- | --- | --- |
| v364 predicted | Distinct gold event pairs | 35.25% (571/1,620) → 36.02% (652/1,810) | 8.25% (571/6,925) → 9.42% (652/6,925) |
| v364 predicted | Article pairs | 75.91% (8,343/10,990) → 74.95% (9,872/13,171) | 17.04% (8,343/48,966) → 20.16% (9,872/48,966) |
| v13 predicted | Distinct gold event pairs | 88.00% (264/300) → 88.17% (313/355) | 2.80% (264/9,428) → 3.32% (313/9,428) |
| v13 predicted | Article pairs | 96.69% (4,174/4,317) → 95.72% (4,604/4,810) | 9.23% (4,174/45,208) → 10.18% (4,604/45,208) |
| v364 gold | Distinct gold event pairs | 81.82% (9/11) → 48.63% (89/183) | 0.13% (9/6,925) → 1.29% (89/6,925) |
| v364 gold | Article pairs | 99.07% (10,733/10,834) → 95.53% (11,786/12,338) | 21.92% (10,733/48,966) → 24.07% (11,786/48,966) |
| v13 gold | Distinct gold event pairs | 50.00% (3/6) → 79.31% (23/29) | 0.03% (3/9,428) → 0.24% (23/9,428) |
| v13 gold | Article pairs | 99.84% (5,001/5,009) → 99.16% (5,172/5,216) | 11.06% (5,001/45,208) → 11.44% (5,172/45,208) |

| Dashboard metric | v364 predicted | v13 predicted | v364 gold | v13 gold |
| --- | ---: | ---: | ---: | ---: |
| Missing articles | 572 → 533 | 377 → 373 | 524 → 505 | 360 → 358 |
| Known unrelated articles | 1 → 9 | 2 → 2 | 0 → 6 | 0 → 1 |
| Extra articles without usable reference | 32 → 51 | 0 → 2 | 21 → 49 | 0 → 0 |
| Absolute article-error sum by day | 589 → 557 | 375 → 369 | 541 → 532 | 360 → 357 |
| Absolute distinct-outlet-error sum by day | 362 → 353 | 286 → 279 | 344 → 343 | 276 → 273 |
| Matched pages in top ten | 3 → 4 | 8 → 7 | 3 → 4 | 7 → 7 |
| Correct peak days | 5 → 4 | 7 → 7 | 7 → 7 | 7 → 7 |
| Identifiable peak drivers | 2 → 3 | 5 → 5 | 7 → 7 | 7 → 7 |

- v364 took 83m 57s on the four-core i5-6500T host. The text precheck evaluated 1,908,703 candidate attempts and the cache required 2,678 distinct model calls. The model proposed 2,678 positive verdicts and 429 passed citation validation. Several validated comparisons can still leave a development pending when they support multiple pages.
- v13 took 17m 25s on the four-core i5-6500T host. The text precheck evaluated 553,786 candidate attempts and the cache required 343 distinct model calls. The model proposed 343 positive verdicts and 63 passed citation validation. Several validated comparisons can still leave a development pending when they support multiple pages.

The raw model verdict was `same_story` in all 3,021 calls across both fixtures. Citation validation provided the screening among the model comparisons. The replay therefore measures this small model plus the validator, and the result gives no basis for treating this model's verdict as an independent precision check.

- v364 predicted retained 173 direct moves that the baseline still kept separate at the archive cutoff, with 14 correct and 7 cross-story among distinct judged developments.
- v364 gold retained 321 direct moves that the baseline still kept separate at the archive cutoff, with 56 correct and 64 cross-story among distinct judged developments.
- v13 predicted retained 41 direct moves that the baseline still kept separate at the archive cutoff, with 11 correct and 2 cross-story among distinct judged developments.
- v13 gold retained 38 direct moves that the baseline still kept separate at the archive cutoff, with 19 correct and 3 cross-story among distinct judged developments.

### Leading pages by domain

These sums group the same ten matched pages in each predicted stream by reference story subject.

| Fixture | Domain | Stories | Missing before → after | Known unrelated before → after | Unjudged extras before → after |
| --- | --- | ---: | ---: | ---: | ---: |
| v364 | Sports | 5 | 294 → 257 | 0 → 5 | 9 → 20 |
| v364 | Corporate leadership | 1 | 83 → 83 | 0 → 0 | 1 → 1 |
| v364 | Climate policy | 1 | 65 → 65 | 0 → 0 | 11 → 11 |
| v364 | Gaming | 1 | 74 → 72 | 1 → 3 | 6 → 12 |
| v364 | Public health | 1 | 35 → 35 | 0 → 1 | 5 → 7 |
| v364 | Trade policy | 1 | 21 → 21 | 0 → 0 | 0 → 0 |
| v13 | Gaming | 1 | 172 → 171 | 1 → 1 | 0 → 2 |
| v13 | Diplomacy | 1 | 36 → 36 | 0 → 0 | 0 → 0 |
| v13 | Corporate leadership | 1 | 43 → 43 | 0 → 0 | 0 → 0 |
| v13 | Space | 2 | 21 → 18 | 0 → 0 | 0 → 0 |
| v13 | Transport | 1 | 31 → 31 | 0 → 0 | 0 → 0 |
| v13 | Sports | 2 | 41 → 41 | 0 → 0 | 0 → 0 |
| v13 | Public health | 1 | 17 → 17 | 1 → 1 | 0 → 0 |
| v13 | Finance | 1 | 16 → 16 | 0 → 0 | 0 → 0 |

Sports accounted for 37 of the 39 recovered articles in the v364 predicted leading pages. The Las Vegas Grand Prix page gained 19 judged articles and surfaced the peak-driving event, with its known unrelated count at zero. The Pochettino page gained 17 judged articles and acquired three known unrelated and three unjudged articles. The rugby page gained two known unrelated articles while recovering zero judged articles.

At v364's first checkpoint, the predicted stream's missing articles went from 194 to 165 while known unrelated articles stayed at zero. Unjudged extras rose from 65 to 127. Absolute bin errors rose from 255 to 288 for articles and from 131 to 159 for distinct outlets. Identifiable peak drivers rose from two to three of ten.

### v364 decision examples

- **Football continuation, both inputs.** A Manchester United injury update connected to the preview of Pochettino's first match against Liverpool. Both reports identify that fixture (articles 19276 and 19287).
- **Motorsport continuation, both inputs.** A Ferrari summons following the Hamilton–Leclerc clash connected to reporting of the collision in the Las Vegas race (articles 18685 and 18940).
- **Sports false merge, both inputs.** The verifier used “Emerging Nations Trophy” to join Ireland–Zimbabwe with Pakistan–Scotland. The shared tournament name passed the grounding check and the match participants differ (articles 20223 and 19010).
- **Entertainment false merge, predicted input.** The verifier linked Jaime Winstone's elimination to coverage of an interruption on Strictly Come Dancing. The show title was the cited episode and neither headline tied those actions together (articles 20316 and 19312).
- **Reference split, gold input.** The two articles titled “Germany: Draft for new Investment Screening Act” describe the same draft. The fixture puts them in separate topics, so the benchmark counts the move as cross-story (articles 23865 and 22569).

### v13 decisions and page changes

The predicted stream added 41 verifier moves. Eleven of 13 moves with two usable, distinct reference developments were correct. Another 16 moves joined two runtime events that mapped to the same annotated development. Twelve lacked a usable two-sided reference. The gold stream added 38 moves, with 19 correct and three cross-story out of 22 judged distinct moves. The baseline still kept each cited pair separate at the final cutoff.

The predicted pages recovered three articles for Voyager and one for the Grand Theft Auto VI launch. Both unjudged extras appeared on the launch page. The launch page entered the top ten, while the FAA ground-stop and Anthropic IPO pages fell out. The gold-event stream recovered two launch articles and put one known unrelated article on the US measles page.

- **Sports continuation, predicted.** The cited reports connect Deontay Wilder's confirmed place on the Fury–Joshua undercard with Jai Opetaia's withdrawal from the same Wilder fight (articles 2480 and 858).
- **Space coverage, both inputs.** Reports about ESA's Hera images of Didymos and Dimorphos were joined (articles 3304 and 276). The fixed Voyager page separately gained three judged articles.
- **Sports false merge, both inputs.** The model called two articles “Italy player ratings,” although one describes a France match and the other a Belgium match. The template and overlapping player name passed citation validation (articles 5372 and 6505).
- **Public-health false merge, gold input.** A Canadian measles-elimination story joined the US loss-of-status story. The citations shared “measles elimination status,” even though the countries in scope were different (articles 7881 and 348).
- **Reference split, both inputs.** Two headlines describe General Pants Co entering voluntary administration (articles 9495 and 8535). The fixture assigns them to different stories, so the benchmark counts the moves as cross-story. The available headlines indicate the same announcement.

## Recommendation

Keep the existing evidence rule as the default. On the v364 predicted stream, the verifier moved missing articles from 572 to 533 and known unrelated articles from 1 to 9. It got 14 of 21 judged new distinct links right. v13's gain was four judged articles on leading pages, with two extra unjudged articles and lower article-pair precision. The audit shows that the model often names the shared tournament, program or subject when the episode differs. Citation grounding cannot resolve that on its own.

If another verifier is tested, calibrate it on same-entity, different-episode examples, including cases with differing participants, jurisdictions or actions. Then replay a fresh annotated period and require the leading pages to preserve low contamination and improve timeline fidelity before enabling any fallback in production.

## Reproduce

From the repository root, start an isolated Ollama process on loopback in a separate terminal.

```bash
mkdir -p var/experiments/story-verifier-models
OLLAMA_HOST=127.0.0.1:11438 \
  OLLAMA_MODELS="$PWD/var/experiments/story-verifier-models" \
  OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 ollama serve
```

From the repository root in the replay terminal, pull the local model into that instance and enter the experiment worktree.

```bash
OLLAMA_HOST=127.0.0.1:11438 ollama pull qwen3:0.6b
cd var/experiments/story-verifier
MCO_ROOT="$(cd ../../.. && pwd -P)"
export OPENBLAS_NUM_THREADS=1
export OBS_EMBEDDING_MODEL=snowflake-arctic-embed:33m
export OBS_EMBEDDING_REVISION=''
options=(--rule verification --verifier-url http://127.0.0.1:11438
  --verifier-model qwen3:0.6b --verifier-threads 3
  --settings ../story-retrieval-settings.json --review-hours 48 --neighbors 10 --similarity 0.65)
replay=("$MCO_ROOT/.venv-experiments/bin/python" scripts/benchmark_stories.py "${options[@]}")

data=../../datasets/articles-benchmark-2026-11-19
"${replay[@]}" --snapshot "$data/articles.sqlite3" \
  --gold "$data/clustering-reference/reference.sqlite3" \
  --experiment-cache ../clustering-v13/embeddings.sqlite3 \
  --reviewed-only --output ../story-verifier-v13

data=../../datasets/topics-validation-2026-11-22--26
"${replay[@]}" --snapshot "$data/articles.sqlite3" \
  --gold "$data/clustering-reference/reference.sqlite3" \
  --history "$data/replay-history.sqlite3" \
  --embedding-archive ../labels-live-1e8078c/before-live-migration.sqlite3 \
  --output ../story-verifier-v364

"$MCO_ROOT/.venv-experiments/bin/python" -m unittest discover -s tests -q
"$MCO_ROOT/.venv-experiments/bin/python" scripts/summarize_story_verification.py ../story-verifier-v13
"$MCO_ROOT/.venv-experiments/bin/python" scripts/summarize_story_verification.py ../story-verifier-v364
```

Use new output directories when repeating the run. The replay uses the archived article databases, their recorded acquisition timestamps, the versioned SQLite annotation references and the same Snowflake caches and settings as the previous report. The output directories contain checkpoint scores in `scores.json`, decisions and citation evidence in `decisions.jsonl`, and the two article-to-development maps in `developments.jsonl`.

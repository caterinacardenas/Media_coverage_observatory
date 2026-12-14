# Technical report: decisions

Working notes for `team12_technical_report.pdf` (group 12). Each round of questions adds its answers here. The report is written only after this file is complete.

Legend: **[user]** = the user chose it, **[proposed]** = Claude's proposal, not yet confirmed.

## Hand-in requirements (from the course)

- Technical report, 6–8 pages: research question, data sources, methods, results, evaluation, limitations, and the link to the public GitHub repository.
- Filename: `team12_technical_report.pdf`.
- The AI-use document and the slides are out of scope for now.

## Round 1: framing

| # | Decision | Value | Source |
|---|---|---|---|
| 1.1 | Language | English (the repo's Italian quality reports are translated while writing) | [user] |
| 1.2 | Research question structure | ~~Main RQ on clustering feasibility + markets RQ~~ → **superseded by round 6** | [user] |
| 1.3 | Space for the markets study | ~~One section, ~1 page~~ → **superseded by 6.4** (conditional use case) | [user] |
| 1.4 | Tool | LaTeX, compiled to `team12_technical_report.pdf` | [user] |

## Round 2: evaluation and system

| # | Decision | Value | Source |
|---|---|---|---|
| 2.1 | Main evaluation | Main: the method and the calibration of the **live** pipeline, summarising the iterations and gold sets behind each choice. The story is told smoothly, without a chronological log of every experiment | [user] |
| 2.2 | Event definition change | The event definition was refined (fine-grained fact → "story of the day", at most 3 calendar days; topic = saga) and a new gold set was built to measure the live system. The report presents this as part of the method, not as a mess | [user] |
| 2.3 | v13 embedding benchmark | Presented second, as the model-selection experiment (Snowflake vs Mixedbread vs EmbeddingGemma: quality, speed, RAM) | [user] |
| 2.4 | How v13 is framed | v13 is described as a *model comparison under a fixed benchmark configuration*. It does not dwell on the differences from the live method, but its numbers are never presented as the accuracy of the live system. Those come only from the live evaluation | [proposed] |
| 2.5 | Secondary experiments | Folded into the calibration story (event→topic rules anchor/near 96 h/near 24 h, day merge 0.88, day fusion). Selected for relevance, not listed one by one | [user] |
| 2.6 | System section | Short section (~½ page) with a pipeline diagram: GNews ingestion every 30 min, normalisation/dedup, SQLite archive, Ollama embeddings, two-level clustering, dashboard. One or two dashboard screenshots | [user] |
| 2.7 | Repository link | https://github.com/caterinacardenas/Media_coverage_observatory | [user] |

### Material available for the calibration story (from the repo)

1. **v13 benchmark** (`quality/02_…V13.md`): manual reference on the 19 Nov snapshot; Snowflake A event B-cubed P 0.982 / R 0.924, F0.5 0.970; Mixedbread slightly higher F0.5 (0.974) but ~7× slower embedding (2.5 vs 18.3 texts/s) → Snowflake kept.
2. **v0364 reference, 22–26 Nov, fine-grained events** (`LIVE_METRICS_V0364.md`): live article→event B-cubed 71.1 / 54.7; event→topic rules: anchor 80.6/40.6 → near 96 h 73.1/54.3 → **near 24 h 77.1/52.8** (live since 7 Dec); per-link precision 73% → 66% → 74%.
3. **8 Dec full-day reference** (3,497 articles, 351 multi-article stories): only 34% of true pairs have cosine ≥ 0.879 → recall limited by the embedding similarity, not by the term check. **Day merge at 0.88**: pair P/R 0.965/0.254 → 0.978/0.546 (with anti-chaining rules for live blogs). Live since 9 Dec.
4. **Event = story of the day** (operator decision, 9 Dec) → **gold 5–8 Dec** (12,692 articles, 11,317 scored). Live config: article→event B-cubed 72.4/33.3, article→topic 69.7/47.8; daily view with day merge pairwise 94.2/47.1. Proposed extension, 3-day fusion + topic move: article→event 73.1/41.6, article→topic 69.9/51.6 (not live).

## Round 3: calibration story and final configuration

| # | Decision | Value | Source |
|---|---|---|---|
| 3.1 | Headline gold set | **Gold 5–8 Dec** (event = story of the day, ≤ 3 calendar days; topic = saga; 12,692 articles, 11,317 scored). v13, v0364 and the 8 Dec reference appear as development and calibration sets | [user] |
| 3.2 | Final configuration | **Live rules + 3-day day fusion with topic move** (`OBS_EVENT_DAY_FUSION_MAX_DAYS=3`, `OBS_EVENT_DAY_FUSION_RETOPIC=1`) presented as the final system | [user] |
| 3.2a | Dependency of 3.2 | The fusion is **not live** today. To present it as the final system honestly, it must be activated live before the hand-in (needs the operator's explicit authorization, backup and replay per AGENTS.md). If it isn't, the report says "final configuration, validated by replay" and the dashboard screenshots must not suggest otherwise | [proposed] |
| 3.3 | Corpus facts in Data sources | All four: size and period; outlets and languages (GNews categories and queries); sampling limits of GNews (quota, 25 articles per request, counts describe the sample); acquisition gaps (window coverage, missing windows, dedup rate) | [user] |
| 3.4 | Data cut-off | Day of writing. All corpus figures are pulled in one go from the live DB at writing time and the exact timestamp is stated in the report | [user] |

## Round 4: structure and presentation

| # | Decision | Value | Source |
|---|---|---|---|
| 4.1 | Outline and page budget | ~~See below~~ → **replaced by the revised outline in round 7** | [user] |
| 4.2 | Authors | Nicola Rota, Caterina Cardenas (group 12) | [user] |
| 4.3 | Figures | Pipeline diagram; dashboard screenshot; calibration chart (P/R per configuration step on gold 5–8 Dec) | [user] |
| 4.3a | Markets scatter | No scatter (the null result would be a shapeless cloud); a compact H1–H4 table (ρ, 95% CI, q) instead | [user] |
| 4.4 | Limitations | Minimal: the main 2–3 points only | [user] |

### Outline (4.1)

| § | Section | Pages |
|---|---|---|
| 1 | Introduction & research questions | 0.75 |
| 2 | Related work | 0.25 |
| 3 | Data sources (GNews, corpus, gaps) | 0.75 |
| 4 | System overview (+ pipeline figure) | 0.5 |
| 5 | Method: events, topics, day fusion | 1.25 |
| 6 | Evaluation design (gold sets, metrics) | 0.75 |
| 7 | Results: 7.1 final system on gold 5–8 Dec · 7.2 calibration steps (rules, day merge, fusion) · 7.3 embedding model choice (v13) | 1.5 |
| 8 | Use case: coverage & markets (**only if completed**, see 6.4; otherwise the page goes to Results) | 1.0 |
| 9 | Limitations | 0.5 |
| 10 | Conclusion + repository link | 0.25 |
| — | References | ~0.5 |

## Round 5: wording and limitations

| # | Decision | Value | Source |
|---|---|---|---|
| 5.1 | Limitations kept | (1) GNews is a sample: counts describe the observed corpus, not all media. (2) The gold sets were annotated by a single annotator | [user] |

## Round 6: research questions (re-framed)

What the product is, in the user's words: a tool that shows the coverage of events by news outlets on a given day, i.e. which events the world's news talks about most today or on any past day, and also the topics over time. The project did **not** start from questions such as "which clustering algorithm or embedding model is best". Those are at most supporting questions, because the data are not very precise and the recall is low.

| # | Decision | Value | Source |
|---|---|---|---|
| 6.1 | Framing | The RQs are product-oriented (what coverage looks like), not method-oriented. Clustering, embeddings and calibration are the *means* and live in Method/Evaluation | [user] |
| 6.2 | Main RQ (draft wording, may be refined) | "Which stories receive the most coverage from news outlets on a given day, and how does the coverage of a topic rise and fall over days and weeks?" | [user] |
| 6.3 | Reliability question | **Open**: whether to add a supporting RQ on how far the automatic events/topics (and hence the counts) can be trusted, e.g. "How closely do the automatically built events and topics match human judgement, and how far can the resulting coverage counts be trusted?" If it isn't added, precision/recall stay in the evaluation section only | [user] |
| 6.4 | Markets study | Pending; a colleague is working on it. No RQ of its own. **If it is completed**, it enters as a *use case of the product* (~1 page: coverage measured by the observatory used for an external analysis). If not, it is left out and its page goes to Results | [user] |

## Round 7: coverage results (answering the main RQ)

Corpus snapshot read on 13 Dec (read-only, live DB): 86,179 articles, all English, 4,668 outlets, 4 Nov – 13 Dec (40 days), ~3,000–4,000 articles/day. The top story of a day has only ~15–20 articles (8 Dec: Pink divorce, 16 articles / 15 outlets; 12 Dec: Serbian factory blasts, 21 / 16). Coverage looks very fragmented, partly for real and partly because the system splits stories.

| # | Decision | Value | Source |
|---|---|---|---|
| 7.1 | Coverage results shown | (a) **Stories of the day**: ranking of the most covered stories with articles and distinct outlets. (b) **Topics over time**: daily coverage of selected topics, with the events that explain the peaks | [user] |
| 7.2 | Day for the stories of the day | **8 December**: fully hand-annotated, so the automatic ranking can be compared with the gold ranking. This links the evaluation directly to the main RQ | [user] |
| 7.3 | Topics followed | ~~Nvidia, Israeli government, NASA telescope~~ → replaced by 7.6 (user asked for the best topics by coverage and low fragmentation) | [user] |
| 7.4 | How counts are presented | As **lower bounds**: the system splits part of the stories. The 8 Dec comparison with the gold quantifies by how much | [user] |
| 7.5 | Note for writing | Some stories are split across several topics in the DB (e.g. "Nvidia reinstates Jensen Huang as CEO" is a separate topic, 51 art.). The topic charts must state which topic(s) they show, and the figures must be re-pulled at writing time (they also change if the fusion goes live, 3.2a) | [proposed] |

## Round 8: choice of the topics to show

User's criterion: take the best topics, for **low fragmentation** and **high coverage**.

**How they were chosen (13 Dec, read-only on the live DB, active clustering version `dc14d334ef4351d0decb`).** For each candidate story a distinctive keyword was matched in title + description over the whole archive. Two measures:
- **concentration** = share of the keyword's articles that fall in the story's main topic (low = the story is split across many topics);
- **purity** = share of the topic's articles that contain the keyword.

The keyword is only a proxy: broad keywords ("Anthropic", "GTA 6") cover several legitimate stories, so their concentration is understated.

| Story (topic id) | Articles / outlets | Days active | Concentration | Purity | Topics with ≥ 3 of its articles | Daily shape |
|---|---|---|---|---|---|---|
| **Israeli government, Eisenkot–Netanyahu** (#40540) | 227 / 55 | 33 | 0.65 | 0.93 | 9 | long saga, peaks 6–7 Dec (24, 23) and 10–11 Dec (26, 26): "on the verge of forming government", "invites Netanyahu's party to coalition talks" |
| **NASA Roman Space Telescope** (#92145) | 62 / 54 | 13 | 0.72 | 0.94 | 2 | sharp peak 7–8 Dec (26, 20) around the first images; almost one article per outlet |
| **Voyager 1 one light-day** (#40466) | 77 / 59 | 26 | 0.70 | 1.00 | 4 | build-up then peak 18–19 Nov (17, 21) |
| Nvidia / Jensen Huang (#42483) | 340 / 79 | 35 | 0.56 | 0.84 | 15 | largest, but spread over 15 topics and mixed with market news → **dropped** |
| Fort Hood execution (#89158) | 47 / 20 | 8 | 0.88 | 0.91 | 2 | clean, but small and few outlets → reserve |
| Huw Edwards documentary (#48808) | 38 / 14 | 10 | 0.66 | 0.97 | 2 | single peak 1 Dec → reserve |

Highly fragmented stories (concentration ≤ 0.25: GTA 6, Anthropic, COP31, Ebola, Pochettino, measles, NBA Cup) are good examples for the reliability section and the limitations, not for the coverage charts.

| # | Decision | Value | Source |
|---|---|---|---|
| 7.6 | Topics shown over time | **Israeli government (Eisenkot–Netanyahu)**, **NASA Roman Space Telescope**, **Voyager 1**: a long political saga, a short sharp science peak, and a build-up-and-peak story; all have concentration ≥ 0.65 and purity ≥ 0.93. Reserves: Fort Hood, Huw Edwards | [user criterion, Claude's selection] |
| 7.7 | Caveat | Voyager's topic dates from November, before the current topic rule was rebuilt from 1 Dec (`PROSSIMI_PASSI.md`). Figures must be re-pulled at writing time | [proposed] |

## Round 9: closing the open items

| # | Decision | Value | Source |
|---|---|---|---|
| 9.1 | Main RQ, final wording (replaces the draft in 6.2) | "Which stories receive the most coverage on a given day, measured in articles and distinct outlets, and how does the coverage of a topic rise and fall over days and weeks?" | [user] |
| 9.2 | Supporting reliability RQ (6.3) | **Still open**: the user skipped the question. Candidate: "How closely do the automatically built stories and topics match human judgement, and how far can the resulting coverage counts be trusted?" | [user] |
| 9.3 | Day fusion (3.2a) | **Live since 13 Dec 2026, 16:45 CET**, activated by another agent with the operator's authorization (release `main-20261213-dayfusion`, commit `411810f`; drop-in `99-zzzz-day-fusion.conf`: `MAX_DAYS=3`, `RETOPIC=1`, `FROM=2026-12-13`). Days 1–12 Dec were fused once retroactively: 640 fusions and 165 topic moves in the DB. The report describes the fusion as in production. Figures computed before that time (rounds 7–8) must be re-pulled | [user, verified on the server] |
| 9.4 | Markets study (6.4) | Wait for the colleague: §8 is not written until there is news from them | [user] |
| 9.5 | Title | "What Is the World Talking About Today? A Story-Level Observatory of Online News Coverage" | [user] |
| 9.6 | Related work | Partly decided: **media monitoring** (Europe Media Monitor, GDELT, Media Cloud) and **embeddings & metrics** (Snowflake Arctic Embed, B-cubed: Bagga & Baldwin, Amigó et al.). **Still open**: the user may add other references | [user] |

## Round 10: section-level details

| # | Decision | Value | Source |
|---|---|---|---|
| 10.1 | Reliability question (closes 6.3 / 9.2) | **Not a research question.** The evaluation (§7) is presented as validation of the measure, and its findings (low recall, counts as lower bounds) feed the limitations and the reading of the results | [user] |
| 10.2 | Related work, extra (closes 9.6) | Add **news and markets** literature (e.g. Tetlock) as context for §8. Final related-work set: media monitoring (EMM, GDELT, Media Cloud); embeddings & metrics (Snowflake Arctic Embed, B-cubed); news & markets. No TDT, no agenda-setting | [user] |
| 10.3 | Data-source figures to compute | All four: acquisition windows succeeded/missing and failed cycles; duplicate rate (articles GNews returned that were already archived); excluded articles (technical pages, pages without a fact); a small corpus table (articles, outlets, days, articles/day, events, topics) | [user] |
| 10.4 | Dashboard screenshot | **8 December**, consistent with the §6 stories table | [user] |
| 10.5 | Thresholds in Method | Qualitative text + a **small table** of the main thresholds and windows (0.879 / 0.95 / 1 shared title term / 96 h / 14 days; day merge 0.88; near 0.85 / 24 h; topic window 28 days; fusion ≤ 3 days, 6 h after day close) | [user] |
| 10.6 | Story-size distribution in §6 | Yes: one line or a mini chart (stories with 1, 2–5, > 5 articles) to support "coverage is very dispersed" | [user] |
| 10.7 | Markets ↔ product framing | "The same coverage measure (articles and outlets from GNews) applied to an external analysis, shown on the site's `/markets` page". The report says plainly that the study uses per-company GNews searches in a separate archive, not the observatory's events and topics | [user] |
| 10.8 | When to write §8 (replaces 9.4) | **Write it now** from `quality/08_MARKETS_COVERAGE_ANALYSIS.md` (official result, data to 8 Dec 2026); the colleague reviews it. §8 is therefore in the report | [user] |

### Content of §8 (from `quality/08`)

- Question: for 8 Dow Jones firms (AAPL, AMZN, BA, DIS, GOOGL, MCD, MSFT, NKE), do days with abnormally high coverage coincide with abnormally large market-adjusted moves?
- Data: 64 sessions, 9 Sep – 8 Dec 2026, + 20 baseline sessions; 512 firm-day pairs, 512/512 news windows; prices Twelve Data, earnings dates SEC.
- Measures: C = log(1 + totalArticles), close-to-close window; abnormal coverage vs previous 20 sessions; AR = firm log return − SPY.
- Method: H1–H4, Spearman, 95% CI from 5-day block bootstrap, Benjamini–Hochberg; pre-registered protocol (`quality/07`).
- Result table: H1 0.00 (−0.06; 0.07) q 0.91; H2 −0.03 (−0.11; 0.04) q 0.75; H3 −0.03 (−0.13; 0.07) q 0.75; H4 −0.06 (−0.15; 0.01) q 0.38.
- Robustness: same without earnings, without MSFT, relevance 15%, distinct outlets (H1 −0.02); FE regression −0.01 / −0.02, p > 0.7.
- Exploratory: on 21 non-earnings peak days the stock moved *less* (0.84% vs 1.21%).
- Limits: 64 sessions × 8 large firms; association, not causation; name search tolerates up to 20% irrelevant articles; totalArticles is an estimate (278/512 windows > 25 articles).

## Current outline (decided in round 7, replaces 4.1)

| § | Section | Pages | Note |
|---|---|---|---|
| 1 | Introduction & research question | 0.75 | single RQ 9.1 |
| 2 | Related work | 0.25 | |
| 3 | Data sources (GNews, corpus, gaps) | 0.75 | |
| 4 | System overview (+ pipeline figure, dashboard screenshot) | 0.5 | |
| 5 | Method: events, topics, day fusion | 1.0 | |
| 6 | Coverage results: 6.1 stories of 8 Dec · 6.2 three topics over time | 1.0 | answers the main RQ |
| 7 | Reliability of the measure: gold sets and metrics · final system on gold 5–8 Dec · 8 Dec automatic vs gold ranking · calibration steps · embedding model choice (v13) | 1.5 | validation of the measure, feeds §9 (10.1) |
| 8 | Use case: coverage & markets | 1.0 | written now from `quality/08` (10.8), framed as in 10.7 |
| 9 | Limitations (GNews sample, single annotator) | 0.25 | |
| 10 | Conclusion + repository link | 0.25 | |
| — | References | ~0.5 | |

## Open items (to decide before writing)

None left to decide. Figures computed on 14 Dec 2026, 14:34 CET: see [REPORT_FIGURES.md](REPORT_FIGURES.md) (script `report/compute_figures.py`). Still to do:
- re-run `compute_figures.py` just before the final version;
- take the 8 Dec dashboard screenshot (10.4);
- the colleague reviews §8.

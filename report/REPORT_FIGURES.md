# Technical report: figures

Pulled on **14 Dec 2026, 14:34 CET** from the live archive, read-only, active clustering version `dc14d334ef4351d0decb`. The day fusion has been live since 13 Dec, and days 1–12 Dec were fused retroactively. To reproduce:

```bash
.venv/bin/python -I report/compute_figures.py --database "$OBS_DB_PATH" \
  --gold var/experiments/gold-2026-12-05--2026-12-08/gold.json \
  --output var/experiments/report-figures-YYYYMMDD.json
```

The JSON with all values (including daily series) is in `var/experiments/report-figures-20261214.json`, outside the repository. Re-run before the final version of the report: the archive keeps growing.

## §3 Data sources

### Corpus

| Item | Value |
|---|---|
| Articles | 88,650 |
| Outlets (distinct domains) | 4,723 |
| Language | English only (`lang=en`) |
| Period | 4 Nov – 14 Dec 2026 (41 days) |
| One-off historical import | 4–17 Nov, ~370 articles/day, imported on 18 Nov |
| Continuous acquisition | from 18 Nov; full days 19 Nov – 13 Dec: median **3,226** articles/day (mean 3,168, min 2,127, max 4,033) |
| Events (stories) | 70,101 |
| Topics | 56,393 |

### Acquisition

- **Query:** GNews Top Headlines, 9 categories (general, world, nation, business, technology, entertainment, sports, science, health), English. Up to 2 pages of 25 articles per category.
- **Schedule:** a cycle every 30 minutes until the evening of 7 Dec, then every **60 minutes**. The override `zz-interval-60.conf` was introduced to leave GNews quota to the markets study (`quality/07`, "for two days") and is still active on 14 Dec. Each cycle asks for a **3-hour window**, so consecutive windows overlap.
- **Cycles:** 1,126 from 18 Nov 10:53 to 14 Dec. 1,078 successful, 47 partial (at least one category failed), 1 failed.
- **Gaps:** after the start of continuous acquisition, no time interval is left uncovered by a successful or partial window.
- **Sampling limit:** in 10,089 of 10,103 category queries (99.9%), GNews reported more articles than it returned. Overall it returned 297,947 articles out of 570,485 reported (52%). Coverage counts therefore describe a sample.

| Category | Received | Reported | Received / reported | Filtered |
|---|---:|---:|---:|---:|
| general | 54,839 | 124,872 | 44% | 769 |
| nation | 48,407 | 99,449 | 49% | 286 |
| sports | 42,463 | 81,017 | 52% | 4,317 |
| world | 32,029 | 57,177 | 56% | 415 |
| business | 28,464 | 53,027 | 54% | 382 |
| health | 25,518 | 38,859 | 66% | 90 |
| entertainment | 25,122 | 48,502 | 52% | 1,375 |
| technology | 21,217 | 38,185 | 56% | 327 |
| science | 19,888 | 29,397 | 68% | 61 |

### Deduplication and exclusions

- **Already archived:** of the 297,947 articles received, 202,796 (68%) were already in the archive, so 95,151 were inserted. This is mostly the effect of the overlapping 3-hour windows, plus the same article listed under several categories. Duplicates are detected on the canonical URL.
- **Same article, different URL:** 368 URL aliases.
- **Filtered before storage:** 8,022 articles (2.7% of those received). These are technical pages ("Just a moment…"), excluded outlets, and pages without a fact. Over half are in sports (4,317: predictions, match-day pages). Another 46 records were skipped as invalid.

## §6 Coverage results

### Stories of 8 December (automatic ranking, as shown by the site)

| # | Story | Articles | Outlets |
|---|---|---:|---:|
| 1 | NASA reveals the Roman Space Telescope's first images | 20 | 20 |
| 2 | Pink files for divorce from Carey Hart | 17 | 16 |
| 3 | Far-right AfD on verge of governing a German state | 15 | 10 |
| 4 | Chinese CEO for Megaspeed diverted Nvidia AI chips to China (US indictment) | 15 | 14 |
| 5 | Woolworths shuts down online shopping after cyber incident | 12 | 7 |
| 6 | Frank Miller, creator of Sin City and 300, dies at 69 | 11 | 11 |
| 7 | Declan Rice commits to long-term Arsenal contract | 9 | 6 |
| 8 | Ethiopian athlete Frehiwot Gesese found dead at 20 | 9 | 9 |
| 9 | Trump threatens to withdraw Ukraine aid and troops over shutdown | 8 | 7 |
| 10 | Alexandria Ocasio-Cortez announces 2028 Senate run | 8 | 6 |

### How coverage is distributed across stories

| | Articles | Stories | Single-article stories | Share of articles in single-article stories | 2–5 | 6–10 | > 10 | Top-10 share of the day's articles |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Automatic, 8 Dec** | 3,371 | 2,906 | 2,661 (92%) | 78.9% | 17.0% | 1.4% | 2.7% | 3.7% |
| **Gold, 8 Dec** (hand-annotated) | 3,047 | 2,292 | 1,931 (84%) | 63.4% | 27.0% | 6.4% | 3.2% | 4.4% |
| Automatic, mean of 1–13 Dec | | | 91% of stories | 77.3% | 17.9% | 2.3% | 2.5% | 3.8% |

**Reading:** coverage is genuinely dispersed. Even in the hand annotation, 63% of articles belong to stories that only one article covers, and the ten largest stories hold under 5% of the day. The system makes the dispersion somewhat larger (79% versus 63%), because it splits part of the multi-article stories.

### Three topics over time

| Topic | Articles / outlets | Events | Active days (first – last) | Concentration | Purity |
|---|---|---:|---|---:|---:|
| Israeli government, Eisenkot–Netanyahu | 230 / 55 | 84 | 32 (7 Nov – 14 Dec) | 0.63 | 0.93 |
| NASA Roman Space Telescope | 67 / 55 | 14 | 10 (1 – 14 Dec) | 0.73 | 0.94 |
| Voyager 1 one light-day from Earth | 77 / 59 | 14 | 15 (7 – 27 Nov) | 0.69 | 1.00 |

**Daily articles (the peaks):**
- **Israeli government:** a slow build-up with 1–6 articles a day in November, then 13 on 28 Nov (Netanyahu offers to rotate the premiership), 24 and 23 on 6–7 Dec (deadline to end the Netanyahu era), and 26 and 26 on 10–11 Dec (on the verge of forming the government).
- **Roman telescope:** almost nothing until 26 on 7 Dec and 20 on 8 Dec (first images), then 2–5 a day.
- **Voyager 1:** a build-up from 13 Nov, a peak of 17 on 18 Nov and 21 on 19 Nov, then a fade-out by 27 Nov.

How the two measures are defined:
- **Concentration:** the share of articles containing the story keyword that fall in this topic.
- **Purity:** the share of the topic's articles that contain the keyword.

## §7 Reliability: automatic vs gold ranking, 8 December

There are 3,047 gold articles scored on 8 Dec; another 324 are excluded or cover several stories.

- **Agreement:** **8 of the gold top 10 stories are in the automatic top 10**, and the first six are in exactly the same order.
- **Counts:** for the gold top 10, the automatic story captures a median of **88%** of the story's articles. Counts are lower bounds, by about 10–15% for the top stories.
- **Purity:** the automatic top-10 stories are pure, with 9 of 10 at 100%. Megaspeed is at 87%.

| Gold rank | Story | Gold articles / outlets | Captured by the main automatic story | Automatic rank |
|---:|---|---|---:|---:|
| 1 | Roman Space Telescope first images | 23 / 22 | 20 (87%) | 1 |
| 2 | Pink files for divorce | 19 / 18 | 17 (89%) | 2 |
| 3 | AfD governs a German state | 16 / 11 | 15 (94%) | 3 |
| 4 | Megaspeed Nvidia chips indictment | 14 / 13 | 13 (93%) | 4 |
| 5 | Woolworths cyber-attack | 14 / 9 | 12 (86%) | 5 |
| 6 | Frank Miller dies | 11 / 11 | 11 (100%) | 6 |
| 7 | Trump threatens troops/Ukraine aid over shutdown | 10 / 9 | 8 (80%) | 9 |
| 8 | Michigan coaching candidates after DeBoer | 10 / 6 | 5 (50%), split into 6 pieces | 20 |
| 9 | Ocasio-Cortez Senate run | 9 / 6 | 8 (89%) | 10 |
| 10 | Nvidia lawyer on Jensen Huang's affair | 9 / 9 | 2 (22%), split into 6 pieces | 103 |

The two misses are stories told from many angles (coaching rumours; testimony in an ongoing affair). Their articles share the subject but not the wording, so the system leaves them as separate pieces. The two automatic top-10 stories that are not in the gold top 10 (Declan Rice, Frehiwot Gesese) are ranked 11th and 12th in the gold.

### Ranking by distinct outlets (as on the site)

The site ranks the stories of a day by **distinct outlets** (`observatory/templates/home.html`), and shows articles as a minimum. With the same criterion on both sides (ties broken by articles):

- **Agreement:** 8 of the gold top 10 are in the automatic top 10, and ranks 1–3 coincide.
- **Capture:** the median capture is 90% of the story's outlets (88% of its articles).
- **The two misses:** the Nvidia lawyer testimony (automatic rank 86, 6 pieces) and the upgraded charges in the NYC killing of Liang Jie Cai (automatic rank 87, 7 pieces).
- **Automatic stories outside the gold top 10:** Declan Rice and Ocasio-Cortez, ranked 16th and 15th in the gold.

The technical report uses this ranking.

## Figures already available from the repository (§7)

These come from `REGISTRO_ESPERIMENTI.md` (10 Dec) and `quality/02_…V13.md`. They are not recomputed here.

| Configuration on the gold 5–8 Dec | Article → event B-cubed P / R | Pairwise P / R | Article → topic B-cubed P / R | Pairwise P / R |
|---|---|---|---|---|
| Anchor rule | 72.4 / 33.3 | 77.3 / 18.3 | 73.8 / 34.3 | 80.1 / 12.4 |
| near 96 h | 72.4 / 33.3 | 77.3 / 18.3 | 64.9 / 49.2 | 74.7 / 29.6 |
| near 24 h | 72.4 / 33.3 | 77.3 / 18.3 | 69.7 / 47.8 | 77.3 / 24.8 |
| **+ 3-day fusion and topic move (live since 13 Dec)** | **73.1 / 41.6** | **77.9 / 29.8** | **69.9 / 51.6** | **78.9 / 32.9** |

- **Day merge at 0.88** on the full 8 Dec reference: pair P/R goes from 0.965 / 0.254 to 0.978 / 0.546. Only 34% of the true pairs have cosine ≥ 0.879.
- **v13 model comparison:** Snowflake A has event B-cubed P 0.982 / R 0.924 (F0.5 0.970) at 18.3 texts/s. Mixedbread reaches F0.5 0.974 at 2.5 texts/s, and EmbeddingGemma 0.942 at best at 4.4 texts/s.

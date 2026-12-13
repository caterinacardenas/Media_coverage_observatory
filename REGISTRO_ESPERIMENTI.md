# Registro esperimenti Media Coverage Observatory

Il registro ricostruisce gli esperimenti in ordine di apertura dei worktree. Per ciascuno riporta l’ipotesi, i risultati recuperabili, gli artefatti conservati e la decisione concordata. La revisione iniziale è partita dal checkout principale e da 12 worktree collegati.

I percorsi sotto `var/` e nelle directory operative identificano materiali locali al server. I rapporti nel repository sono consultabili dai collegamenti qui sotto.

## Rapporti nel repository

- [Guida di annotazione](quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md)
- [Benchmark v13 del clustering](quality/02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.md)
- [Valutazione delle etichette v13](quality/03_EVENT_TOPIC_LABEL_EVALUATION_V13.md)
- [Esperimento di assegnazione evento–topic v13](quality/04_EVENT_TO_TOPIC_RULE_EXPERIMENT_V13.md)
- [Validazione dell’assegnazione evento–topic v0364](quality/05_EVENT_TO_TOPIC_RULE_VALIDATION_V0364.md)
- [Esperimento sulle ancore nominali v0364](quality/06_EVENT_TO_TOPIC_NAME_ANCHOR_EXPERIMENT_V0364.md)
- [Protocollo dello studio copertura e mercati (bozza)](quality/07_MARKETS_COVERAGE_PROTOCOL.md)
- [Replay delle storie (prototipo)](quality/STORY_REPLAY.md)
- [Recupero dei candidati per le storie](quality/STORY_RETRIEVAL.md)
- [Verifica testuale dei collegamenti fra storie](quality/STORY_VERIFICATION.md)

## 18 novembre 2026 · Pilot di qualità del clustering

Il worktree `.mco-quality-20261118` è stato creato dal primo prototipo (`352c729`) sul branch locale `codex/mco-quality-20261118`. Contiene il pilot inglese del 17–18 novembre con **720 articoli, 605 eventi e 389 topic** prima della calibrazione. [Commit del prototipo](https://github.com/caterinacardenas/Media_coverage_observatory/commit/352c7295628297e8e71dea50dd812a8ef6d555be)

La calibrazione successiva ha valutato le soglie articolo–evento ed evento–topic con coppie annotate, sul modello `snowflake-arctic-embed:33m`. Dopo aver escluso 10 pagine di consenso DPG, il test selezionò soglie `0.835` e `0.76` con una regola lessicale sui titoli. Sul piccolo holdout, precisione e richiamo furono rispettivamente 1,00 e 0,80 per gli eventi, 1,00 e 0,857 per i topic. Il benchmark manuale introdotto il 25 novembre ha poi sostituito il protocollo pilot. [Rapporto storico](https://github.com/caterinacardenas/Media_coverage_observatory/blob/3b85d10a8e43341ca8dfcc56d76dbc672cef3d3e/quality/README.md) · [Passaggio al benchmark manuale](https://github.com/caterinacardenas/Media_coverage_observatory/commit/df3b360f2454c2584ff0ad3f178bbc415549657e)

Il branch storico aveva zero commit esclusivi rispetto a `origin/main` e nessuna modifica tracciata. Il solo file ignorato era `var/pilot.sqlite3`. La copia `var/pilot-before-quality.sqlite3` nel checkout principale contiene lo stesso schema e le stesse righe in tutte le 11 tabelle. I file SQLite avevano hash binari diversi.

**Chiuso il 4 dicembre 2026.** Worktree e branch locale rimossi dopo conferma. La copia `var/pilot-before-quality.sqlite3` resta nel checkout principale e il rapporto storico è in Git.

## 30 novembre 2026 · Rinnovo della dashboard

`dashboard-integration` è stato aperto alla base `fc6195b`, che aveva appena adottato il Benchmark A per le nuove assegnazioni ai topic. Il 2 dicembre il worktree ha prodotto `c005827`, con il grafico dei trend in evidenza, la scelta tra Top 10 ed elenco completo e la paginazione di topic ed eventi. Subito dopo, `0dc0f46` ha eliminato i tag possessivi duplicati. Entrambi i commit sono nella cronologia di `main`. [Rinnovo dashboard](https://github.com/caterinacardenas/Media_coverage_observatory/commit/c005827f60d5cdb502b01aa1a91f8a8c15936741) · [Correzione dei tag](https://github.com/caterinacardenas/Media_coverage_observatory/commit/0dc0f462adf9e2c01f3123e11538a54721b0495c)

`var/experiments/dashboard-integration-check` conserva la patch iniziale, gli script di verifica e i log di 50 test passati. La patch ha lo stesso `patch-id` di `c005827`. I database e lo script usati per il rilascio sono in `var/experiments/dashboard-deploy-c005827`. Le unità live attuali usano copie di release in altre directory.

**Chiuso il 4 dicembre 2026.** Il solo worktree `dashboard-integration` è stato rimosso dopo conferma. Le cartelle `dashboard-integration-check` e `dashboard-deploy-c005827` restano sul server.

## 2 dicembre 2026 · Riconciliazione di eventi frammentati

Alle 11:17 `e035bb3` ha introdotto i collegamenti tra frammenti dello stesso fatto. Alle 16:01 `424d105` ha aggiunto regole strutturate per leggere soggetti e sviluppi nei titoli inglesi, anche tra topic diversi. La dashboard può mostrare i frammenti sotto l’evento canonico. Il database conserva la regola e gli articoli che giustificano il collegamento.

Nel replay su 26.193 articoli e riferimento v0364, la variante strutturata ha aggiunto 10 coppie corrette e zero errori rispetto alla base. Sul campione riservato ha aggiunto 2 coppie corrette e zero errori. Il beneficio osservato è limitato. Sono passati 61 test automatici, inclusi i 7 mirati. I risultati si trovano in `var/experiments/event-reconciliation-full.json` e `event-reconciliation-held-out.json`, con calibrazioni, casi specifici e SQLite di anteprima nello stesso livello.

**Conservato dopo conferma il 4 dicembre 2026.** Il worktree e i replay restano disponibili come esperimento di ricerca. I commit `e035bb3` e `424d105` sono fuori da `main`.

**Archiviato il 6 dicembre 2026.** Il worktree è stato rimosso dopo averne salvato archivio, diff e stato in `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z`. I replay `event-reconciliation-*` restano in `var/experiments`.

## 2 dicembre 2026 · Prima dashboard per categorie GNews

`category-dashboard` è stato aperto alle 11:18 dal commit `0dc0f46`. Ha introdotto due cambiamenti collegati. Il worker registra la provenienza GNews di ogni articolo nella tabella `article_categories`. La dashboard usa quelle associazioni per filtrare articoli, eventi e topic per categoria e contare gli eventi distinti per giorno. Il calendario distingue giornate senza risultati da finestre di acquisizione mancanti.

Alle 11:25 la prima release è stata esposta su `8444`. Alle 11:30 è stata aggiunta la rotta `/categories/` su `8443` con `category-dashboard-check/serve-mounted.py`. Dall’allineamento del 5 dicembre la rotta usa il comando `serve` di `main` con `OBS_URL_PREFIX=/categories`.

Il worktree ha 18 file modificati e zero commit esclusivi. `var/experiments/category-dashboard-check/category-dashboard.patch` è identica al diff del worktree. Applicata alla base `0dc0f46`, ricostruisce tutti i 68 file tracciati, che coincidono anche con la prima release `0dc0f46-categories-94950b07dca5`. I 54 test sono passati sulla copia ricostruita.

**Chiuso il 4 dicembre 2026.** La prima dashboard categorie è stata integrata in `main` insieme alla deduplicazione. I 59 test sono passati, compreso quello sulle categorie degli articoli deduplicati, e il controllo in Firefox ha verificato grafico, filtri, paginazione e vista mobile. Il worktree è stato rimosso dopo il push. La prima release e `category-dashboard-check`, incluso lo script usato allora su `/categories/`, sono state conservate. [Commit `9d7145f`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/9d7145f26fa41bb436241061a42f2d092f92d971)

## 2 dicembre 2026 · Barre impilate per i cinque eventi principali

`category-dashboard-stacked` è stato aperto alle 11:35. Il grafico per categorie seleziona i cinque eventi con più articoli nella finestra. Per ogni giorno impila i conteggi degli articoli per evento e collega le serie al dettaglio. La release delle 11:42 mostra come parziale una giornata con categorie recuperate a posteriori, quando manca la registrazione di una finestra di acquisizione completa.

Nella configurazione verificata il 5 dicembre, la rotta `8443/categories/` impila gli articoli dei cinque eventi più coperti nell’intera finestra. La dashboard indipendente su `8444` selezionava fino a cinque eventi per ogni giorno e impila gli articoli di quella selezione giornaliera. Il delta rispetto alla prima dashboard riguarda sei file, incluso il test.

`var/experiments/category-dashboard-stacked-check/category-dashboard-stacked.patch` è identica al diff del worktree. Ricostruisce tutti i 68 file tracciati della release finale `0dc0f46-categories-stacked-97791378f9cb`. I 54 test sono passati sulla copia ricostruita. La cartella `category-dashboard-stacked-check` conserva anche gli script e gli esiti del recupero delle categorie storiche.

**Chiuso il 4 dicembre 2026.** Il delta di sei file è stato integrato in `main`. I 59 test sono passati e Firefox ha verificato le cinque serie impilate, i link sotto `/categories/`, entrambi i paginatori e la vista mobile. Dopo il push è stato rimosso il worktree. La release finale e `category-dashboard-stacked-check` sono conservate. [Commit `54f8aee`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/54f8aeebc6f07ee6bae2c560099974fdf75daa2d)

## 2 dicembre 2026 · Tooltip sui segmenti delle barre

`category-dashboard-tooltip` è stato aperto alle 11:50. Rispetto alle barre impilate del worktree precedente, il delta tocca un solo file, `observatory/static/chart.js`. Il puntatore individua il singolo segmento sotto il mouse e mostra l’evento corrispondente. Fuori dai segmenti il tooltip si chiude. La navigazione da tastiera resta disponibile.

La release delle 11:52 `0dc0f46-categories-tooltip-75d751e10759` coincide con i 68 file tracciati del worktree. Il suo `chart.js` coincideva con quello della release dedicata a `8443/categories/`. Il codice comune del 5 dicembre conserva il comportamento del tooltip. La dashboard indipendente su `8444` adatta il tooltip al grafico che seleziona gli eventi più coperti separatamente per ogni giorno.

`var/experiments/category-dashboard-tooltip-check` conserva la patch verificata, il test del passaggio tra segmenti in Firefox, lo script di rilascio e le prove del recupero delle categorie su finestre brevi. Il controllo in Firefox su copia SQLite ha verificato il passaggio tra due segmenti, la scomparsa del tooltip nelle aree vuote e l’uso della tastiera.

**Chiuso il 4 dicembre 2026.** Il delta di `chart.js` è stato integrato in `main`. Sono passati 59 test e due verifiche Firefox su tooltip, tastiera, barre impilate, paginazione e vista mobile. Dopo il push è stato rimosso il worktree. La release e la cartella `category-dashboard-tooltip-check` sono conservate. [Commit `703c2ad`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/703c2ad52d051874a721a64fb6bad5820f4e8a1c)

## 3 dicembre 2026 · Esclusione dei titoli delle pagine di attesa

Il worktree `.mco-placeholder-titles` è stato aperto alle 12:37. Alle 12:42 il commit locale `e42063a` ha ampliato il filtro delle pagine tecniche DPG. Esclude titoli interi come `Just a moment…` e `One moment, please` in qualunque testata, prima che vengano salvati e clusterizzati. I titoli più lunghi che contengono queste parole restano ammessi.

Lo stesso commit estende il comando `cleanup` ai record storici. Ricostruisce i gruppi interessati, invalida le etichette da rigenerare e gestisce gli ID che SQLite può riusare. Sono passati tutti i 56 test del worktree, compresi quelli su acquisizione, riparazione delle etichette e rimozione durante il calcolo degli embedding.

Al momento della prova, il worker live usava ancora il filtro DPG. Una lettura del database ha contato 38 titoli che corrispondevano alla nuova regola in 16 testate, dal 10 novembre al 4 dicembre. Il worktree conteneva il commit sperimentale e cache Python.

**Chiuso il 4 dicembre 2026.** Il filtro ora include il titolo intero `Checking your browser`, osservato nell’evento `103730`. Su una copia dell’archivio con schema etichette 3, `cleanup` ha rimosso 88 record, di cui 50 con quel titolo, e ha rimesso in coda le etichette dei gruppi superstiti. La verifica SQLite è passata e la seconda esecuzione ha rimosso zero record. Sono passati 63 test automatici. Il worktree è stato rimosso dopo il push. La prova di pulizia ha usato esclusivamente la copia. [Commit `56940a1`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/56940a10bcec1366cdd0cf1673dadb9b430e44ef)

## Esperimento già concluso · Deduplicazione in acquisizione

Il worktree `Media_coverage_observatory-dedup` ha sviluppato il confronto dei metadati degli articoli e la registrazione di URL e ID GNews alternativi. Il 4 dicembre 2026 la regola è entrata in produzione sul worker, il worktree è stato rimosso e il commit è stato pubblicato su `main`. [Commit `47c4520`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/47c4520c9190c3e3282e10dcbc78f30f091921ab)

## 3 dicembre 2026 · Prima variante dei tag concettuali

`topic-tag-concepts` è stato aperto alle 19:30. La revisione 3 propone tag per i topic raggruppando formulazioni equivalenti e contando il supporto su eventi distinti. Il worktree contiene il generatore dei tag, la migrazione allo schema 3 e l’integrazione con worker e dashboard.

`topic-tag-stability` è la revisione 4 successiva, adottata poi dal worker. Mantiene i tag già supportati e richiede un margine di miglioramento per sostituirli. Nel campione salvato di 60 topic, i due output differiscono su 4 topic. Il confronto misura le differenze, mentre la qualità dei singoli tag resta da valutare.

`var/experiments/topic-tag-concepts-check` conserva patch, campione e risultati. La patch coincide con il diff del worktree e, applicata a `0dc0f46`, ricostruisce tutti i 71 file tracciati. I 59 test sono passati sulla copia ricostruita.

**Chiuso il 4 dicembre 2026.** Il solo worktree `topic-tag-concepts` è stato rimosso. I risultati restano in `var/experiments/topic-tag-concepts-check/review-tags.json` con la patch, il log dei test, `gold.sqlite3` e `term-cache.sqlite3`. Entrambi i database hanno superato il controllo d’integrità. Le due revisioni differiscono sui topic `29041`, `29802`, `31080` e `32084`. La revisione 3 produce 24 topic con un tag, 9 con due e 27 con tre. La revisione 4 produce rispettivamente 20, 13 e 27.

## 3 dicembre 2026 · Stabilità dei tag dei topic

`topic-tag-stability` è stato aperto alle 20:14 ed è la revisione 4 dei tag concettuali. Mantiene i tag sostenuti dagli articoli quando arrivano nuove acquisizioni. Un tag candidato può sostituirne uno esistente se supera il margine del 15%. Il sistema punta a due tag per un topic con un solo evento e a tre quando gli eventi sono più di uno, in base al supporto disponibile.

La migrazione allo schema 3 richiede almeno un tag per topic e usa `Topic to review` come valore provvisorio. Il rilascio del 3 dicembre ha aggiornato 80 topic. I file del generatore, delle etichette e della migrazione coincidevano con quelli delle quattro unità in produzione al momento della verifica.

`var/experiments/topic-tag-stability-check` conserva patch, campione e cache dei termini. La patch ricostruisce tutti i 71 file tracciati a partire da `0dc0f46`. I 61 test sono passati sulla copia ricostruita. `topic-tag-stability-live` conserva il preflight, la copia pre-migrazione e il resoconto del rilascio.

**Chiuso il 4 dicembre 2026.** La revisione 4 e la migrazione allo schema 3 sono state integrate in `main`. I 71 test sono passati. Su una copia dell’archivio pre-rilascio, la migrazione ha conservato ID, assegnazioni e tag validi di 67.558 topic. Il controllo d’integrità è passato e una seconda esecuzione ha lasciato identici i dati. Il worktree è stato rimosso dopo il push. Restano le cartelle `topic-tag-stability-check` e `topic-tag-stability-live`. [Commit `1316d0a`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/1316d0a23a9c20082e5cf1fed8a8e127a86bf3e2)

## 3 dicembre 2026 · Visualizzazione dei topic con soli tag

`topic-tags-only` è stato aperto alle 20:44. Con `OBS_TOPIC_TAGS_ONLY=1`, i tag diventano il titolo visibile dei topic nelle classifiche, nei collegamenti e nelle pagine di dettaglio. Il titolo rappresentativo dell’evento resta disponibile. La dashboard indipendente su `8444` ha adottato l’opzione con la release delle 20:45.

Il worktree copia una release che aveva già il grafico dei cinque eventi più coperti per ciascun giorno. Il delta dei soli tag riguarda `observatory/__main__.py`, `observatory/web.py` e `tests/test_observatory.py`. Il manifest di `var/experiments/topic-tags-only-live` identifica la release di partenza.

Applicando la patch incrementale alla release precedente ho ricostruito tutti i 71 file presenti nel worktree. Il codice coincideva con la release dedicata a `8444` in uso al momento della verifica. Sono passati **63 test** sulla copia ricostruita.

**Chiuso il 4 dicembre 2026.** L’opzione `OBS_TOPIC_TAGS_ONLY` è stata integrata in `main` in tre file. Sono passati 72 test. Entrambi i valori dell’opzione sono stati verificati con il comando `serve` su copie temporanee. Il worktree è stato rimosso dopo il push e restano patch, manifest e release. [Commit `bdca3d4`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/bdca3d43bcde0009d4e2ac84ae722521b40fff28)

## 4 dicembre 2026 · Copertura giornalistica e mercati

`coverage-and-markets` è stato aperto alle 11:03 per studiare la relazione fra la copertura giornalistica delle società e i movimenti dei prezzi. Ha un archivio separato per calendario delle sedute, finestre GNews e revisione della pertinenza. Le pagine `/markets` confrontano volume di notizie, movimenti per società e mercato di riferimento SPY. Il modulo web si attiva con `OBS_MARKETS_DB_PATH`.

`coverage-and-markets/var/markets.sqlite3` contiene 891 articoli acquisiti, 64 sedute e 80 finestre di ricerca. `var/markets/review-assessments-2026-12-04.json` contiene una valutazione provvisoria di 337 articoli per 30 società. Le basi `demo.sqlite3` e `site-demo.sqlite3` servono la dimostrazione con dati sintetici. L’anteprima è stata eseguita su `8081` e al controllo la porta era libera.

`var/markets/figures/dashboard-worktree.diff`, applicata a `0dc0f46`, ricostruisce tutti gli 82 file sorgente, inclusi quelli ancora fuori da Git. I 12 test mirati sono passati sulla copia. La patch, l’archivio della ricerca, la revisione e le figure risiedono dentro il worktree.

**Conservato dopo conferma il 4 dicembre 2026.** Il worktree rimane disponibile con il suo archivio, la revisione provvisoria, i demo, le figure e le patch. La ricerca e la relativa validazione possono riprendere da questa directory.

**Integrato su `main` il 7 dicembre 2026.** Il lavoro del worktree (commit `ffa598e`) è stato portato su `main` e completato con:

- prezzi giornalieri corretti per frazionamenti e dividendi (`adjust=all`);
- estensione del calendario con le nuove sedute;
- date delle trimestrali dagli 8-K SEC con Item 2.02. `acceptanceDateTime` è in UTC: i comunicati Apple delle 16:30 di New York risultano alle 20:30Z d'estate e alle 21:30Z d'inverno;
- analisi H1–H4 con ritardi da −2 a +2, event study, regressione e risultati per azienda;
- comandi `markets-daily` e `markets-analyze`.

L'ipotesi principale (H1) è che la copertura anomala del giorno `t` sia associata a `|AR|` dello stesso giorno, al netto di SPY. Restano da fare:

- la revisione manuale delle ricerche;
- lo storico completo;
- il protocollo congelato `quality/07_MARKETS_COVERAGE_PROTOCOL.md`;
- il report `quality/08_MARKETS_COVERAGE_ANALYSIS.md`.

Istruzioni nel [README](README.md#copertura-e-mercati-studio-facoltativo).

Il 7 dicembre la prima revisione delle ricerche ha portato a tre decisioni: criterio largo di pertinenza, una correzione della ricerca anche per le aziende escluse per volume, esclusione di Goldman Sachs e JPMorgan. Le motivazioni sono nel [protocollo](quality/07_MARKETS_COVERAGE_PROTOCOL.md). Segue un secondo giro di controllo su 22 aziende.

L'8 dicembre il secondo giro ha chiuso la selezione e congelato il protocollo. Restano 8 aziende: AAPL, AMZN, BA, DIS, GOOGL, MCD, MSFT, NKE (`observatory/markets/companies.json`). Undici sono escluse per volume, NVDA, WMT e V per pertinenza. Per le ricerche invariate i due campioni sono valutati insieme (decisione 6, deviazione dichiarata).

Il 9 dicembre è stato calcolato il risultato ufficiale, con dati fino all'8 dicembre: 34 sedute e 272 finestre su 272. H1 vale 0,01, con intervallo da −0,07 a 0,09: nessun legame fra copertura anomala e ampiezza dei movimenti, anche senza trimestrali, senza Microsoft o con la soglia al 15%. Il resoconto è in [quality/08_MARKETS_COVERAGE_ANALYSIS.md](quality/08_MARKETS_COVERAGE_ANALYSIS.md). La variante a 10 aziende (soglia al 25%) è stata tolta.

Il 10 dicembre lo storico è stato esteso di 30 sedute, dal 9 settembre (decisione 7 del protocollo). L'analisi è una sola, quella estesa, e sostituisce il calcolo sulle 31 sedute. Risultato ufficiale sulle 64 sedute fino all'8 dicembre: H1 = 0,00 (−0,06; 0,07), 512 coppie, nessun legame anche senza trimestrali, senza Microsoft o con la soglia al 15%.

## 4 dicembre 2026 · Primo replay delle storie

`story-prototype` è stato aperto alle 14:46. Il prototipo prova a collegare nel tempo gli sviluppi della stessa vicenda. La similarità degli embedding propone i candidati, mentre riferimenti espliciti nei titoli e nelle descrizioni, come un’edizione numerata o un riferimento a una decisione, permettono il collegamento. Il benchmark riproduce le acquisizioni in ordine cronologico, usando a turno eventi annotati e generati dal matcher.

Sul riferimento v0364, con eventi generati dal matcher e misura a livello di articolo, la precisione delle coppie sale dal 30,17% al 75,91% e il richiamo scende dal 44,11% al 17,04%. La regola riduce gli accorpamenti fra vicende diverse e lascia molte storie frammentate. È un risultato di sviluppo su dataset esistenti. Il benchmark è offline.

I risultati completi sono in `var/experiments/story-benchmark-v13` e `story-benchmark-v364`, con 20 e 60 coppie di titoli per revisione umana. Le cartelle `story-evidence-*` e `story-prototype-v364` conservano le iterazioni precedenti. Il worktree ha quattro file tracciati modificati e nove nuovi. Una ricostruzione temporanea a partire da `0dc0f46` ha riprodotto tutti i 77 file sorgente e passato 64 test.

**Conservato su indicazione dell’operatore.** `story-prototype` resta disponibile come worktree insieme ai suoi replay. La prima implementazione del collegamento basato su evidenze può essere ripresa da questa directory.

**Archiviato il 6 dicembre 2026.** Il replay è stato portato su `main`. Il worktree è stato rimosso dopo averne salvato archivio, diff e stato in `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z`. Il resoconto è ora in [quality/STORY_REPLAY.md](quality/STORY_REPLAY.md).

## 4 dicembre 2026 · Recupero dei candidati per le storie

`story-retrieval` è stato aperto alle 16:50 dal commit `47c4520`. Il primo prototipo proponeva fino a dieci eventi simili, oltre ai topic trovati tramite riferimenti esatti. Questo replay guarda anche gli eventi fino al cinquantesimo posto e aggiunge candidati da un massimo di dieci topic distinti. I criteri per confermare un collegamento e la finestra di revisione di 48 ore sono gli stessi in entrambe le varianti.

Su v0364, alla prima decisione e con eventi generati dal matcher, la ricerca estesa trova il topic precedente corretto in 769 casi su 841, rispetto a 732. I collegamenti corretti restano 3. Su v13 i candidati corretti passano da 770 a 779 su 800 e i collegamenti restano 2. Le metriche di articolo, evento e dashboard coincidono a ogni checkpoint.

Nella revisione di 30 collegamenti mancati su v0364, in 19 casi un candidato era arrivato alla verifica e l’estrattore aveva trascurato un riferimento specifico. In 2 casi mancava il candidato, in 8 le evidenze erano insufficienti e in 1 più topic erano compatibili. Il resoconto è in `var/experiments/story-retrieval-v364/missed-link-review.json`. I replay sono in `story-retrieval-v13` e `story-retrieval-v364`, con le impostazioni in `var/experiments/story-retrieval-settings.json`.

Una ricostruzione temporanea ha riprodotto tutti i 79 file sorgente. Sono passati 71 test.

**Conservato su indicazione dell’operatore il 5 dicembre 2026.** Il worktree e i replay restano disponibili per il lavoro in un’altra sessione.

**Archiviato il 6 dicembre 2026.** Il worktree è stato rimosso dopo averne salvato archivio, diff e stato in `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z`. I replay restano in `var/experiments` e il resoconto è in [quality/STORY_RETRIEVAL.md](quality/STORY_RETRIEVAL.md).

## 4 e 5 dicembre 2026 · Verifica testuale dei collegamenti fra storie

`story-verifier` è stato aperto il 4 dicembre alle 22:15 dal commit `703c2ad`. Nel replay, quando i riferimenti esatti non bastano e i candidati sono compatibili, un modello locale propone se due sviluppi appartengono alla stessa storia. Per approvare un collegamento deve indicare un episodio e citare un passaggio per ciascuno dei due articoli.

Sul benchmark v0364 con eventi generati dal matcher, nelle dieci pagine confrontate gli articoli mancanti calano da 572 a 533 e quelli di altre storie salgono da 1 a 9. Tra i nuovi collegamenti con giudizio disponibile fra sviluppi distinti, 14 su 21 sono corretti. Su v13 gli articoli mancanti passano da 377 a 373 e quelli di altre storie restano 2.

Il modello `qwen3:0.6b` ha risposto `same_story` in tutte le 3.021 chiamate dei due replay. La verifica delle citazioni ha accettato 492 confronti. In alcuni casi sono passate citazioni che identificavano un torneo o un programma comune, ma riguardavano episodi distinti. Il rapporto propone di mantenere la regola basata sui riferimenti espliciti come impostazione predefinita.

I risultati completi sono in `var/experiments/story-verifier-v13` e `story-verifier-v364`, con `scores.json`, `summary.json` e il log delle decisioni. Il resoconto in [quality/STORY_VERIFICATION.md](quality/STORY_VERIFICATION.md) riporta 84 test passati.

**Archiviato il 6 dicembre 2026.** Il verificatore non è stato portato su `main`. Il worktree è stato rimosso dopo averne salvato archivio, diff e stato in `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z`. Il codice del verificatore si recupera da `story-verifier.tar.gz`.

**Stato della revisione al 5 dicembre 2026.** Esaminati i cinque worktree collegati ancora presenti. Il sesto checkout registrato è quello principale di `main`.

## 5 dicembre 2026 · Allineamento di main e delle release live

Il checkout locale di `main` e GitHub sono stati allineati al commit `5f04133`. Le tre dashboard e il worker sono stati avviati da uno snapshot pulito dello stesso commit. Le 17 modifiche locali sono state ripristinate nel checkout dopo l’aggiornamento. [Commit `5f04133`](https://github.com/caterinacardenas/Media_coverage_observatory/commit/5f041336384455a767afd13a463d3ad6ef7d66f4)

Con questa release il worker scartava i titoli esatti `Checking your browser` durante l’acquisizione e usava lo stesso archivio SQLite delle dashboard. La rimozione dei record storici è stata provata sulla copia documentata nell’esperimento sui titoli delle pagine di attesa.

Con quella configurazione la dashboard su `8444` selezionava fino a cinque eventi per giorno con `OBS_CATEGORY_DAILY_EVENTS=1` e mostrava i soli tag dei topic con `OBS_TOPIC_TAGS_ONLY=1`. La rotta `/categories/` su `8443` mostrava i cinque eventi più coperti nell’intera finestra. La dashboard principale mostrava l’andamento dei topic.

Sono passati 73 test automatici, le verifiche delle viste in Firefox e le prove delle tre modalità e dell’avvio del worker su una copia del database di produzione. Il primo ciclo live sulla release comune (846) è terminato alle 13:16. Il worker ha acquisito e assegnato ai cluster 64 articoli. Tra i nuovi record, nessuno aveva il titolo `Checking your browser`.

## 5 e 6 dicembre 2026 · Evidenza stretta e ancore nominali

Il porting del replay delle storie è entrato in `main` con `d933abc`. I replay successivi hanno misurato l’uso di nomi rari condivisi per recuperare eventi mancanti e hanno provato una soglia proporzionale e il controllo dei conflitti di episodio. Il commit `3dd9b00` ha poi aggiunto la modalità ad ancore al worker. Le metriche dei replay e le impostazioni sono nel rapporto. [Esperimento sulle ancore nominali](quality/06_EVENT_TO_TOPIC_NAME_ANCHOR_EXPERIMENT_V0364.md)

Tra le varianti è stata scelta la soglia assoluta df ≤ 10 con coseno ≥ 0,80. Su v364 riduce gli articoli mancanti da 572 a 492 e porta gli estranei confermati da 1 a 11. La variante df ≤ 25 recupera di più (364 mancanti), ma con 65 estranei. Riscaldare l’indice delle frequenze nel replay è stato escluso su indicazione dell’operatore.

**In produzione dal 6 dicembre 2026.** Prima del deploy il database è stato copiato con l’API di backup SQLite in `~/.local/share/media-coverage-observatory/backups/anchor-rule-20261206T151305Z`, insieme al drop-in precedente `99-story-evidence.conf`. Il drop-in `99-zz-anchor-rule.conf` ha portato il worker sulla release `3dd9b00…-anchor-rule` con `OBS_TOPIC_ASSIGNMENT=anchor`. Al primo ciclo il worker ha costruito il lessico dei nomi dalle descrizioni archiviate e indicizzato le ancore degli eventi delle ultime quattro settimane. I cicli successivi hanno mantenuto la durata precedente, circa 392 secondi per 72 articoli. I primi collegamenti `shared_anchor` live, tra cui Derek McInnes/Ibrox e Dhurandhar, vanno controllati a campione: il primo sembra un falso positivo.

Per il rollback si rimuove il drop-in della regola ad ancore e si riavvia il worker con `systemctl --user daemon-reload` e `restart`. Le assegnazioni già fatte non vengono ricalcolate.

## 6 dicembre 2026 · Pulizia dei worktree e allineamento del live a main

Sono stati rimossi sei worktree superati: `event-reconciliation-worktree`, `story-evidence-live`, `story-five-day-code`, `story-prototype`, `story-retrieval` e `story-verifier`. Prima della rimozione, per ciascuno sono stati salvati in `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z` un archivio `tar.gz` completo, il diff rispetto al proprio commit e lo stato Git. I tre rapporti `STORY_*.md` sono stati recuperati in `quality/`. Su indicazione dell’operatore resta il solo worktree `coverage-and-markets`.

Le quattro unità systemd puntano allo snapshot del commit di `main` che introduce questa voce. Lo snapshot è in `releases/main-20261206`, che registra il commit in `RELEASE_COMMIT`, con il drop-in `99-zzz-live-main.conf`. Il worker mantiene `OBS_TOPIC_ASSIGNMENT=anchor`. Codice live e `main` coincidono di nuovo.

## 6 dicembre 2026 · Misure del live e collegamento per quasi-fusione

[LIVE_METRICS_V0364.md](LIVE_METRICS_V0364.md) misura su v0364 il codice live con le sue impostazioni: BCubed, con l'elemento stesso escluso e anche limitato ai gruppi annotati di almeno due elementi, e pairwise per articolo → evento, evento → topic e articolo → topic. Durante la misura è emerso che i replay delle storie usavano per il matcher la soglia predefinita `0.835` con override `0.90`, non `0.879` e `0.95` del live. I numeri assoluti di `quality/06` non descrivono quindi il live, anche se il confronto fra regole resta valido.

Portare il matcher a `0.835` aumentava il richiamo dei topic, ma abbassava la precisione articolo → evento dal 71,1% al 58,0%. È stata quindi provata la regola `near`: gli eventi restano a `0.879`, ma un nuovo evento che il matcher avrebbe unito a un evento esistente con soglia più larga entra nel topic di quell'evento.
- Soglie provate: 0,835, 0,85 e 0,86. È stata scelta **0,85**.
- Articolo → topic BCubed: da 80,6% / 40,6% a 73,1% / 54,3%.
- Dieci pagine principali: 524 articoli mancanti invece di 589, 13 di altre storie invece di 2, sviluppo del picco identificabile in 6/10 invece di 3/10.
- Il limite di circa 10 articoli estranei è superato di poco: 9 sono sulla pagina Manchester United. L'operatore ha deciso di andare in live comunque.

**In produzione dal 6 dicembre 2026.** Prima del passaggio il database è stato copiato con l'API di backup SQLite in `~/.local/share/media-coverage-observatory/backups/near-rule-20261206T180236Z` (`quick_check` superato), insieme al drop-in precedente del worker. La release `main-20261206-near` contiene il commit di `main` che introduce questa voce. Le quattro unità puntano a questa release tramite `99-zzz-live-main.conf`, e il worker usa `OBS_TOPIC_ASSIGNMENT=near`. Le direzioni per proseguire sono in [PROSSIMI_PASSI.md](PROSSIMI_PASSI.md).

**Applicazione retroattiva agli ultimi 5 giorni (6 dicembre 2026, 20:41–20:58).** Su richiesta dell'operatore, `scripts/backfill_near_links.py` ha applicato il collegamento `near` agli eventi del database live con primo articolo dal 1° dicembre 2026 alle 19:41 UTC, così le dashboard mostrano subito le storie riunite.
- Per ogni evento, in ordine di creazione, l'articolo di apertura è stato confrontato con gli eventi precedenti, usando i loro centroidi attuali e soglia 0,85.
- Quando il candidato stava in un altro topic, ha deciso la regola `TopicNear` del worker, con veto sugli identificatori in conflitto e precedenze.
- Risultato: 13.324 eventi esaminati, 1.707 con un candidato, 1.704 topic uniti, 1.719 eventi spostati, tutti con motivo `near_merge`. Eventi e membership non sono cambiati.
- Prima dell'operazione il database è stato copiato in `~/.local/share/media-coverage-observatory/backups/near-backfill-20261206T190640Z` (`quick_check` superato). La stessa procedura era stata provata su una copia: 1.711 unioni.
- Il worker è rimasto fermo durante i 17 minuti dell'operazione; un ciclo è stato saltato e gli articoli sono stati recuperati al riavvio.
- I topic uniti sono stati rimessi in coda per le etichette, che già contava circa 15.800 topic in attesa.
- Un campione di 25 unioni contiene alcuni errori del tipo atteso, come le formazioni di partite diverse della stessa squadra.

## 7 dicembre 2026 · Finestra temporale del collegamento `near`

Per frenare la concatenazione dei collegamenti `near` (punto 2 di [PROSSIMI_PASSI.md](PROSSIMI_PASSI.md)) il replay accetta `--near-gap-hours`: il matcher a soglia 0,85 cerca l'evento vicino solo fra quelli attivi nelle ultime N ore, invece delle 96 ore della finestra degli eventi. L'opzione è in `scripts/benchmark_stories.py` e `scripts/live_metrics.py`. Impostazioni live (`var/experiments/live-settings-20261206.json`), benchmark v0364.

**Diagnosi preliminare degli eventi rimasti soli.** Nel replay `near-085-live`, 9.187 eventi annotati restano soli con `insufficient_action_evidence`. Solo per 1.197 un topic corretto era fra i candidati: 771 sviluppi della stessa storia e 426 frammenti dello stesso evento annotato. Collegarli per sola similarità avrebbe precisione fra il 32% (0,80–0,85) e il 67% (≥ 0,90, 60 casi); con un nome raro in comune e similarità ≥ 0,85 il 66%. Una regola per similarità non è quindi utile; la leva resta l'estrattore dei fatti.

**Precisione per collegamento.** Ogni collegamento evento → topic del replay è stato giudicato con il topic annotato dell'articolo di apertura degli eventi: giusto se il topic di destinazione contiene un evento dello stesso topic annotato, compreso lo stesso evento annotato. Sono esclusi i topic senza articoli annotati. La misura è approssimata ma confrontabile fra regole.

| Regola | Articolo → topic BCubed P / R | Pairwise P / R | Mancanti / altre storie / senza riferimento (10 pagine) | Collegamenti giusti / sbagliati | Precisione per collegamento |
|---|---|---|---|---|---|
| `anchor` | 80,6 / 40,6 | 83,3 / 12,1 | 589 / 2 / 15 | 161 / 60 | 73% |
| `near`, 96 h (live) | 73,1 / 54,3 | 70,1 / 24,0 | 524 / 13 / 30 | 796 / 408 | 66% |
| `near`, 72 h | n.d. | 69,7 / 23,9 | 526 / 13 / 28 | 787 / 386 | 67% |
| `near`, 48 h | n.d. | 72,7 / 23,1 | 526 / 11 / 28 | 757 / 344 | 69% |
| `near`, **24 h** | **77,1 / 52,8** | **76,8 / 22,4** | **527 / 6 / 26** | 714 / 250 | **74%** |
| `near`, 12 h | 79,4 / 51,0 | 81,6 / 20,7 | 533 / 8 / 15 | 637 / 160 | 80% |

Articolo → evento non cambia (71,1% / 54,7%). Il giorno di picco corretto resta 7/10 in tutte le varianti. A 24 ore gli articoli di altre storie sulla pagina Manchester United scendono da 9 a 4. A 12 ore la precisione sale ancora, ma il richiamo scende di altri 2 punti e compaiono 4 articoli di altre storie sulla pagina di Las Vegas.

La variante a 24 ore toglie 158 collegamenti sbagliati e 82 giusti, con 3 articoli mancanti in più sulle pagine. Il giudizio dei collegamenti si ripete con `scripts/near_link_precision.py`. Risultati in `var/experiments/near-085-gap{12,24,48,72}` e `var/experiments/live-metrics-v364/scores-near0.85-gap{12,24}.json`.

Il 7 dicembre il worker è stato fermato su indicazione dell'operatore dalle 14:28 alle 14:34 per lanciare i replay in parallelo; il ciclo 950 ha recuperato le ultime tre ore.

**In produzione dal 7 dicembre 2026, 15:00.** Su decisione dell'operatore il commit `08961d9` ha portato nel worker la costante `NEAR_GAP = 24 ore` (`observatory/topic_assignment.py`), usata dal collegamento in `observatory/clustering.py` e da `scripts/backfill_near_links.py`. Non è un campo di `ClusteringSettings`, quindi la versione di clustering non cambia. Un test verifica che un evento inattivo da 30 ore non riceva il collegamento.
- Prima del passaggio il worker è stato fermato fra due cicli. Il database è stato copiato con l'API di backup SQLite in `~/.local/share/media-coverage-observatory/backups/near-24h-20261207T135948Z` (`quick_check` superato), insieme al drop-in precedente del worker.
- La release `main-20261207-near24h` è l'esportazione del commit `08961d9`. Il drop-in `99-zzz-live-main.conf` del solo worker punta a questa release; le tre unità delle dashboard restano su `main-20261206-near`, perché il codice che servono non è cambiato.
- Il cambio non è retroattivo: i topic uniti con la finestra di 96 ore dal 1° al 7 dicembre restano come sono.
- Primo ciclo sulla nuova release (951): 111 articoli acquisiti, clustering in 432 secondi come prima, versione di clustering invariata (`dc14d334ef4351d0decb`). Decisioni sui topic: 5 `near_merge`, 1 `shared_anchor`, 85 `insufficient_action_evidence`.
- Rollback: si ripristina il drop-in salvato nel backup, poi `systemctl --user daemon-reload` e riavvio del worker.

## 7 dicembre 2026 · Ricostruzione dei topic dal 1° dicembre

Dopo il passaggio alla finestra di 24 ore le dashboard mescolavano tre regole: `legacy` fino al 5 dicembre, `near` a 96 ore con il backfill dal 1° dicembre e `near` a 24 ore dal 7 dicembre. Su richiesta dell'operatore il passaggio evento → topic è stato rifatto per gli eventi creati dal 1° dicembre (ora di Roma), con la regola live. Una divisione mirata dei soli collegamenti `near` oltre le 24 ore era stata scartata: su un campione di 30, 16 collegamenti tolti erano giusti.

`scripts/rebuild_topics.py` (`observatory/topic_rebuild.py`):
- ogni evento creato dal taglio (id ≥ 100536) torna in un topic proprio; i topic precedenti perdono gli eventi entrati dopo e ricalcolano date e vettore;
- le decisioni si ripetono in ordine di creazione con `TopicNear._decide`, dopo aver ricalcolato il collegamento `near`: soglia 0,85, evento vicino con articoli pubblicati nelle 24 ore attorno all'apertura;
- i vicini per similarità si leggono da una matrice in memoria, equivalente alla query del worker (c'è un test);
- i topic toccati tornano in coda per le etichette; i titoli presi da articoli non più presenti vengono azzerati;
- controlli prima del commit: chiavi esterne, nessun topic vuoto, ogni evento post-taglio con una decisione, nessun evento pre-taglio spostato.

**Eseguito sul live il 7 dicembre, 17:55–18:15**, a worker fermo, dopo la prova su una copia (stessa durata, circa 20 minuti). Backup: `~/.local/share/media-coverage-observatory/backups/topic-rebuild-20261207T165451Z` (`quick_check` superato).

| Eventi dal 1° dicembre (27.323) | Prima | Dopo |
|---|---|---|
| Topic con più di un evento | 3.661 | 1.705 |
| Topic con almeno 10 eventi | 219 | 60 |
| `near_merge` | 2.118 | 2.434 |
| `shared_anchor` | 52 | 236 |
| `insufficient_action_evidence` | 16.878 | 24.628 |

I collegamenti `near` crescono perché dal 1° al 5 dicembre gli eventi erano stati assegnati con `legacy`, senza decisioni, e perché la ricostruzione vede gli eventi nel loro stato finale. In un campione di 30 `near_merge` della prova sulla copia circa 25 erano giusti; tra gli errori c'erano partite diverse degli Oilers e "migliori film" con "migliori serie TV". I topic più grandi rimasti sono di novembre: "AI trade" (201 eventi, di cui circa 170 di novembre), Nvidia/Jensen Huang (102), Iran (75), APEC (74). Non sono stati toccati e ricevono eventi nuovi solo se la regola lo consente.

Primo ciclo del worker dopo la ricostruzione (run 957, 18:15): 93 articoli, clustering in 802 s invece dei soliti 420–430 s; 85 decisioni `insufficient_action_evidence` e 10 `near_merge`. La coda delle etichette dei topic è di 15.753 voci: finché non vengono rietichettati, i topic ricalcolati mostrano il titolo del primo articolo.

Limiti: ogni evento è deciso una volta con tutti i suoi articoli, senza ripetere le revisioni di 48 ore; i centroidi sono quelli finali. Rollback: fermare il worker, ripristinare il database dal backup e riavviarlo, entro poche ore.

## 9 dicembre 2026 · Termini condivisi e unione giornaliera degli eventi

Riferimento manuale: tutti i 3.593 articoli dell'8 dicembre raggruppati a mano secondo la guida di annotazione, a partire da gruppi candidati per similarità, con una seconda passata sui fatti divisi fra gruppi. 96 pagine escluse (giochi, oroscopi, offerte, pronostici, pagine vuote); restano 3.497 articoli, 351 storie con almeno due articoli, 2.310 coppie. Un solo annotatore: il richiamo può essere ottimista per le storie che i candidati non hanno avvicinato. File in `var/experiments/dec8-shared-terms/` (fuori dal repository).

Replay del matcher articolo → evento sui vettori salvati del 4–8 dicembre con le impostazioni live (`0.879` / `0.95` / 1 termine / 96 h / 14 giorni). Il replay riproduce il live (richiamo a coppie 0,254 contro 0,266).

| Variante del controllo dei termini | Precisione a coppie | Richiamo a coppie |
|---|---|---|
| Live | 0,970 | 0,266 |
| Replay di base | 0,965 | 0,254 |
| a: termini da titolo + descrizione | 0,966 | 0,261 |
| b: unione dei titoli dei membri | 0,966 | 0,256 |
| c: a + b | 0,965 | 0,261 |

Solo il 34% delle coppie vere ha coseno ≥ 0,879 (52% ≥ 0,85, 80% ≥ 0,80): il controllo dei termini non è il limite principale.

Unione degli eventi dello stesso giorno, a valle del replay di base: centroidi degli articoli del giorno, coseno ≥ T e almeno una parola del titolo in comune, unione a catena.

| T | Precisione a coppie | Richiamo a coppie |
|---|---|---|
| nessuna unione | 0,965 | 0,254 |
| 0,89 | 0,972 | 0,535 |
| **0,88** | **0,973** | **0,585** |
| 0,87 | 0,941 | 0,625 |
| 0,86 | 0,875 | 0,675 |
| 0,85 | 0,754 | 0,735 |
| 0,82 | 0,312 | 0,891 |

Termini rari, due termini o un controllo contro le catene aiutano solo sotto 0,86. A 0,88 le tre unioni fra storie diverse sono casi limite (un live blog Woolworths, una seconda analisi Micron, un articolo sui candidati 2028 unito ad AOC); a 0,87 compaiono errori veri (Trump/Iran con Trump/truppe, Megaspeed con la testimonianza Nvidia). Il telescopio Roman passa da 7 a 20 testate, Pink da due eventi di 6 a 17 articoli di 16 testate.

**Correzione dopo il primo controllo sul live (9 dicembre, 11:45).** Il riferimento escludeva live blog e riepiloghi, quindi non vedeva il loro effetto ponte. Sul live, a catena, un "Premier League LIVE" univa il 6 dicembre 19 eventi di partite diverse (Tottenham–Arsenal, Newcastle–Brighton, Newcastle–Manchester United, voci di mercato) e l'8 dicembre un riepilogo di Champions League univa Barcellona–City e United–Lipsia. Regole aggiunte: (1) le coppie si valutano dalla più simile e due gruppi si uniscono solo se i loro centroidi complessivi restano ≥ soglia; (2) un evento fatto solo di titoli da live blog o riepilogo (`live`, `and more`, `matchday`, `round-up`, `as it happened`, `talking points`, `predictions`) non si unisce a nulla. Sul riferimento a 0,88: precisione 0,978, richiamo 0,546 (contro 0,973 / 0,585 a catena); sul live il gruppo più grande del 6 dicembre diventa Tottenham 1-1 Arsenal (7 eventi).

**In produzione dal 9 dicembre** come strato di lettura: `observatory/event_merges.py`, tabella `event_merges`, `OBS_EVENT_DAY_MERGE=0.88` sul worker. A fine ciclo il worker ricalcola da zero le unioni dei giorni toccati; la classifica del giorno conta gli eventi uniti come una storia e la pagina dell'evento mostra anche gli eventi uniti. Eventi, membership, topic ed etichette non cambiano; per tornare indietro basta togliere la variabile (le righe restano ma la dashboard le usa comunque: svuotare la tabella). La funzione di produzione riproduce l'esperimento (0,978 / 0,546 con le regole contro le catene) in meno di un secondo per giorno. Backup prima del deploy: `~/.local/share/media-coverage-observatory/backups/day-merge-20261209T103851Z` (`quick_check` superato), con il drop-in precedente del worker. Release `main-20261209-daymerge2` (worker e dashboard `8012` e `8015`). Limite: tarata sul giorno completo, non ancora misurata ciclo per ciclo.

## 9 dicembre 2026 · Fusione a giorno chiuso degli eventi uniti

Decisione dell'operatore: un evento è la storia del giorno, ed eventi, topic e vista del giorno vanno allineati. Nel live, dal 1° al 9 dicembre, 330 eventi uniti su 802 stavano in un topic diverso da quello dell'evento in cui confluivano. `observatory/event_fusion.py` (spento finché non si imposta `OBS_EVENT_DAY_FUSION_FROM`) fonde a giorno chiuso gli eventi uniti a 0,88: resta l'evento con più articoli, con il suo topic, e riceve tutti gli articoli degli altri. Ogni fusione è registrata in `event_fusions`. `OBS_EVENT_DAY_FUSION_MAX_DAYS` (predefinito 3) blocca le fusioni che porterebbero l'evento oltre quel numero di giorni di calendario: senza limite, sulla copia del live, "Eisenkot" diventava un evento di 17 giorni e un evento sul prezzo del Bitcoin copriva il 25 novembre–8 dicembre.

Misure (replay con fusione a fine giornata: `scripts/live_metrics.py --day-fusion --day-fusion-max-days N`, `scripts/day_fusion_reference.py`):

| Lettura | v0364 articolo → topic, pairwise P / R | v0364 articolo → topic, BCubed P / R | v0364 articolo → evento, pairwise P / R | 8 dicembre, coppie P / R |
|---|---|---|---|---|
| Senza fusione (live) | 76,8 / 22,4 | 77,1 / 52,8 | 69,3 / 34,0 | 0,965 / 0,254 (vista del giorno 0,978 / 0,550) |
| **Fusione, limite 3 giorni** | **80,0 / 30,0** | **77,6 / 55,4** | 51,2 / 52,1 | **0,974 / 0,459** |
| Fusione, limite 7 o 14 giorni, o senza limite | 80,3 / 33,9 | 77,8 / 56,5 | 43,3 / 60,8 | 0,978 / 0,538 |

v0364 copre cinque giorni e lo snapshot dell'8 dicembre il 4–8 dicembre: oltre 7 giorni il limite non agisce. Sulla copia del live (1–8 dicembre) con limite 3: 449 eventi assorbiti, nessun nuovo evento di 5 o più giorni (79 come nel live; 88 con limite 7), unioni rimaste nella vista del giorno da 755 a 337 (in topic diversi da 314 a 161). Controllo a mano di 50 fusioni senza limite: circa 45 giuste, una sbagliata (anteprima settimanale di borsa con il resoconto della giornata), 3–4 al limite. La precisione articolo → evento su v0364 scende perché il riferimento annota eventi a grana fine; a livello di storia (8 dicembre) resta 0,97–0,98. Copie in `var/experiments/day-fusion/` (fuori dal repository). Non attivato nel live.

## 10 dicembre 2026 · Fusione e regole topic sul gold 5–8 dicembre

Riferimento: `var/experiments/gold-2026-12-05--2026-12-08/gold.json` (fuori dal repository), annotato con la nuova definizione: evento = storia del giorno, al massimo 3 giorni di calendario; topic = saga. 12.692 articoli, di cui 11.317 valutati (esclusi 1.285 `escluso` e 90 `multi-storia`). Replay dell'archivio copiato (`source.sqlite3`) dal 28 novembre, con i giorni prima del 5 dicembre come riscaldamento: `scripts/live_metrics.py --archive … --gold-json … --from-day 2026-11-28 --day-merge 0.88`, impostazioni live. Risultati in `var/experiments/gold-1205-1208-metrics/`.

| Variante | Articolo → evento, BCubed P / R | Articolo → evento, pairwise P / R | Articolo → topic, BCubed P / R | Articolo → topic, pairwise P / R |
|---|---|---|---|---|
| Ancore (live fino al 6 dicembre) | 72,4 / 33,3 | 77,3 / 18,3 | 73,8 / 34,3 | 80,1 / 12,4 |
| `near` 96 ore | 72,4 / 33,3 | 77,3 / 18,3 | 64,9 / 49,2 | 74,7 / 29,6 |
| `near` 24 ore (live) | 72,4 / 33,3 | 77,3 / 18,3 | 69,7 / 47,8 | 77,3 / 24,8 |
| + fusione 3 giorni | 73,1 / 41,6 | 77,9 / 29,8 | 70,1 / 49,6 | 78,9 / 27,3 |
| **+ fusione 3 giorni e spostamento di topic** | **73,1 / 41,6** | **77,9 / 29,8** | **69,9 / 51,6** | **78,9 / 32,9** |
| + fusione 7 giorni | 73,1 / 43,6 | 76,8 / 32,5 | 70,2 / 50,4 | 79,8 / 28,5 |
| + fusione senza limite | 72,9 / 45,3 | 74,1 / 42,4 | 70,1 / 51,2 | 80,6 / 32,0 |

La vista del giorno con unione a 0,88 (pairwise per giorno) passa da 94,2 / 47,1 a 93,1 / 50,0 con la fusione a 3 giorni. La fusione senza limite ha il richiamo degli eventi più alto ma la precisione pairwise più bassa; il gold valuta solo quattro giorni, quindi gli eventi lunghi che crea (fino a 17 giorni sulla copia del live) pesano poco qui. Scelta proposta: fusione a 3 giorni con spostamento di topic (`OBS_EVENT_DAY_FUSION_RETOPIC=1`), dopo una regola più severa per mercati e pagine di campionato, dove cadevano 5 errori su 30 spostamenti controllati a mano il 9 dicembre (variante provata su una copia del live: 111 eventi spostati, eventi uniti in topic diversi da 161 a 59). Non attivato nel live.

## 13 dicembre 2026 · Regola più severa, dieci pagine e seconda passata della fusione

Stesso gold e stesso replay della voce del 10 dicembre.

**Regola più severa.** Il replay della variante proposta (fusione a 3 giorni con spostamento di topic) ha scritto ogni decisione con `--dump-fusion`; ognuna è stata giudicata sul gold (fusione giusta se i due eventi hanno lo stesso evento annotato prevalente, spostamento giusto se hanno lo stesso topic annotato prevalente). Fusioni: 179 giuste e 45 sbagliate (precisione 0,80; le altre 525 cadono nei giorni di riscaldamento, non annotati); spostamenti: 86 giusti e 10 sbagliati (0,90). Gli errori non si concentrano su mercati (6 / 2 fusioni, 16 / 4 spostamenti) né sport (59 / 14, 9 / 0), e la precisione non cresce con la somiglianza (0,73 sopra 0,95), quindi alzare la soglia non serve. Tre regole provate come filtri sulle decisioni giudicate: partite diverse nei titoli ("X vs Y"), giri di golf, titoli di dirette o anteprime ("week ahead", "updates & report", "live blog"). Ciascuna blocca al più una fusione sbagliata e altrettante giuste; sugli spostamenti la terza ne bloccherebbe 25 giusti per 4 sbagliati. Nessuna regola adottata. Circa metà delle 31 fusioni sbagliate fra topic annotati diversi sono la stessa notizia divisa in due eventi dal gold (morte di Marlyne Barrett, campionamento di Tianwen-2, consorzio Nvidia/OpenAI in due lingue, sorteggio della FA Cup): la precisione reale è più alta di 0,80.

**Dieci pagine principali.** `scripts/live_metrics.py --pages` valuta, con il codice della dashboard (`dashboard_score`), la pagina che si aprirebbe per ciascuno dei dieci topic annotati più grandi della settimana 2–8 dicembre (566 articoli annotati). Risultati in `var/experiments/gold-1205-1208-pages/`.

| Variante | Articoli trovati | Mancanti | Di altre storie | Estranei non annotati | Picco giusto | Nella lista principale |
|---|---|---|---|---|---|---|
| `near` 24 ore (live) | 198 | 368 | 15 | 39 | 8 / 10 | 3 |
| + fusione 3 giorni | 225 | 341 | 13 | 25 | 10 / 10 | 3 |
| **+ fusione 3 giorni e spostamento di topic** | **257** | **309** | **15** | **125** | **8 / 10** | **4** |
| + fusione senza limite | 258 | 308 | 19 | 132 | 8 / 10 | 4 |

Con lo spostamento di topic la pagina Nvidia/Huang raccoglie 76 articoli dei giorni 2–4 dicembre, fuori dal gold ma nella finestra di sette giorni: sono in gran parte la stessa vicenda (audizione al Congresso, Megaspeed; 32–39 titoli su Huang al giorno in quei giorni) e la pagina diventa la prima della settimana; il suo picco passa al 3 dicembre, che il gold non può confermare. La pagina Eisenkot guadagna 19 articoli e sposta il picco dal 7 al 6 dicembre. Restano le pagine con più articoli mancanti: Abu Dhabi (75 su 86), Huang (54 su 72), Ebola (38 su 58).

**Seconda passata.** `fuse-days --dry-run` dal 1° all'8 dicembre sulle copie già fuse: 53 eventi assorbiti e 95 articoli spostati, contro 703 e 1.515 della prima passata (circa il 7%); con lo spostamento di topic, 12 spostamenti in più. La fusione converge in fretta; le unioni rimaste nascono da centroidi già allargati e non sono state controllate. Si resta a una passata per giorno.

## Mappa delle cartelle del progetto

Inventario di `var/experiments` verificato il 6 dicembre 2026. La tabella delle release è aggiornata all’allineamento del 6 dicembre. I percorsi senza il prefisso `~/` sono relativi alla radice del checkout. I sottolivelli ripetuti sono identificati per famiglia, come i checkpoint, le dipendenze e i profili browser.

### Checkout e struttura comune

| Percorso | Funzione |
| --- | --- |
| `.` | Checkout principale di `main`, sorgente della release comune del 6 dicembre. L’unico worktree collegato rimasto è `coverage-and-markets`. |
| `.git` | Oggetti, riferimenti, cronologia e registrazione dei worktree. |
| `.freebuff` | Identificatore locale del progetto per Freebuff. |
| `.venv` | Ambiente Python del progetto. |
| `.venv-experiments` | Ambiente Python con le dipendenze per benchmark, clustering e prove. |
| `observatory` | Applicazione e worker. `migrations` ospita le migrazioni SQLite, `static` e `templates` le risorse della UI. |
| `experiments` | Codice sperimentale condiviso. `clustering` contiene benchmark e replay. `label_review_static` e `label_review_templates` servono la revisione delle etichette. |
| `quality` | Guide di annotazione, protocolli e rapporti di valutazione. |
| `scripts` | Comandi per benchmark, valutazioni e operazioni ripetibili. |
| `tests` | Test automatici dell’applicazione e degli esperimenti. |
| `var` | Dati locali. `final-quality.sqlite3` era il database condiviso dai servizi del rilascio del 5 dicembre. `pilot-before-quality.sqlite3`, `pilot.sqlite3` e `quality-validation.sqlite3` sono archivi locali di lavoro e valutazione. |
| `var/datasets` | Snapshot, riferimenti annotati e cronologia delle revisioni. |
| `var/experiments` | Worktree sperimentali, risultati, prove di rilascio e anteprime. |

### Cartelle sotto var/experiments

| Nome della cartella | Funzione |
| --- | --- |
| `__pycache__` | Cache Python generata dagli script nella cartella degli esperimenti. |
| `event-reconciliation-worktree` | Worktree rimosso il 6 dicembre 2026, archiviato in `backups/worktrees-20261206T160442Z/event-reconciliation-worktree.tar.gz`. |
| `category-dashboard-check` | Patch e prove della prima dashboard categorie, integrata in `9d7145f`. `serve-mounted.py` conserva l’avvio storico della rotta `/categories/`, ora gestita dal comando `serve`. |
| `category-dashboard-stacked-check` | Patch e verifiche delle barre impilate integrate in `54f8aee`. Contiene anche script e risultati del recupero delle categorie storiche. |
| `category-dashboard-tooltip-check` | Patch e verifiche del tooltip integrato in `703c2ad`, script di rilascio e prove del recupero delle categorie su finestre brevi. |
| `dashboard-integration-check` | Verifiche della dashboard confluita in `c005827`. Contiene la patch, il demo, il test su snapshot congelato, gli script browser e i log dei test. |
| `dashboard-deploy-c005827` | Copia pre-deploy, database di preflight e script di rilascio del commit `c005827`. |
| `dashboard-preview.rxGIutmS` | Prototipi visivi, screenshot e demo. `source`, `revision-2` e `revision-3` conservano le iterazioni. `revision-3/source` serve l’anteprima locale `8890`. `browser-profile`, `rainews-profile` e i profili delle revisioni sono profili di prova. |
| `coverage-and-markets` | Worktree conservato con l’archivio della ricerca. `var/markets` contiene campioni, revisione, demo, patch e figure. L’anteprima è stata eseguita in locale su `8081`. |
| `clustering-v13` | Calibrazioni, confronti di embedding, checkpoint e verifiche del benchmark v13. `ollama-models` e `minilm` contengono risorse dei modelli, `matplotlib` la cache dei grafici e `verification` gli esiti di controllo. |
| `topics-v13-recent-events.He0L72ec` | Replay dell’assegnazione evento–topic sul riferimento v13, con risultati per finestra completa e sottoinsieme corrispondente. |
| `topics-validation-v364.pBbhtUfh` | Replay dell’assegnazione evento–topic sul riferimento finale v0364. Conserva script, risultati e tempi. |
| `labels-v1` | Prima campagna di calibrazione delle etichette con prove a freddo e a caldo, cache dei termini e `pip-cache` per le dipendenze. |
| `labels-v2` | Seconda campagna, campione di revisione indipendente e prove di integrazione. `integration-demo` conserva il demo, `review-runtime` serve la revisione locale su `8878`. |
| `labels-live-1e8078c` | Materiale operativo per mettere le etichette in produzione. Contiene test, script di migrazione, copia pre-migrazione e verifiche live. |
| `possessive-tags-check` | Patch, test e casi osservati della correzione dei tag possessivi `0dc0f46`. |
| `topic-tag-concepts-check` | Archivio della revisione 3 dopo la rimozione del worktree. Contiene patch, risultati sui 60 topic, test, database di riferimento e cache dei termini. |
| `topic-tag-stability-check` | Archivio della revisione 4 integrata in `1316d0a`, con patch, test, database di riferimento e revisione dei tag. |
| `topic-tag-stability-live` | Preflight, copia prima del passaggio, manifest, bootstrap dei tag e controlli di rilascio per dashboard, worker e categorie. |
| `topic-tags-only-live` | Manifest delle due release e patch dei soli tag integrata in `bdca3d4`. Documenta la release dedicata a `8444` prima dell’allineamento a `main`. |
| `topic-label-review-2026-12-02` | Estrazione, build e anteprime del foglio di revisione delle etichette. `outputs` contiene gli export e `node_modules` le dipendenze. |
| `topic-tag-comparison-2026-12-03` | Confronto delle varianti dei tag, vettori dei termini, controlli ed export. `analyst` contiene i materiali della revisione, `outputs` gli export e `node_modules` le dipendenze. |
| `story-prototype` | Worktree rimosso il 6 dicembre 2026, archiviato in `backups/worktrees-20261206T160442Z/story-prototype.tar.gz`. |
| `story-benchmark-v13` | Benchmark delle storie sul riferimento v13. Conserva decisioni, coppie di titoli e punteggi. |
| `story-benchmark-v364` | Replay del benchmark delle storie sul riferimento finale v0364. |
| `story-evidence-v13` | Replay v13 della variante che usa evidenze testuali per il collegamento delle storie. |
| `story-evidence-v13-full-reviewed` | Variante del replay con l’insieme v13 sottoposto a revisione completa. |
| `story-evidence-v364` | Traccia delle decisioni del replay delle evidenze su v0364. |
| `story-evidence-v364-indexed` | Risultati della versione indicizzata del replay delle evidenze v0364. |
| `story-prototype-v364` | Risultati e decisioni del replay del prototipo sul riferimento v0364. |
| `story-retrieval` | Worktree rimosso il 6 dicembre 2026, archiviato in `backups/worktrees-20261206T160442Z/story-retrieval.tar.gz`. |
| `story-retrieval-v13` | Replay del recupero delle storie con riferimento v13. Conserva coorte, sviluppi, decisioni e punteggi. |
| `story-retrieval-v364` | Replay del recupero delle storie sul riferimento v0364. Conserva coorte, sviluppi, decisioni, punteggi e revisione dei collegamenti mancati. |
| `story-verifier` | Worktree rimosso il 6 dicembre 2026, archiviato in `backups/worktrees-20261206T160442Z/story-verifier.tar.gz`. |
| `story-verifier-format-pilot-v13` | Replay pilota v13 per verificare il formato dell’output del verificatore. Conserva decisioni e sviluppi. |
| `story-verifier-models` | Cache dei modelli del verificatore, con manifest e download dei pesi parziali o completi. |
| `story-verifier-pilot-v13` | Replay pilota v13 del verificatore. Conserva decisioni e sviluppi del campione. |
| `story-verifier-v13` | Risultati del replay del verificatore sul riferimento v13, con punteggi, resoconto, sviluppi e decisioni. |
| `story-verifier-v364` | Risultati del replay del verificatore sul riferimento v0364, con punteggi, resoconto, decisioni e controllo del primo checkpoint. |
| `story-verifier-workload-v13` | Replay v13 per misurare il carico della verifica e conservare decisioni, sviluppi e punteggi. |
| `anchor-a2-df10-c75` | Replay della prima variante ad ancore, identificato dalle soglie di frequenza e similarità nel nome. Conserva decisioni e punteggi. |
| `anchor-a2-df25-c75` | Replay della prima variante ad ancore, identificato dalle soglie di frequenza e similarità nel nome. Conserva decisioni e punteggi. |
| `anchor-a2-df25-c80` | Replay della prima variante ad ancore, identificato dalle soglie di frequenza e similarità nel nome. Conserva decisioni e punteggi. |
| `anchorE-df10-c75` | Replay v0364 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `anchorE-df10-c80` | Replay v0364 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `anchorE-df15-c80` | Replay v0364 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `anchorE-df20-c80` | Replay v0364 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `anchorE-df25-c80` | Replay v0364 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `df10-ep` | Replay v0364 con soglia assoluta di rarità e controllo dei conflitti di episodio. |
| `df25-ep` | Replay v0364 con soglia assoluta di rarità e controllo dei conflitti di episodio. |
| `sh0008` | Replay v0364 con soglia proporzionale di rarità. |
| `sh0015` | Replay v0364 con soglia proporzionale di rarità. |
| `sh0015-ep` | Replay v0364 con soglia proporzionale di rarità e controllo dei conflitti di episodio. |
| `story-evidence-live` | Worktree rimosso il 6 dicembre 2026, archiviato in `backups/worktrees-20261206T160442Z/story-evidence-live.tar.gz`. |
| `story-evidence-live-check` | Verifiche prima e dopo il passaggio all’evidenza stretta, con copia del database di preflight. |
| `story-five-day-code` | Worktree rimosso il 6 dicembre 2026, archiviato in `backups/worktrees-20261206T160442Z/story-five-day-code.tar.gz`. |
| `story-five-day-live` | Replay e applicazione del piano di riassegnazione evento–topic su cinque giorni. Conserva script, piano e copie di verifica. |
| `story-pair-diagnosis` | Diagnosi del verificatore su coppie di sviluppi, con confronto dei prompt, campioni di controllo e risultati. |
| `story-port-v364-baseline` | Replay v0364 usato come riferimento per verificare il porting, con decisioni, punteggi e coppie di titoli. |
| `v13-anchorE-df10-c80` | Replay v13 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `v13-anchorE-df25-c80` | Replay v13 della regola ad ancore con soglia assoluta. Il nome indica i parametri, mentre decisioni e punteggi sono nei risultati. |
| `v13-df25-ep` | Replay v13 con soglia assoluta di rarità e controllo dei conflitti di episodio. |
| `v13-sh0008` | Replay v13 con soglia proporzionale di rarità. |
| `v13-sh0015` | Replay v13 con soglia proporzionale di rarità. |
| `v13-sh0015-ep` | Replay v13 con soglia proporzionale di rarità e controllo dei conflitti di episodio. |

### Dataset sotto var/datasets

| Nome del dataset | Funzione |
| --- | --- |
| `articles-benchmark-2026-11-19` | Corpus congelato del benchmark del 19 novembre. `clustering-reference` è il riferimento corrente di quel corpus. `clustering-reference-v3` fino a `clustering-reference-v12` sono le 10 copie numerate. |
| `topics-validation-2026-11-22--26` | Corpus annotato del 22–26 novembre per convalidare l’assegnazione evento–topic. `clustering-reference` è il riferimento finale v0364 e `clustering-reference-v*` conserva 363 snapshot precedenti. `checkpoints` contiene i lotti e gli stati verificati, `continuation` i rapporti di ripresa e chiusura. |

### Release e copie operative sul server

`~/.local/share/media-coverage-observatory/releases` contiene le copie di codice usate da systemd. Il rilascio del 5 dicembre ha allineato le quattro unità a `5f04133-main`, indicata qui sotto con il nome esteso. I drop-in `99-main-release.conf` di quel rilascio si trovavano sotto `~/.config/systemd/user`.

| Nome della release | Funzione |
| --- | --- |
| `0dc0f46-categories-94950b07dca5` | Snapshot iniziale della dashboard categorie. |
| `0dc0f46-categories-stacked-44efe6177004` | Variante a barre impilate, puntata dalla configurazione storica di registrazione delle categorie del worker. |
| `0dc0f46-categories-stacked-97791378f9cb` | Secondo snapshot della variante a barre impilate. |
| `0dc0f46-categories-tooltip-75d751e10759` | Variante categorie con tooltip dei segmenti. |
| `0dc0f46-categories-daily-events-h25s87Zf` | Variante categorie con andamento giornaliero degli eventi. |
| `0dc0f46-topic-tags-categories-nxcxayom` | Release categorie con tag stabilizzati, precedente alla variante con soli tag. |
| `0dc0f46-topic-tags-main-99bn1fbj` | Release precedente della dashboard principale su `8012`. |
| `0dc0f46-topic-tags-mount-1kmqxp43` | Release precedente della dashboard montata su `/categories/`, porta `8014`. |
| `0dc0f46-topic-tags-worker-v936i28q` | Release precedente del worker, base del deploy dedup. |
| `0dc0f46-v2-topic-tags-only-mxms28d7` | Release precedente della dashboard categorie su `8013`, esposta via Tailscale su `8444`. |
| `0dc0f462adf9e2c01f3123e11538a54721b0495c` | Snapshot del commit della correzione dei tag possessivi. |
| `47c4520-topic-tags-worker-5eb3c74x` | Release precedente del worker, con deduplicazione e registrazione delle categorie. |
| `490f425ac4375d697ee42fc4f1d7e17302aadc33` | Snapshot della base di rilascio degli esperimenti di clustering ed etichette. |
| `490f425ac4375d697ee42fc4f1d7e17302aadc33-labels-1e8078c` | Release delle etichette. Al 5 dicembre il suo `.venv` era in uso sulla dashboard principale e sul worker. |
| `5f041336384455a767afd13a463d3ad6ef7d66f4-main` | Snapshot di `main` usato il 5 dicembre sulla dashboard principale, sulla dashboard montata, su `8444` e sul worker. |
| `21478edb10b139a9071f19be11086061e6d85d91-story-evidence` | Worker con evidenza stretta (`OBS_TOPIC_ASSIGNMENT=evidence`), in uso fino al 6 dicembre. |
| `3dd9b00526598e75d9cec6bef8fb4a753979ae7f-anchor-rule` | Worker con regola ad ancore, in uso il 6 dicembre fino all’allineamento. |
| `main-20261206` | Snapshot di `main` usato il 6 dicembre fino al passaggio alla regola `near`. |
| `main-20261206-near` | Snapshot di `main` con la regola `near` a 96 ore. Dal 7 dicembre è usato dalle tre unità delle dashboard; il worker lo ha usato fino alle 15:00 del 7 dicembre. |
| `main-20261207-near24h` | Snapshot del commit `08961d9`, in uso sul worker dal 7 dicembre con la regola `near` limitata a 24 ore (drop-in `99-zzz-live-main.conf`). |
| `main-20261209-daymerge` | Snapshot del commit `aba1a31` (prima versione dell'unione giornaliera, a catena): usato dal worker il 9 dicembre dalle 11:40 alle 11:50. |
| `main-20261209-daymerge2` | Snapshot del commit `b92a8af`, in uso dal 9 dicembre su worker (`OBS_EVENT_DAY_MERGE=0.88`), dashboard principale `8012` e dashboard in sola lettura `8015` (Tailscale `8443`), tutte con drop-in `99-zzz-live-main.conf`. Porta in produzione anche il nuovo design della dashboard. La `8015` prima girava dal checkout. |
| `c005827f60d5cdb502b01aa1a91f8a8c15936741` | Snapshot del rinnovo della dashboard del 2 dicembre. |
| `fc6195b458f83794c2729f52845f83d056533fab` | Snapshot del passaggio al Benchmark A per le nuove assegnazioni ai topic. |

| Percorso operativo | Funzione |
| --- | --- |
| `~/.local/share/media-coverage-observatory/backups` | Backup locali predisposti in occasione dei deploy. |
| `~/.local/share/media-coverage-observatory/backups/pre-dedup-47c4520-t3mzkhg4` | Copia verificata del database prima di introdurre gli alias di deduplicazione. |
| `~/.local/share/media-coverage-observatory/backups/anchor-rule-20261206T151305Z` | Copia del database e drop-in del worker prima della regola ad ancore. |
| `~/.local/share/media-coverage-observatory/backups/near-rule-20261206T180236Z` | Copia del database e drop-in del worker prima della regola `near`. |
| `~/.local/share/media-coverage-observatory/backups/near-backfill-20261206T190640Z` | Copia del database prima dell'applicazione retroattiva della regola `near`. |
| `~/.local/share/media-coverage-observatory/backups/near-24h-20261207T135948Z` | Copia del database e drop-in del worker prima della finestra di 24 ore per `near`. |
| `~/.local/share/media-coverage-observatory/backups/topic-rebuild-20261207T165451Z` | Copia del database prima della ricostruzione dei topic dal 1° dicembre. |
| `~/.local/share/media-coverage-observatory/backups/day-merge-20261209T103851Z` | Copia del database e drop-in del worker e della dashboard `8012` prima dell'unione giornaliera degli eventi. |
| `~/.local/share/media-coverage-observatory/backups/worktrees-20261206T160442Z` | Archivi, diff e stato dei sei worktree rimossi il 6 dicembre. |
| `~/.local/share/media-coverage-observatory/rollouts` | Archivio locale delle prove di applicazione della configurazione. |
| `~/.local/share/media-coverage-observatory/rollouts/event-threshold-0879-20261203` | Backup e copie per verificare la soglia evento `0.879`, inclusi test di avvio e confronti parziali. |

`__pycache__`, `node_modules`, le cache delle dipendenze e le sottocartelle interne dei profili browser sono materiali generati. Le righe delle cartelle che li contengono indicano a quale prova appartengono.

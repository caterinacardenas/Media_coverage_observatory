# Prossimi passi: raggruppamento eventi → topic

Nota di ripresa scritta il 6 dicembre 2026, per continuare il lavoro in un'altra sessione.

## Situazione al 6 dicembre 2026

- **In live** tutte e quattro le unità systemd usano la release `~/.local/share/media-coverage-observatory/releases/main-20261206-near`, che corrisponde a `main`. Il commit è nel suo `RELEASE_COMMIT` e il drop-in è `99-zzz-live-main.conf`.
- **Worker:** `OBS_TOPIC_ASSIGNMENT=near`, con soglia evento `0.879` e override `0.95`. Il collegamento `near` usa `NEAR_THRESHOLD = 0.85` e `NEAR_OVERRIDE = 0.90` in `observatory/topic_assignment.py`.
- **Backup** del database prima del passaggio a `near`: `~/.local/share/media-coverage-observatory/backups/near-rule-20261206T180236Z` (copia con l'API di backup SQLite, controllo `quick_check` superato, più il drop-in precedente del worker).
- **Applicazione retroattiva:** il collegamento `near` è stato applicato anche agli eventi dal 1° al 6 dicembre con `scripts/backfill_near_links.py`: 1.704 topic uniti. Copia del database precedente: `~/.local/share/media-coverage-observatory/backups/near-backfill-20261206T190640Z`. Lo script si può rilanciare: salta gli eventi che hanno già un collegamento. Va eseguito a worker fermo, perché impiega circa 17 minuti sotto lock di scrittura; con `--dry-run` annulla tutto alla fine.
- **Rollback a `anchor`:** nel drop-in del worker si imposta `OBS_TOPIC_ASSIGNMENT=anchor`, poi si esegue `systemctl --user daemon-reload` e si riavvia il worker. Le assegnazioni già fatte restano. La tabella `story_near_links` è innocua per le altre regole.
- **Misure correnti** in [LIVE_METRICS_V0364.md](LIVE_METRICS_V0364.md):

| Misura | Valore |
|---|---|
| Articolo → evento, BCubed | 71,1% / 54,7% |
| Articolo → topic, BCubed | 73,1% / 54,3% |
| Articolo → topic, pairwise | 70,1% / 24,0% |
| Dieci pagine principali | 524 mancanti, 13 di altre storie, picco 7/10, sviluppo del picco 6/10 |

## Come riprendere

1. Eseguire `git pull --ff-only origin main` e verificare che la working tree sia pulita (AGENTS.md).
2. **Impostazioni live nei replay.** Il valore predefinito del codice è `0.835` / `0.90`, mentre il live usa `0.879` / `0.95`. Passare sempre le impostazioni live con `--settings var/experiments/live-settings-20261206.json` a `scripts/benchmark_stories.py`, oppure le variabili `OBS_EVENT_*` a `scripts/live_metrics.py`. I replay precedenti al 6 dicembre usavano `0.835` e non descrivono il live.
3. **Comandi.** Sono nella sezione "Riproduzione" di `LIVE_METRICS_V0364.md`. Dataset: `var/datasets/topics-validation-2026-11-22--26`. Embedding: `var/experiments/labels-live-1e8078c/before-live-migration.sqlite3`.
4. **Due misure da guardare sempre insieme:**
   - BCubed e pairwise da `scripts/live_metrics.py`;
   - le dieci pagine principali da `scripts/benchmark_stories.py --rule near`. Lo script `pages` del 6 dicembre leggeva l'ultimo snapshot di `scores.json` e sommava `missing_articles`, `unrelated_articles` ecc. su `dashboard`.
5. **Criterio usato finora:**
   - meno articoli mancanti sulle dieci pagine;
   - articoli confermati di altre storie entro circa 10;
   - precisione BCubed articolo → evento invariata.

   La regola `near` è stata messa in live su decisione dell'operatore con 13 articoli di altre storie, poco sopra il limite.

6. **Non lanciare replay mentre il worker elabora.** Il 6 dicembre due cicli del worker (18:09 e 18:39) sono falliti con "Ollama is unavailable" mentre giravano replay in parallelo sulla stessa macchina. Gli articoli sono stati ripresi al ciclo successivo. Conviene lanciare i replay subito dopo la fine di un ciclo: i cicli partono ogni 30 minuti e il clustering dura circa 6–7 minuti.

## Direzioni, in ordine di priorità

1. **Controllare `near` in live.**
   - Dopo qualche giorno, estrarre a campione circa 30 decisioni con `SELECT * FROM story_topic_decisions WHERE reason = 'near_merge'` e giudicare se i due eventi appartengono alla stessa storia.
   - Confrontare la quantità con `shared_anchor` e `shared_identifier`.
   - Se gli errori superano circa uno su cinque, tornare ad `anchor` o applicare il punto 2.
2. **Frenare la concatenazione dei collegamenti `near`.** I 9 articoli estranei sulla pagina Manchester United sono altre partite della squadra. Idee da provare una alla volta in replay, misurando entrambe le metriche:
   - ~~collegare solo se l'evento vicino è stato attivo di recente~~ **provato il 7 dicembre** (`--near-gap-hours`, vedi `REGISTRO_ESPERIMENTI.md`): a 24 ore gli articoli di altre storie sulle pagine passano da 13 a 6 e la precisione per collegamento dal 66% al 74%, con 3 articoli mancanti in più. È la candidata per il live, da portare nel worker se l'operatore lo approva;
   - collegare solo all'evento più recente del topic, oppure solo se il topic non supera una certa dimensione;
   - bloccare il collegamento con il conflitto di episodio (punteggi o avversari diversi), già scritto in `experiments/clustering/story_anchors.py` (`episode_conflict`). Da solo non aveva effetto sulle ancore, ma qui potrebbe;
   - richiedere, oltre alla quasi-fusione, almeno un nome raro condiviso.
3. **Titoli delle pagine dei topic.** Con più sviluppi per topic, il titolo viene a volte da uno sviluppo marginale: la pagina COP31 prende il titolo di un articolo su un'indagine sismica, altre pagine mostrano solo un nome. Valutare un titolo scelto dall'evento con più articoli o più centrale. Codice: `experiments/clustering/story_titles.py` per il replay e le etichette dei topic nel worker.
4. **Frammentazione degli eventi.** Il richiamo articolo → evento è 54,7% BCubed e 34% pairwise. L'esperimento di riconciliazione degli eventi (archiviato in `backups/worktrees-20261206T160442Z/event-reconciliation-worktree.tar.gz`, risultati `var/experiments/event-reconciliation-*.json`) aveva aggiunto coppie corrette senza errori, con un beneficio limitato. Si può riprendere misurandolo con le nuove metriche.
5. **Contaminazione da eventi singoli.** La precisione articolo → evento è 91,8% per gli articoli che hanno compagni, ma 71,1% complessiva. Il matcher attacca a eventi vicini articoli che nell'annotazione sono unici. Analizzare un campione di questi casi.
6. **Un secondo periodo annotato.** Tutte le scelte sono state calibrate su v0364 (22–26 novembre), con un controllo su v13. Annotare un nuovo periodo, seguendo `quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md`, ridurrebbe il rischio di adattarsi troppo a quei giorni.
7. **Partenza a freddo del replay.** Il replay costruisce da zero il lessico dei nomi e le frequenze delle ancore, mentre il live le ha già. Un replay "riscaldato" con alcune settimane di storico renderebbe le misure delle ancore più fedeli. L'operatore aveva rinunciato il 6 dicembre per il costo.

## File in sospeso

- `quality/GNEWS_DAILY_OUTLET_COUNTS_2026-11-28_TO_2026-12-01.md` è non tracciato e non c'entra con questo lavoro. Va deciso se aggiungerlo al repository.
- Il worktree `var/experiments/coverage-and-markets` è conservato su indicazione dell'operatore.

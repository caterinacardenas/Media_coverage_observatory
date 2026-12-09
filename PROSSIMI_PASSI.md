# Prossimi passi: raggruppamento eventi → topic

Nota di ripresa scritta il 6 dicembre 2026 e aggiornata il 7 dicembre, per continuare il lavoro in un'altra sessione.

## Situazione al 7 dicembre 2026

- **In live** il worker usa dal 7 dicembre (15:00) la release `~/.local/share/media-coverage-observatory/releases/main-20261207-near24h` (commit `08961d9`). Le tre unità delle dashboard restano su `main-20261206-near`: il codice che servono non è cambiato. Il commit è nel `RELEASE_COMMIT` di ogni release e il drop-in di ogni unità è `99-zzz-live-main.conf`.
- **Worker:** `OBS_TOPIC_ASSIGNMENT=near`, con soglia evento `0.879` e override `0.95`. Il collegamento `near` usa `NEAR_THRESHOLD = 0.85`, `NEAR_OVERRIDE = 0.90` e, dal 7 dicembre, `NEAR_GAP = 24 ore` in `observatory/topic_assignment.py`: l'evento vicino deve essere stato attivo nelle ultime 24 ore, non nelle 96 della finestra degli eventi.
- **Backup** del database prima del passaggio a `near`: `~/.local/share/media-coverage-observatory/backups/near-rule-20261206T180236Z`. Prima della finestra di 24 ore: `backups/near-24h-20261207T135948Z`. Prima della ricostruzione dei topic: `backups/topic-rebuild-20261207T165451Z`. Sono copie con l'API di backup SQLite, con `quick_check` superato; le prime due contengono anche il drop-in precedente del worker.
- **Applicazione retroattiva:** il collegamento `near` è stato applicato anche agli eventi dal 1° al 6 dicembre con `scripts/backfill_near_links.py`: 1.704 topic uniti. Copia del database precedente: `~/.local/share/media-coverage-observatory/backups/near-backfill-20261206T190640Z`. Lo script si può rilanciare: salta gli eventi che hanno già un collegamento. Va eseguito a worker fermo, perché impiega circa 17 minuti sotto lock di scrittura; con `--dry-run` annulla tutto alla fine.
- **Rollback alla finestra di 96 ore:** si ripristina il drop-in salvato in `backups/near-24h-20261207T135948Z/99-zzz-live-main.conf`, che punta a `main-20261206-near`, poi `systemctl --user daemon-reload` e riavvio del worker.
- **Rollback a `anchor`:** nel drop-in del worker si imposta `OBS_TOPIC_ASSIGNMENT=anchor`, poi si esegue `systemctl --user daemon-reload` e si riavvia il worker. Le assegnazioni già fatte restano. La tabella `story_near_links` è innocua per le altre regole.
- **Topic ricostruiti dal 1° dicembre (7 dicembre, 17:55–18:15).** `scripts/rebuild_topics.py` ha rifatto il passaggio evento → topic per i 27.323 eventi creati dal 1° dicembre, con la regola live (`near` a 24 ore, ancore, identificatori). Articoli ed eventi non sono cambiati. Dal 1° dicembre le dashboard riflettono quindi solo la regola attuale. I topic creati a novembre (regola `legacy`) sono rimasti com'erano e possono ancora ricevere eventi nuovi, se la regola lo consente: per esempio "AI trade", con 201 eventi, di cui circa 170 di novembre. I topic ricalcolati mostrano il titolo del primo articolo finché l'etichettatore non li rielabora. Dettagli nel registro.
- **Rollback della ricostruzione:** fermare il worker, ripristinare `var/final-quality.sqlite3` da `backups/topic-rebuild-20261207T165451Z` e riavviarlo. Va fatto entro poche ore: gli articoli acquisiti dopo il backup si recuperano automaticamente solo per le ultime 3 ore.
- **Misure correnti** in [LIVE_METRICS_V0364.md](LIVE_METRICS_V0364.md):

| Misura | Valore |
|---|---|
| Articolo → evento, BCubed | 71,1% / 54,7% |
| Articolo → topic, BCubed | 77,1% / 52,8% (con 96 ore: 73,1% / 54,3%) |
| Articolo → topic, pairwise | 76,8% / 22,4% (con 96 ore: 70,1% / 24,0%) |
| Dieci pagine principali | 527 mancanti, 6 di altre storie, picco 7/10 (con 96 ore: 524 mancanti, 13 di altre storie) |
| Precisione per collegamento evento → topic | 74% (con 96 ore: 66%; `anchor`: 73%) |

## Come riprendere

1. Eseguire `git pull --ff-only origin main` e verificare che la working tree sia pulita (AGENTS.md).
2. **Impostazioni live nei replay.** Il valore predefinito del codice è `0.835` / `0.90`, mentre il live usa `0.879` / `0.95`. Passare sempre le impostazioni live con `--settings var/experiments/live-settings-20261206.json` a `scripts/benchmark_stories.py`, oppure le variabili `OBS_EVENT_*` a `scripts/live_metrics.py`. I replay precedenti al 6 dicembre usavano `0.835` e non descrivono il live. Dal 7 dicembre aggiungere anche `--near-gap-hours 24` a entrambi gli script: senza, il replay usa la finestra di 96 ore precedente.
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
   - Le decisioni degli eventi dal 1° dicembre sono state tutte rifatte con la regola a 24 ore il 7 dicembre: si può campionare da lì. Un campione di 30 `near_merge` della prova sulla copia aveva circa 25 collegamenti giusti.
2. **Frenare la concatenazione dei collegamenti `near`.** Con la finestra di 96 ore 9 articoli estranei erano sulla pagina Manchester United, altre partite della squadra; con 24 ore sono 4. La finestra di attività di 24 ore è in live dal 7 dicembre (`NEAR_GAP`; nel replay `--near-gap-hours`; 12 ore era più precisa ma perdeva richiamo). Restano da provare, una alla volta in replay, misurando le metriche complessive, le pagine e la precisione per collegamento (`scripts/near_link_precision.py` sul `decisions.jsonl` del replay):
   - collegare solo all'evento più recente del topic, oppure solo se il topic non supera una certa dimensione;
   - bloccare il collegamento con il conflitto di episodio (punteggi o avversari diversi), già scritto in `experiments/clustering/story_anchors.py` (`episode_conflict`). Controllato il 9 dicembre: esiste solo nel replay (`--anchor-episodes`) e solo per i collegamenti ad ancore, dove non aveva effetto misurabile (`quality/06`). Non è nel worker e non si applica ai collegamenti `near`: `NearTopics._anchor_support` li accetta prima del controllo. Va quindi ancora provato su `near`;
   - richiedere, oltre alla quasi-fusione, almeno un nome raro condiviso.
3. **Titoli delle pagine dei topic.** Con più sviluppi per topic, il titolo viene a volte da uno sviluppo marginale: la pagina COP31 prende il titolo di un articolo su un'indagine sismica, altre pagine mostrano solo un nome. Valutare un titolo scelto dall'evento con più articoli o più centrale. Codice: `experiments/clustering/story_titles.py` per il replay e le etichette dei topic nel worker. In parte aggirato dall'8 dicembre (`dfb2db0`): la dashboard mostra i tag del topic come nome breve e il titolo completo solo al passaggio del mouse; il titolo resta però quello scelto oggi.
4. **Frammentazione degli eventi.** Il richiamo articolo → evento è 54,7% BCubed e 34% pairwise. L'esperimento di riconciliazione degli eventi (archiviato in `backups/worktrees-20261206T160442Z/event-reconciliation-worktree.tar.gz`, risultati `var/experiments/event-reconciliation-*.json`) aveva aggiunto coppie corrette senza errori, con un beneficio limitato. Si può riprendere misurandolo con le nuove metriche. In parte affrontato dal 9 dicembre con l'unione giornaliera (punto 11): sulla vista del giorno di v0364 il richiamo pairwise quasi raddoppia (38,7 → 65,4; BCubed 56,6 → 69,4), con precisione pairwise da 82,8 a 60,0. L'unione però sta solo nella tabella `event_merges`, letta dalla classifica del giorno e dalla pagina dell'evento: eventi, membership e topic non cambiano, quindi non ne beneficiano il passaggio evento → topic, le pagine dei topic e gli eventi che durano più giorni.
5. **Contaminazione da eventi singoli.** La precisione articolo → evento è 91,8% per gli articoli che hanno compagni, ma 71,1% complessiva. Il matcher attacca a eventi vicini articoli che nell'annotazione sono unici. Analizzare un campione di questi casi.
6. **Un secondo periodo annotato.** Tutte le scelte sono state calibrate su v0364 (22–26 novembre), con un controllo su v13. Annotare un nuovo periodo, seguendo `quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md`, ridurrebbe il rischio di adattarsi troppo a quei giorni.
7. **Partenza a freddo del replay.** Il replay costruisce da zero il lessico dei nomi e le frequenze delle ancore, mentre il live le ha già. Un replay "riscaldato" con alcune settimane di storico renderebbe le misure delle ancore più fedeli. L'operatore aveva rinunciato il 6 dicembre per il costo.
8. **Eventi rimasti soli (`insufficient_action_evidence`).** Analizzati il 7 dicembre sul replay v0364 (voce del registro): solo il 13% ha un topic corretto fra i candidati, e collegarli per sola similarità avrebbe precisione fra il 32% e il 67%. Non conviene una regola per similarità; la leva è l'estrattore dei fatti (`observatory/story_evidence.py`), che nella revisione di 30 collegamenti mancati aveva perso un riferimento specifico in 19 casi.

9. **Aggiornare il titolo dell'evento con l'articolo recente più centrale.** Oggi il titolo dell'evento resta quello del primo articolo, anche quando la notizia è andata avanti. L'8 dicembre la dashboard mostrava "NASA will reveal the Roman Space Telescope's first images on Dec. 7" (evento nato il 1° dicembre per l'annuncio) quando le immagini erano già uscite, e "Far-right AfD on verge of governing first German state as vote for premier looms" quando l'AfD era già stata eletta. Idea: a ogni ciclo scegliere come titolo l'articolo delle ultime 24–48 ore più vicino al centroide dell'evento, con un minimo di stabilità (cambiarlo solo se il nuovo candidato è chiaramente più centrale) per evitare che il titolo salti a ogni ciclo. Va coordinato con l'etichettatore (`observatory/labels.py`, `label_worker.py`) e con il punto 3 sui titoli dei topic.
10. **Da verificare: parole condivise prese anche dalla descrizione e da tutti i titoli dell'evento.** L'embedding usa già titolo + descrizione (`observatory/clustering.py`, `_vectors`; l'8 dicembre il 96% degli articoli aveva una descrizione, in media 226 caratteri). Il controllo delle parole condivise in `_rank_matches`, invece, confronta solo il **titolo** dell'articolo con l'**etichetta** dell'evento, cioè il titolo del primo articolo. Sotto l'override `0.95`, un articolo con un titolo riformulato non entra nell'evento anche se è semanticamente vicino. Ipotesi: è una causa della frammentazione delle notizie molto coperte. L'8 dicembre la notizia Nvidia / Jensen Huang (14 testate) era divisa in 14 eventi, il telescopio Roman (16 testate) in 8.
   - Varianti da provare in replay, una alla volta: (a) termini dell'articolo da titolo + descrizione; (b) termini dell'evento come unione dei titoli di tutti i membri, non solo del primo; (c) entrambe.
   - Non serve ricalcolare gli embedding: cambia solo il controllo dei termini.
   - Misure: richiamo e precisione BCubed articolo → evento con `scripts/live_metrics.py` (impostazioni live), più le dieci pagine principali. Accettabile solo se la precisione articolo → evento resta invariata.
   - Rischio: le descrizioni contengono parole generiche e formule ripetute dalle testate ("read more", nomi di sezioni, date), che possono far passare il controllo a coppie sbagliate. Se succede, contare solo i termini rari nel giorno o i nomi propri.

11. **Unione giornaliera degli eventi (`OBS_EVENT_DAY_MERGE=0.88`), in produzione dal 9 dicembre.** Esito del punto 10 e dell'unione per giorno nella voce del 9 dicembre del registro. Le varianti dei termini (a, b, c) aggiungono al massimo 0,7 punti di richiamo a coppie: solo il 34% delle coppie vere raggiunge la soglia 0,879, quindi il controllo dei termini non è il collo di bottiglia. L'unione degli eventi dello stesso giorno a 0,88, con le regole contro le catene e senza live blog come ponte, porta il richiamo a coppie da 0,25 a 0,55 con precisione 0,98; a 0,85 a catena la precisione scende a 0,75. Da fare:
   - misurare la qualità durante il giorno (replay ciclo per ciclo): la taratura è sul giorno completo;
   - confermare la soglia su un secondo giorno annotato;
   - controllare a campione le unioni live dei prossimi giorni, soprattutto sport e mercati.

12. **Allineare eventi, topic e vista del giorno: l'evento diventa la storia del giorno.** Decisione dell'operatore del 9 dicembre. Oggi l'unione giornaliera (punto 11) sta solo in `event_merges`: la classifica del giorno conta come una storia eventi che restano distinti nel database e che nel 41% dei casi (330 su 802, live dal 1° al 9 dicembre) stanno in un topic diverso da quello dell'evento in cui confluiscono. Piano (soluzioni "3 + 4"):
   - a giorno chiuso (per esempio la notte), fondere davvero gli eventi uniti: gli articoli passano all'evento rappresentativo, che resta in un solo topic (quello dell'evento più grande o con più storia);
   - registrare ogni fusione e ogni spostamento di topic in una tabella, per poterli annullare, e rimettere in coda le etichette degli eventi e dei topic toccati;
   - il giorno in corso continua a usare `event_merges` fino alla chiusura;
   - casi da controllare prima: topic che restano vuoti, topic grandi che ne assorbono altri (mercati: Nvidia/Huang con i listini il 24 novembre), eventi che durano più giorni;
   - prima del live, replay su v0364 e sul riferimento dell'8 dicembre. Con l'evento come storia del giorno, il riferimento per gli eventi va letto a livello di storia: v0364 annota eventi a grana fine e penalizza le fusioni giuste (il 60% di precisione pairwise della vista del giorno diventerebbe quello degli eventi; 86% contando come giuste le coppie dello stesso topic annotato). Misurare anche le dieci pagine principali e la precisione evento → topic;
   - backup del database e autorizzazione dell'operatore prima di applicarlo al live e prima di un eventuale ricalcolo dei giorni passati.
   - **Stato al 9 dicembre:** prima versione in `main`, spenta (`observatory/event_fusion.py`, `OBS_EVENT_DAY_FUSION_FROM`, comando `fuse-days`). Prova su una copia del live (`var/experiments/day-fusion/copy-20261209.sqlite3`), 1–8 dicembre: 703 eventi assorbiti in 455 storie, 1.515 articoli spostati, 152 topic rimasti vuoti; eventi uniti in topic diversi da 314 a 81, ma restano 104 unioni nuove nei giorni vicini. Buone le storie grandi (AIDS, Huang, Roman, Eisenkot), troppo larghe quelle di mercato e crypto. Prossimi passi: replay con fusione a fine giornata su v0364 e sul riferimento dell'8 dicembre, regola più severa per i mercati, controllo a mano di circa 50 fusioni, decidere se ripetere la fusione fino a stabilità. Non attivare nel live prima di questi passi.
   Alternative scartate: mostrare solo nella dashboard gli eventi uniti di altri topic (non risolve), usare l'unione solo come collegamento verso i topic per gli eventi nuovi (non sistema gli eventi già assegnati), consolidare i topic senza fondere gli eventi (allinea classifica e topic ma lascia gli eventi frammentati).

## File in sospeso

- Il worktree `var/experiments/coverage-and-markets` è conservato su indicazione dell'operatore.

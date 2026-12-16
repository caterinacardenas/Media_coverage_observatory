# Media Coverage Observatory

**What is the world talking about today?** The observatory collects English-language headlines from the [GNews API](https://gnews.io) every 30 minutes, groups them automatically into *events* (the stories of the day) and multi-day *topics* with a small local embedding model (`snowflake-arctic-embed:33m` via Ollama), and shows how many articles and how many distinct outlets covered each of them, for today and for any past day. It measures coverage in the observed corpus, not the importance or truthfulness of a story.

Group 12 project for the Web and Data Science course at Politecnico di Milano, by Nicola Rota and Morena Caterina Cardenas Estrada (December 2026).

## Report and presentation

- **Technical report**: [`report/deliverables/team12_technical_report.pdf`](report/deliverables/team12_technical_report.pdf). The LaTeX source is in [`report/latex/`](report/latex/); the figures come from [`report/REPORT_FIGURES.md`](report/REPORT_FIGURES.md) and are recomputed from the archive by [`report/compute_figures.py`](report/compute_figures.py).
- **AI use and error analysis**: [`report/deliverables/team12_AI_use_error_analysis.pdf`](report/deliverables/team12_AI_use_error_analysis.pdf).
- **Slides**: [`report/deliverables/team12_presentation_slides.pdf`](report/deliverables/team12_presentation_slides.pdf).
- **Live site**: <https://serverino-dell.tail828380.ts.net:10000/>, served from the project's own server, so it may be offline.

## Quick start with demo data

You need Python 3.10 or later. The demo builds a SQLite archive of invented articles, so it needs neither a GNews key nor Ollama.

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt      # Windows: .venv\Scripts\python.exe
.venv/bin/python -m observatory --database var/demo.sqlite3 demo
.venv/bin/python -m observatory --database var/demo.sqlite3 serve
```

Then open <http://127.0.0.1:8000>. Run the tests with `python -m unittest discover -s tests -v`.

## Repository layout

| Path | Content |
| --- | --- |
| `observatory/` | The application: GNews acquisition, archive (SQLite), embeddings and clustering into events and topics, Flask dashboard, and the optional coverage-and-markets study (`observatory/markets/`). |
| `experiments/`, `scripts/` | Clustering, labelling and topic-rule benchmarks and replays. |
| `quality/` | Manual annotation guide, benchmark and evaluation reports. |
| `report/` | Technical report (LaTeX), figures and their computation, slides. |
| `tests/` | Unit tests. |

## License

The code is released under the [MIT License](LICENSE). The bundled D3 and Observable Plot libraries in `observatory/static/vendor/` keep their own licenses. News headlines shown by the site belong to their publishers.

The documentation below, for development and server operation, is in Italian.

---

## Panoramica (italiano)

Il sito mostra quanti articoli e quante testate del corpus osservato hanno coperto un evento o un topic. L'interfaccia è in inglese e le date del sito seguono `Europe/Rome`. [Definizione del prodotto](PRODUCT_DEFINITION.md)

Il [registro degli esperimenti](REGISTRO_ESPERIMENTI.md) raccoglie i risultati, i riferimenti ai commit e la mappa delle cartelle di lavoro.

## Avvio locale con dati di prova

Servono Python 3.10 o successivo e un ambiente virtuale. La demo genera un archivio SQLite con articoli inventati, un giorno con zero articoli e un giorno senza acquisizioni. Puoi usarla senza GNews e Ollama.

Esegui questi comandi in PowerShell.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m observatory --database var/demo.sqlite3 demo
.venv\Scripts\python.exe -m observatory --database var/demo.sqlite3 serve
```

Apri [la dashboard locale](http://127.0.0.1:8000). Il comando `serve` usa Waitress. Per cambiare porta, aggiungi `--port` al comando.

## Copertura e mercati (studio facoltativo)

Lo studio verifica se, per le aziende del Dow Jones, i giorni di borsa con una copertura GNews insolitamente alta coincidono con movimenti del titolo più ampi del solito, al netto del mercato (SPY). Misura un'associazione, non una causa, e non fa previsioni. Usa un archivio SQLite separato, indicato da `OBS_MARKETS_DB_PATH`. Se la variabile non è impostata, la pagina "Coverage and markets" non compare e il resto del sito non cambia.

Anteprima con dati inventati, senza chiavi:

```bash
python -m observatory markets-demo --output var/markets/demo.sqlite3
OBS_MARKETS_DB_PATH=var/markets/demo.sqlite3 python -m observatory serve
```

Fasi sul server, nell'ordine:

1. `markets-calendar --max-requests 1`: calendario delle sedute da SPY (Twelve Data). Fissa i 20 giorni di preparazione e i 2 mesi di storico.
2. `markets-review --companies var/markets/candidates.json`: campioni per la verifica manuale della pertinenza delle ricerche, nel periodo di preparazione.
3. `markets-backfill --companies … --latest-sessions N --max-requests M`: notizie storiche a lotti approvati, dalle sedute più recenti.
4. `markets-daily --companies …`: dopo la chiusura di Wall Street (dalle 22:30 ora italiana). Aggiorna i prezzi corretti per frazionamenti e dividendi di SPY e delle aziende e aggiunge le nuove sedute. Raccoglie una finestra GNews per azienda per ogni seduta dopo lo storico, con fino a 3 tentativi per le finestre fallite. Una volta a settimana aggiorna le date delle trimestrali dalla SEC, poi ricalcola i risultati. Un secondo avvio nello stesso giorno non ripete le richieste già riuscite.
5. `markets-analyze --companies …`: ricalcola i risultati senza rete.
6. `markets-report --companies … [--through YYYY-MM-DD] [--extra-companies …] [--output …]`: in sola lettura, stampa i numeri del risultato ufficiale e delle varianti dichiarate nel protocollo (senza Microsoft, soglia di pertinenza al 15%; quella al 25% solo con `--extra-companies`). Non modifica l'archivio né la pagina. Le aziende senza prezzi compaiono in `without_prices`: in quel caso la variante non è valida.
7. `markets-prices --companies …`: scarica solo prezzi e date delle trimestrali, senza notizie e senza ricalcolare i risultati. Serve per le aziende delle varianti che non fanno parte della raccolta giornaliera.

`markets-period --history-sessions N [--extend-calendar]` fissa lo storico alle ultime `N` sedute fino alla fine attuale e sposta i 20 giorni di base subito prima. Con `--extend-calendar` aggiunge al calendario le sedute precedenti che mancano, dal calendario NYSE 2026; il successivo `markets-daily` scarica di nuovo i prezzi e segnala in `sessions_without_spy` le sedute senza chiusura di SPY. `markets-backfill --with-preparation` raccoglie anche le notizie dei 20 giorni di base. Le finestre già raccolte, anche durante la revisione, non vengono richieste di nuovo; quelle fallite si riprovano fino a 3 volte.

| Variabile | Uso |
| --- | --- |
| `OBS_MARKETS_DB_PATH` | Archivio dello studio, separato da quello dell'osservatorio. |
| `GNEWS_API_KEY` o `GNEWS_API_KEY_FILE` | Notizie. Lo studio usa al massimo 80 richieste per giorno UTC, accanto al worker. |
| `TWELVE_DATA_API_KEY` | Calendario e prezzi giornalieri, circa 31 chiamate al giorno con una pausa di 8 secondi. |
| `SEC_USER_AGENT` | Nome e contatto richiesti dalla SEC per le date delle trimestrali. Senza questa variabile le trimestrali non vengono aggiornate. |
| `OBS_MARKETS_GNEWS_DAILY_CAP` | Richieste GNews dello studio per giorno UTC (predefinito 80, massimo 600). Va alzato solo mentre il worker live gira meno spesso. |
| `OBS_MARKETS_OFFICIAL_DATE` | Obsoleta e ignorata. Ogni aggiornamento ricalcola `<db>.official.json` e `<db>.results.json` fino all’ultima chiusura SPY disponibile. Il precedente risultato viene conservato in `<db>.official.YYYY-MM-DD.json` al cambio di seduta. Per replicare una data usare `markets-report --through YYYY-MM-DD`. |

### Aggiornamento giornaliero sul server

È una proposta: le unità le installa e le attiva l'operatore. Il timer parte dal lunedì al venerdì alle 23:15 ora italiana, dopo la chiusura definitiva di Wall Street. Con `Persistent=true` recupera il giro saltato se il server era spento. Aggiorna l'ultima seduta e recupera quelle saltate. Lo storico è già completo, quindi il timer non lo raccoglie. Con 8 aziende il consumo è di circa 8 richieste GNews e 9 chiamate Twelve Data al giorno. Le chiavi arrivano come credenziali di systemd, senza essere scritte nelle unità.

`~/.config/systemd/user/observatory-markets.service`

```ini
[Unit]
Description=Coverage and markets daily update

[Service]
Type=oneshot
WorkingDirectory=%h/projects/Media_coverage_observatory
EnvironmentFile=%h/.config/media-coverage-observatory/markets.env
LoadCredential=gnews:%h/.config/media-coverage-observatory/gnews.key
LoadCredential=twelve-data:%h/.config/media-coverage-observatory/twelve-data.key
Environment=GNEWS_API_KEY_FILE=%d/gnews TWELVE_DATA_API_KEY_FILE=%d/twelve-data
ExecStart=%h/projects/Media_coverage_observatory/.venv/bin/python -m observatory markets-daily --companies observatory/markets/companies.json
```

`~/.config/systemd/user/observatory-markets.timer`

```ini
[Unit]
Description=Coverage and markets after the US close

[Timer]
OnCalendar=Mon..Fri 23:15 Europe/Rome
Persistent=true

[Install]
WantedBy=timers.target
```

`markets.env` contiene `OBS_MARKETS_DB_PATH` e `SEC_USER_AGENT`. I nomi dei file delle chiavi sono esempi: vanno usati quelli presenti sul server. Attivazione: `systemctl --user daemon-reload && systemctl --user enable --now observatory-markets.timer`. Per far comparire la pagina nel sito, il servizio web deve avere `OBS_MARKETS_DB_PATH` nel suo ambiente e va riavviato.

L'analisi scrive `<db>.results.json`, letto dalla pagina, e aggiorna la tabella di visualizzazione con le chiusure ribasate a 100. Definizioni: copertura `C = log(1 + totalArticles)`; copertura anomala rispetto ai 20 giorni di borsa precedenti; `AR` = rendimento logaritmico dell'azienda meno quello di SPY; giorni di trimestrale = giorno del comunicato e seduta successiva. Ipotesi:

- **H1**: copertura anomala e `|AR|` nello stesso giorno;
- **H2**: la copertura precede il movimento (ritardo +1);
- **H3**: il movimento precede la copertura (ritardo −1);
- **H4**: copertura anomala e segno di `AR`.

Le stime sono correlazioni di Spearman su tutte le coppie azienda–giorno, con intervalli al 95% da un bootstrap a blocchi di 5 giorni comuni a tutte le aziende e la correzione di Benjamini–Hochberg. Completano l'analisi l'event study sui picchi di copertura (z > 2), una regressione con effetti fissi per azienda ed errori raggruppati per giorno e la robustezza con le testate uniche.

## Pilot su Ubuntu con GNews e Ollama

Nel clone di sviluppo, aggiorna `main` e avvia il pilot in un archivio dedicato. Il prompt legge la chiave senza mostrarla.

```bash
git pull --ff-only origin main
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
read -rsp 'Chiave GNews: ' GNEWS_API_KEY
echo
export GNEWS_API_KEY
export OBS_DB_PATH="$PWD/var/pilot.sqlite3"
.venv/bin/python -m observatory ingest
```

Il comando interroga GNews per le ultime tre ore e passa gli articoli a Ollama. Nel log trovi l'esito dell'acquisizione, il numero di richieste e di articoli nuovi, la versione del clustering e il tempo di elaborazione. Se Ollama è temporaneamente irraggiungibile, riprova con `.venv/bin/python -m observatory cluster` nello stesso archivio.

L'acquisizione esclude i titoli segnaposto come `One moment, please...`, `Just a moment…` e `Checking your browser` quando la frase costituisce l'intero titolo. Le pagine `DPG Media Privacy Gate` vengono escluse solo quando coincidono anche host e percorso del servizio di consenso. Per ripulire una tantum un archivio esistente, esegui `.venv/bin/python -m observatory --database /percorso/archivio.sqlite3 cleanup`. La pulizia rimuove quei record da articoli, embedding e appartenenze, elimina i gruppi rimasti vuoti e aggiorna quelli che contengono ancora articoli. Puoi eseguirla senza Ollama.

Con le stesse regole, l'acquisizione scarta anche le pagine che non sono notizie (`non_news_reason` in `observatory/models.py`):
- rubriche di giochi e oroscopi ("NYT Strands hints…", "Wordle Hint Today…", "Horoscope Today: …"): il nome del gioco deve comparire insieme a suggerimenti o risposte e a un segno della rubrica quotidiana;
- schede di film di kinoafisha.info (percorsi `shots`, `posters`, `credits`);
- pagine di accesso o di blocco ("Verifying Device", "Captcha", "Your privacy choices", "… is not available in your region");
- pagine generiche del sito, compresi i titoli uguali al nome della testata o al dominio ("The Brussels Times", "Digital Newspaper & Magazine Subscriptions").
- tutte le dirette sportive, sia di più partite ("Premier League LIVE: … from across the Premier League", "… – matchday live") sia di una sola ("Newcastle vs Sunderland live updates", "Man United news LIVE"). Una pagina è sportiva se lo dice l'URL (`/sport/`, `/football/`, `/cricket/`, `/f1/`…) o il sito (Sky Sports, ESPN, CBS Sports…); dal solo titolo non si distingue da "Cop31 live" o "Election Live Updates", che restano. "live" come verbo o in "live TV" non conta;
- pagine di servizio sportive: tabellini e risultati (per percorso: `gametracker` di CBS Sports, `live-cricket-scores` di Cricbuzz, `racing/results` di Sporting Life…), guide "How to watch / Where to watch", pronostici e scommesse, formazioni e schede prepartita ("Predicted lineup, confirmed team news"), rapporti sugli infortuni, consigli di fantacalcio;
- informazioni sui biglietti ("Get your tickets to watch…", "Tickets … on general sale now", "Ticket allocation: …"). Le notizie che parlano di biglietti (lotterie, bagarini, prezzi) restano.

Le regole sono strette di proposito, perché la pagina scartata non entra nell'archivio. I titoli tagliati, per esempio quelli che cominciano in minuscolo, restano: sono quasi sempre notizie vere. Il comando `cleanup` applica le stesse regole agli articoli già archiviati.

L'acquisizione esclude anche Goal.com, chosun.com, mk.co.kr e flohockey.tv (piattaforma di streaming) con i loro sottodomini. Le due testate coreane sono escluse perché GNews taglia i loro titoli al trattino dei nomi ("Lee Byung-hun Apologizes" diventa "hun Apologizes") in più di metà degli articoli. Durante l'aggiornamento del servizio e del worker, esegui `.venv/bin/python -m observatory --database "$OBS_DB_PATH" cleanup --excluded-outlets` sull'archivio del servizio. Il comando elimina gli articoli di Goal.com già presenti e aggiorna gli eventi e i topic coinvolti.

Per verificare lo storico, sostituisci le date con un giorno già concluso. Gli estremi sono inclusi e ogni giorno viene richiesto separatamente.

```bash
.venv/bin/python -m observatory ingest --start 2026-11-17 --end 2026-11-17
.venv/bin/python -m observatory serve --port 8000
```

Da un altro terminale sul server esegui `curl -fsS http://127.0.0.1:8000/healthz`. Per provare il sito da un altro computer durante il pilot, usa un tunnel SSH verso la porta locale. Il sito e l'acquisizione devono ricevere lo stesso `OBS_DB_PATH`.

`serve --categories` apre la dashboard per categorie in sola lettura. `OBS_CATEGORY_DAILY_EVENTS=1` seleziona i cinque eventi più coperti per ciascun giorno. `OBS_TOPIC_TAGS_ONLY=1` mostra i tag come titoli dei topic e `OBS_URL_PREFIX` imposta il percorso quando la dashboard è montata sotto un prefisso.

Per una prova continua avvia `.venv/bin/python -m observatory worker` in un secondo processo con la chiave e il percorso dell'archivio nel suo ambiente. Il worker tenta un ciclo ogni 30 minuti; puoi cambiare la frequenza con `--interval-minutes`. Le ultime tre ore si sovrappongono tra cicli per recuperare articoli indicizzati in ritardo. Dopo una pausa più lunga puoi recuperare le date mancanti con `ingest --start … --end …`.

Su un servizio persistente puoi fornire la chiave tramite un file leggibile solo dall'utente del processo e impostare `GNEWS_API_KEY_FILE` al relativo percorso. Con systemd è preferibile usare `LoadCredential=` e passare il file temporaneo sotto `/run/credentials`, senza scrivere la chiave nell'unità o nel repository.

## Campionamento

La configurazione iniziale usa Top Headlines in inglese, tutte le nove categorie e nessun filtro geografico. Richiede fino a due pagine da 25 risultati per categoria e finestra. Il pilot del 18 novembre 2026 ha recuperato 90 articoli da 62 testate in inglese e 28 articoli da 18 testate in italiano nelle stesse tre ore, con una pagina da 10. Con due pagine da 25, il campione in inglese del 19 ottobre ha restituito 403 articoli da 232 testate in 18 richieste. [Documentazione di Top Headlines](https://docs.gnews.io/endpoints/top-headlines-endpoint)

Il limite teorico con questi parametri è di 864 richieste ogni 48 cicli giornalieri da 30 minuti, oppure 540 per importare 30 giorni di storico. Su una quota da 1.000 richieste/giorno restano al massimo 136 richieste per prove o recuperi: monitora gli errori di quota prima di aggiungere altri job. La pagina **Data coverage** mostra i risultati ricevuti e quelli segnalati da GNews per categoria, insieme ai limiti di campionamento e ai giorni parziali o mancanti. [Piano accademico GNews](https://gnews.io/student-education)

Per ripetere il confronto senza creare un archivio, esegui `python -m observatory probe --language en --language it --days-ago 1 --days-ago 30` con la chiave nell'ambiente. Aggiungi `--country` per provare un filtro geografico. Il comando stampa conteggi di articoli e testate, date di pubblicazione estreme ed esiti per categoria.

## Configurazione

| Variabile | Valore iniziale o funzione |
| --- | --- |
| `GNEWS_API_KEY`, `GNEWS_API_KEY_FILE` | Credenziale richiesta per `ingest`, `worker` e `probe`, direttamente nell'ambiente oppure tramite file protetto. |
| `GNEWS_LANGUAGE`, `GNEWS_COUNTRY` | `en` e nessun filtro per paese della testata. |
| `GNEWS_CATEGORIES`, `GNEWS_QUERY` | Categorie separate da virgole. Una query attiva l'endpoint Search. |
| `GNEWS_PAGE_SIZE`, `GNEWS_PAGES` | `25` e `2`. |
| `OBS_DB_PATH` | `var/observatory.sqlite3`, oppure `var/demo.sqlite3` per il comando `demo`. |
| `OBS_OLLAMA_URL`, `OBS_EMBEDDING_MODEL` | `http://127.0.0.1:11434` e `snowflake-arctic-embed:33m`. |
| `OBS_EVENT_THRESHOLD`, `OBS_TOPIC_THRESHOLD` | Soglie predefinite `0.835` e `0.80`. |
| `OBS_EVENT_GAP_HOURS`, `OBS_EVENT_SPAN_DAYS`, `OBS_TOPIC_GAP_DAYS` | Distanza massima dall'attività del gruppo e durata massima per gli eventi. Valori iniziali `96`, `14`, `28`. |
| `OBS_EVENT_MIN_SHARED_TERMS`, `OBS_TOPIC_MIN_SHARED_TERMS` | Termini informativi del titolo richiesti sotto la soglia di override. Valori predefiniti `1` per gli eventi e `0` per i topic. |
| `OBS_EVENT_SEMANTIC_OVERRIDE`, `OBS_TOPIC_SEMANTIC_OVERRIDE` | Similarità (`0.90`) oltre la quale sono ammesse parafrasi senza termini condivisi. |
| `OBS_TOPIC_ASSIGNMENT` | Regola evento → topic: `legacy` (predefinita), `evidence`, `anchor` oppure `near`. Il servizio live usa `near`. |
| `OBS_EVENT_DAY_MERGE` | Soglia dell'unione giornaliera degli eventi per la vista del giorno (`event_merges`): eventi dello stesso giorno e lingua con coseno dei centroidi del giorno ≥ soglia e almeno una parola del titolo in comune contano come una storia, se i gruppi restano vicini nel loro insieme; gli eventi fatti solo di live blog o riepiloghi restano soli. Vuoto o `0` la spegne (predefinito). Il live usa `0.88`. Non cambia eventi, membership né topic e non richiede `recluster`. |
| `OBS_EVENT_DAY_FUSION_FROM` | Primo giorno (`AAAA-MM-GG`) da cui il worker fonde davvero, a giorno chiuso, gli eventi uniti da `OBS_EVENT_DAY_MERGE` (`observatory/event_fusion.py`): resta l'evento con più articoli, con il suo topic; gli altri gli cedono tutti gli articoli e vengono eliminati, con una riga in `event_fusions`. Richiede `OBS_EVENT_DAY_MERGE`. Vuoto la spegne (predefinito, anche nel live). I giorni precedenti si fondono solo con `python -m observatory fuse-days --from … --to … [--dry-run]`, dopo un backup. |
| `OBS_EVENT_DAY_FUSION_MAX_DAYS` | Durata massima, in giorni di calendario a Roma, di un evento ottenuto per fusione: un evento che la supererebbe resta separato (e unito solo nella vista del giorno). Predefinito `3`. |
| `OBS_EVENT_DAY_FUSION_RETOPIC` | `1` sposta nel topic dell'evento che resta un evento unito nella vista del giorno ma tenuto separato dal limite di durata, con una riga in `event_topic_moves`. Predefinito `0`. |
| `OBS_EVENT_DAY_FUSION_DELAY_HOURS` | Ore dopo la mezzanotte di Roma oltre le quali un giorno è chiuso e si può fondere. Predefinito `6`. |
| `OBS_EMBEDDING_REVISION` | Imposta un nuovo valore se il modello cambia mantenendo lo stesso nome. |
| `OBS_HOST`, `OBS_PORT` | `127.0.0.1` e `8000`. |

Tieni la chiave nell'ambiente del processo che acquisisce gli articoli. SQLite conserva i metadati necessari, inclusi titolo, descrizione disponibile e link alla fonte. La dashboard pubblica i titoli e i link. Prima di pubblicare il sito, conferma con GNews l'uso pubblico e le condizioni di conservazione del corpus e verifica HTTPS e backup sull'host scelto. [Termini GNews](https://gnews.io/legal/terms-of-service)

## Articoli, eventi e topic

Il campione è composto soprattutto da articoli in inglese restituiti da GNews, con un'acquisizione tentata ogni 30 minuti. Le metriche descrivono gli articoli e le testate del campione raccolto, non tutta la produzione giornalistica.

- **Articolo**: una pubblicazione di una testata.
- **Evento**: uno sviluppo specifico, per esempio una sentenza o una decisione politica. Più articoli di testate diverse sullo stesso sviluppo appartengono allo stesso evento. La vista evento risponde a «che cosa è successo e chi ne ha scritto?».
- **Topic**: una storia in evoluzione che collega eventi distinti. Una sentenza, il ricorso del governo e la successiva sospensione sono tre eventi dello stesso topic. La vista topic mostra come si è evoluta la copertura e quali sviluppi corrispondono ai picchi.

### Articolo → evento

Il worker crea gli embedding con Ollama e `snowflake-arctic-embed:33m`. Un articolo entra in un evento se è vicino sia al centroide dell'evento sia al suo primo articolo, fra candidati recenti nella stessa lingua. Nei casi meno certi deve condividere anche un termine informativo del titolo. Il servizio live usa soglia `0.879`, override `0.95`, finestra di 96 ore e durata massima di 14 giorni.

### Evento → topic

`OBS_TOPIC_ASSIGNMENT` sceglie la regola. Il servizio live usa `near` dal 6 dicembre 2026, dopo alcune ore con `anchor`; dal 7 dicembre il collegamento `near` guarda solo agli eventi attivi nelle ultime 24 ore.

- **`legacy`** (predefinita, Benchmark A). Il primo articolo di un nuovo evento viene confrontato con il centroide del topic e con l'evento che lo ha aperto. Entrambi i punteggi devono raggiungere `0.80`.
- **`evidence`** (evidenza stretta). Ogni nuovo evento nasce in un topic provvisorio. Snowflake propone fino a dieci eventi recenti con similarità almeno `0.65` nella finestra di 28 giorni, mentre un indice di identificatori estratti dal testo aggiunge altri candidati. La similarità da sola non basta: l'aggancio richiede lo stesso identificatore specifico (bilancio, numero di causa, sentenza datata, partita, edizione numerata). Gli identificatori in conflitto escludono l'aggancio e, se più topic ricevono supporto, l'evento resta provvisorio. La decisione viene ritentata quando arrivano nuovi articoli o nuove evidenze, per 48 ore. Quando l'evento si aggancia, i suoi articoli e gli eventi già collegati si spostano insieme.
- **`anchor`** (evidenza stretta più ancore nominali). Aggiunge un secondo tipo di evidenza: due nomi propri distinti condivisi con **un singolo** evento precedente del topic. Almeno uno dei due nomi deve essere composto da più parole o alfanumerico, come `Leny Yoro` o `COP31`, e ciascuno deve comparire in al massimo 10 eventi degli ultimi 28 giorni. Servono anche coseno almeno `0.80` fra i due eventi e meno di 7 giorni di distanza. Un nome conta come proprio se, nelle descrizioni già archiviate, è scritto quasi sempre con la maiuscola anche a metà frase. Gli identificatori espliciti restano prioritari e i conflitti mantengono il veto.
- **`near`** (ancore più quasi-fusione). Quando nasce un nuovo evento, il worker controlla se il matcher lo avrebbe unito a un evento esistente con una soglia più larga, `0.85` con override `0.90`. L'evento esistente deve essere stato attivo nelle ultime 24 ore. In quel caso i due eventi restano distinti, ma il nuovo può entrare nel topic dell'altro, con motivo `near_merge`. Gli eventi mantengono la precisione della soglia `0.879`, mentre i topic recuperano sviluppi della stessa storia. Identificatori in conflitto mantengono il veto e un identificatore esplicito prevale. Le soglie e la finestra sono in `topic_assignment.py` (`NEAR_THRESHOLD`, `NEAR_OVERRIDE`, `NEAR_GAP`). Il 7 dicembre i topic degli eventi creati dal 1° dicembre sono stati ricostruiti con questa regola (`scripts/rebuild_topics.py`), così le dashboard non mescolano regole diverse. Con la finestra di 96 ore usata il 6 dicembre i collegamenti concatenavano episodi diversi della stessa squadra o persona.

Le regole di estrazione sono soprattutto in inglese. Il verificatore Qwen e la ricerca semantica ampliata sono stati provati solo in replay. Ogni decisione è registrata in `story_topic_decisions` con il motivo, per esempio `shared_identifier`, `shared_anchor` o `near_merge`, e con le evidenze usate. Le assegnazioni già fatte non vengono ricalcolate quando cambia la regola.

### Risultati in replay

Replay v364 (articoli del 22–26 novembre 2026), sulle dieci storie con più articoli nella finestra di sette giorni. Gli eventi sono prodotti dal matcher con la soglia `0.835` usata in questi replay, non con lo `0.879` del live. Le misure del codice live con le sue impostazioni, con BCubed e pairwise per articoli → eventi ed eventi → topic, le dieci pagine principali e la spiegazione delle statistiche, sono in [LIVE_METRICS_V0364.md](LIVE_METRICS_V0364.md). In breve, con le impostazioni live il passaggio da `anchor` a `near` porta articolo → topic da 80,6% / 40,6% a 73,1% / 54,3% (precisione / richiamo BCubed), gli articoli mancanti sulle dieci pagine da 589 a 524 e gli articoli di altre storie da 2 a 13. Con la finestra di 24 ore, in live dal 7 dicembre, articolo → topic è 77,1% / 52,8%, con 527 articoli mancanti e 6 di altre storie.

| Metrica | `legacy` precedente | `evidence` | `anchor` |
| --- | ---: | ---: | ---: |
| Articoli della storia mancanti dalla pagina | 365 | 572 | 492 |
| Articoli confermati di un'altra storia | 139 | 1 | 11 |
| Articoli aggiuntivi senza riferimento | 157 | 32 | 45 |
| Errore assoluto dei conteggi giornalieri (articoli / testate) | 503 / 322 | 589 / 362 | 504 / 322 |
| Giorno di picco corretto | 6/10 | 5/10 | 6/10 |
| Sviluppo responsabile del picco identificabile | 6/10 | 2/10 | 3/10 |
| Precisione / richiamo pairwise fra eventi gold distinti | 10,99% / 32,10% | 35,25% / 8,25% | 43,77% / 14,45% |

La regola ad ancore migliora precisione e richiamo globali rispetto all'evidenza stretta e riporta gli errori dei conteggi giornalieri al livello della regola precedente. Sul campione v13, più piccolo, la precisione per articolo scende però dal 96,7% al 90,7%. Gli errori residui riguardano soprattutto la stessa persona o squadra in un episodio diverso. Anche il matcher articolo → evento introduce errori a monte: sul campione iniziale raggiungeva 68,95% di precisione e 33,41% di richiamo pairwise. Rapporti: [validazione v0364](quality/05_EVENT_TO_TOPIC_RULE_VALIDATION_V0364.md), [ancore nominali](quality/06_EVENT_TO_TOPIC_NAME_ANCHOR_EXPERIMENT_V0364.md), [replay delle storie](quality/STORY_REPLAY.md), [recupero dei candidati](quality/STORY_RETRIEVAL.md), [verificatore testuale](quality/STORY_VERIFICATION.md).

I benchmark sono replay su archivi annotati: v364 copre il 22–26 novembre 2026, v13 è un archivio più piccolo del 19 novembre con soli articoli revisionati. Le annotazioni gold servono a valutare i raggruppamenti e il worker non le vede durante le decisioni simulate. Per ripetere un replay usa `scripts/benchmark_stories.py` con `--rule both`, `--rule anchor` o `--rule near`; `scripts/live_metrics.py` calcola BCubed e pairwise con le impostazioni del worker. Per la regola live aggiungi `--near-gap-hours 24` a entrambi. `scripts/near_link_precision.py` giudica ogni collegamento evento → topic di un replay rispetto ai topic annotati. `scripts/rebuild_topics.py` rifà il passaggio evento → topic sul database per gli eventi creati da una data, con la regola del worker; va eseguito a worker fermo e dopo un backup. La sezione di riproduzione del rapporto sulle ancore riporta il comando completo.

## Orientarsi nel codice e verificare i risultati

- `sources.py` traduce le risposte di GNews negli articoli definiti in `models.py`. `archive.py` e `schema.sql` salvano articoli, provenienza, finestre ed esiti.
- `clustering.py` usa titolo e descrizione per creare gli embedding in batch. Per assegnare un articolo a un evento confronta il centroide dell'evento e il suo primo articolo, fra candidati recenti nella stessa lingua. Sotto la soglia di override richiede anche un termine informativo condiviso. I titoli dei primi articoli forniscono le etichette iniziali.
- `topic_assignment.py` contiene le regole `evidence`, `anchor` e `near`. `story_evidence.py` estrae gli identificatori espliciti e `story_anchors.py` i nomi propri usati come ancore.
- `experiments/clustering/story_*.py` e `scripts/benchmark_stories.py` ripetono in ordine cronologico le regole evento → topic e valutano le dieci pagine principali.
- `reports.py` calcola i conteggi e distingue i giorni osservati da quelli parziali o mancanti. `web.py`, `templates/` e `static/` rendono le pagine e i grafici.

Esegui i test con `python -m unittest discover -s tests -v` dall'ambiente virtuale. Per confrontare i modelli di embedding, segui il [riferimento manuale](quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md). Il comando `recluster` ricostruisce i gruppi con i parametri correnti, riutilizza i vettori compatibili e lascia consultabili gli ID delle versioni precedenti. Usa gli stessi parametri quando riavvii il worker.

## Da fare

- [ ] **Qualità del clustering.** Confrontare Snowflake con modelli alternativi usando il riferimento annotato e valutare un cambio se riduce gli errori. [Riferimento manuale](quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md)
- [ ] **Raggruppamento evento → topic.** Ridurre ancora la contaminazione della regola `near`, limitata dal 7 dicembre agli eventi attivi nelle ultime 24 ore, e controllare a campione le decisioni `near_merge` e `shared_anchor`. Direzioni e stato di partenza in [PROSSIMI_PASSI.md](PROSSIMI_PASSI.md).
- [ ] **Articoli in italiano su GNews.** Rilevare giorno per giorno quali articoli e testate restituisce GNews con `lang=it`, quanti articoli unici si ottengono e dove il campionamento limita i risultati.
- [ ] **Copertura e mercati.** Completare la revisione delle ricerche, lo storico e il protocollo `quality/07_MARKETS_COVERAGE_PROTOCOL.md`, poi attivare `markets-daily` con un timer. Vedi [Copertura e mercati](#copertura-e-mercati-studio-facoltativo).
- [ ] **Feed RSS.** Verificare se i feed delle testate possono alimentare l'osservatorio, controllando disponibilità, frequenza di aggiornamento e metadati forniti.

# Media Coverage Observatory

Progetto del corso Web and Data Science del Politecnico di Milano. Il sito mostra quanti articoli e quante testate del corpus osservato hanno coperto un evento o un topic. L'interfaccia è in inglese e le date del sito seguono `Europe/Rome`. [Definizione del prodotto](PRODUCT_DEFINITION.md)

Il [registro degli esperimenti](REGISTRO_ESPERIMENTI.md) raccoglie i risultati, i riferimenti ai commit e la mappa delle cartelle di lavoro.

## Da fare

- [ ] **Qualità del clustering.** Confrontare Snowflake con modelli alternativi usando il riferimento annotato e valutare un cambio se riduce gli errori. [Riferimento manuale](quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md)
- [ ] **Articoli in italiano su GNews.** Rilevare giorno per giorno quali articoli e testate restituisce GNews con `lang=it`, quanti articoli unici si ottengono e dove il campionamento limita i risultati.
- [ ] **Feed RSS.** Verificare se i feed delle testate possono alimentare l'osservatorio, controllando disponibilità, frequenza di aggiornamento e metadati forniti.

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

L'acquisizione esclude anche Goal.com e i suoi sottodomini. Durante l'aggiornamento del servizio e del worker, esegui `.venv/bin/python -m observatory --database "$OBS_DB_PATH" cleanup --excluded-outlets` sull'archivio del servizio. Il comando elimina gli articoli di Goal.com già presenti e aggiorna gli eventi e i topic coinvolti.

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
| `OBS_EMBEDDING_REVISION` | Imposta un nuovo valore se il modello cambia mantenendo lo stesso nome. |
| `OBS_HOST`, `OBS_PORT` | `127.0.0.1` e `8000`. |

Tieni la chiave nell'ambiente del processo che acquisisce gli articoli. SQLite conserva i metadati necessari, inclusi titolo, descrizione disponibile e link alla fonte. La dashboard pubblica i titoli e i link. Prima di pubblicare il sito, conferma con GNews l'uso pubblico e le condizioni di conservazione del corpus e verifica HTTPS e backup sull'host scelto. [Termini GNews](https://gnews.io/legal/terms-of-service)

## Assegnazione degli eventi ai topic

- **Benchmark A**, ora nel worker. Quando nasce un evento, il suo primo articolo viene confrontato con il centroide del topic e con il centroide aggiornato dell'evento che ha aperto il topic. Entrambi i punteggi devono raggiungere la soglia predefinita di `0.80` e, con le impostazioni standard, bastano gli embedding. Ogni evento pesa allo stesso modo nel centroide del topic.
- **Live**, regola precedente. Confrontava il primo articolo del nuovo evento con il centroide del topic e con l'articolo che lo aveva aperto. La soglia era `0.76`, con un termine informativo condiviso sotto `0.90`.

Il worker usa gli articoli già elaborati. Il confronto sperimentale di Benchmark A usava i centroidi calcolati alla fine del replay. Negli archivi esistenti il passaggio si applica ai nuovi eventi, mantenendo le assegnazioni precedenti quando il modello e i parametri degli eventi coincidono.

## Orientarsi nel codice e verificare i risultati

- `sources.py` traduce le risposte di GNews negli articoli definiti in `models.py`. `archive.py` e `schema.sql` salvano articoli, provenienza, finestre ed esiti.
- `clustering.py` usa titolo e descrizione per creare gli embedding in batch. Per assegnare un articolo a un evento confronta il centroide dell'evento e il suo primo articolo, fra candidati recenti nella stessa lingua. Sotto `0.90` richiede anche un termine informativo condiviso. I titoli dei primi articoli forniscono le etichette iniziali.
- `reports.py` calcola i conteggi e distingue i giorni osservati da quelli parziali o mancanti. `web.py`, `templates/` e `static/` rendono le pagine e i grafici.

Esegui i test con `python -m unittest discover -s tests -v` dall'ambiente virtuale. Per confrontare i modelli di embedding, segui il [riferimento manuale](quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md). Il comando `recluster` ricostruisce i gruppi con i parametri correnti, riutilizza i vettori compatibili e lascia consultabili gli ID delle versioni precedenti. Usa gli stessi parametri quando riavvii il worker.

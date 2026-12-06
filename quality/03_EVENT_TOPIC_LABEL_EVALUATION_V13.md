# Etichette di eventi e topic

Il progetto ha scelto il titolo dell’articolo centrale per eventi e topic, con 2–4 tag sotto il titolo dei topic quando ci sono almeno due candidati utili. Il proprietario ha autorizzato l’integrazione e la verifica in demo e ha scelto di saltare la valutazione umana.

## Protocollo

- Snapshot congelato e riferimento manuale SQLite v13. I 163 articoli annotati direttamente a livello di topic diventano eventi da un solo articolo nel replay. Le altre appartenenze provengono dal riferimento manuale. [Riferimento](01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md)
- Snowflake · A è la configurazione raccomandata dal benchmark del clustering. Le soglie evento e topic sono 0,88 e 0,80. Le etichette riusano gli embedding Snowflake degli articoli da 384 dimensioni, con istruzione vuota. I tag usano lo stesso modello e la stessa istruzione. [Benchmark](02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.md)
- I 24 tentativi di calibrazione usano i 4.562 articoli del 4–17 novembre 2026 in Europe/Rome. Il replay di verifica usa gli stessi parametri sui 3.691 articoli del 18–19 novembre e conserva la storia precedente per i gruppi già attivi.
- I pesi per vicinanza, copertura e specificità sono 0,40, 0,30 e 0,30. La selezione parte dai primi 15 candidati e mira a 3 tag con MMR λ = 0,70 e soglia di punteggio 0,20. I topic piccoli possono ottenere tag se hanno almeno due candidati utili. Il margine di sostituzione è 0,03 per il titolo e 15% per l’insieme dei tag.
- Nel replay predetto si usano le assegnazioni della configurazione A prodotte dai due passaggi del benchmark. A ogni ciclo il calcolo delle etichette vede soltanto gli articoli arrivati entro quel ciclo. La verifica misura così la stabilità delle etichette a gruppi bloccati.

## Valutazione umana

Il campione congelato contiene 50 topic e 20 eventi, bilanciati fra gold e predetti. Il secondo valutatore avrebbe rivisto 14 gruppi comuni. Il sistema mostra una volta sola le etichette coincidenti e conserva la corrispondenza con ciascun metodo. I tag visibili rendono riconoscibile il metodo completo anche con l’ordine casuale delle proposte.

| Metodo | Rappresentatività sì / in parte / no | Troppo generica | Utilità dei tag |
| --- | --- | --- | --- |
| Attuale | Dato assente per topic ed eventi | Dato assente | — |
| Solo titolo centrale | Dato assente per topic ed eventi | Dato assente | — |
| Titolo centrale e tag | Dato assente per topic ed eventi | Dato assente | Dato assente |

Per misurare l’accordo tra valutatori servono giudizi indipendenti. I conteggi di seguito descrivono l’esecuzione dell’algoritmo e la stabilità dei risultati.

## Verifica tecnica

I denominatori sono i gruppi aggiornati almeno una volta nei giorni di verifica. Il conteggio dei cambi parte dopo la prima assegnazione. Un cambio dell’insieme dei tag riguarda le parole selezionate. I cambi della riga mostrata includono anche riordinamenti e variazioni di maiuscole.

| Misura | Gruppi gold | Gruppi predetti |
| --- | ---: | ---: |
| Eventi | 2.910 | 3.089 |
| Topic | 410 | 2.545 |
| Topic con almeno due tag | 400 (97,6%) | 2.476 (97,3%) |
| Topic con almeno tre eventi e almeno due tag | 100% | 100% |
| Titolo non disponibile negli eventi | 9 | 9 |
| Titolo non disponibile nei topic | 0 | 6 |
| Cambi medi del titolo per evento | 0,010 | 0,002 |
| Cambi medi del titolo per topic | 0,149 | 0,036 |
| Cambi medi dell’insieme di tag per topic | 0,476 | 0,152 |
| Cambi medi della riga dei tag per topic | 0,827 | 0,260 |

| Risorse nei 56 cicli attivi per insieme | Gold | Predetto |
| --- | ---: | ---: |
| Tempo medio per ciclo | 0,339 s | 1,013 s |
| Tempo massimo per ciclo | 0,604 s | 1,732 s |
| RSS Python medio campionato | 508,0 MiB | 508,5 MiB |
| RSS Python massimo campionato | 508,0 MiB | 509,0 MiB |
| Picco combinato Python e Ollama nei cicli con embedding mancanti | 578,3 MiB | 640,2 MiB |

I tempi dei cicli includono la preparazione delle caratteristiche e la scelta delle etichette. La verifica completa ha richiesto 135 s, inclusi il raggruppamento, la preparazione dei titoli e 4.715 nuovi embedding di termini. La prova di calibrazione su 12 topic ha richiesto 3,29 s con cache dei tag fredda e 0,013 s al secondo passaggio. La preparazione comune dei titoli e della collezione ha richiesto 13,69 s.

### Casi diagnostici sui gruppi predetti

I primi cinque casi hanno un titolo centrale diverso da quello storico e tre tag. Negli ultimi cinque l’unico articolo del gruppo lascia il campo del titolo centrale vuoto e l’interfaccia mostra il titolo storico. Gli ID fanno riferimento alle predizioni del replay di verifica.

| Gruppo | ID | Osservazione tecnica |
| --- | ---: | --- |
| Topic | 47 | Titolo centrale e tre tag su sette eventi |
| Topic | 59 | Titolo centrale e tre tag su 45 eventi |
| Topic | 135 | Titolo centrale e tre tag su sei eventi |
| Topic | 196 | Titolo centrale e tre tag su tre eventi |
| Topic | 222 | Titolo centrale e tre tag su due eventi |
| Evento | 4042 | Un articolo, titolo storico di ripiego |
| Evento | 4172 | Un articolo, titolo storico di ripiego |
| Evento | 4243 | Un articolo, titolo storico di ripiego |
| Evento | 4953 | Un articolo, titolo storico di ripiego |
| Evento | 5586 | Un articolo, titolo storico di ripiego |

### Termini generici aggiunti

- `analysis`, `article`, `breaking`, `coverage`, `edition`, `exclusive`, `headline`, `opinion`, `review`, `roundup`, `story`, `video` e `watch` descrivono il formato editoriale, la presentazione o la copertura.
- `month`, `today`, `tomorrow` e `yesterday` sono riferimenti temporali ricorrenti e poco informativi.
- `development` è una parola trasversale con scarso potere identificativo. `reports`, `updates` e `sport` coprono varianti dei termini già esclusi. [Lista completa](../observatory/generic_labels.txt)

## Integrazione e raccomandazione

La dashboard usa il nuovo titolo nelle viste e nei grafici, mostra i tag sotto il titolo del topic e collega l’articolo rappresentativo. L’archivio conserva il titolo storico come ripiego. Le migrazioni aggiungono i metadati delle etichette, le code persistenti per i gruppi aggiornati e la cache dei termini. Le code permettono al worker di riprendere un aggiornamento dopo un errore di embedding. Il worker usa il modello inglese per i tag dei topic in inglese.

La demo verificata usa `OBS_LABELS_ENABLED=1` con `python -m observatory --database <archivio-demo> demo`. Contiene 137 articoli sintetici, 12 eventi e 8 topic. Il topic del tram passa dal primo titolo sui collaudi al titolo sull’apertura ai passeggeri. La pagina mostra i tre tag e il link alla fonte. La pagina dell’evento mostra il titolo e il link alla fonte.

Il flag è disattivato per impostazione predefinita. La migrazione dei dati reali e l’attivazione del worker sono operazioni esplicite dell’operatore.

La raccomandazione tecnica è usare titolo centrale e tag nella demo e verificare il ciclo completo su una copia offline dell’archivio prima di un rilascio. Per l’eventuale attivazione in produzione propongo di approvare prima l’inclusione di spaCy 3.8.18 e `en_core_web_sm` 3.8.0 nell’ambiente del worker. Su una copia dell’archivio si può misurare il costo del primo calcolo e dei cicli incrementali prima di decidere quando attivare il flag.

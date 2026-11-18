# Valutazione del clustering — pilot 2026-11-18

Questa cartella conserva soltanto etichette derivate e riproducibili. Il testo
degli articoli e gli embedding rimangono nel database locale ignorato da Git.

## Protocollo

- Modello congelato: `snowflake-arctic-embed:33m`, 384 dimensioni, senza cambio
  di revisione o prefisso.
- Corpus: pilot inglese del 17–18 novembre 2026; 720 articoli iniziali, 710 dopo
  l'esclusione mirata di 10 pagine `DPG Media Privacy Gate`.
- Campione annotato: 41 coppie articolo→evento (23 `same`, 15 `different`, 3
  `ambiguous`) e 28 coppie evento→topic (13 `same`, 15 `different`).
- Le coppie `ambiguous` sono riportate ma escluse da precisione e richiamo.
- Le soglie sono state scelte sullo split `train` e ricontrollate sullo split
  `holdout`. Gli embedding vengono letti una volta e riutilizzati da tutte le
  varianti, nello stesso ordine `published_at,id` del worker.

Esecuzione:

```bash
.venv/bin/python scripts/evaluate_clustering.py \
  --database var/pilot-before-quality.sqlite3 --split all
```

## Configurazione selezionata

- algoritmo `centroid-anchor-and-title-2`;
- soglia evento `0.835`, soglia topic `0.76`;
- almeno un termine informativo condiviso nel titolo quando la similarità è
  inferiore a `0.90`; sopra `0.90` sono ammesse parafrasi senza lessico comune;
- finestre temporali invariate: 96 ore/14 giorni per gli eventi, 28 giorni per
  i topic.

La regola lessicale è un guardrail, non un secondo classificatore. Serve a
bloccare similarità moderate prodotte da titoli giornalistici generici; la
soglia di override conserva le parafrasi molto vicine.

## Risultati pairwise

| Livello e split | Baseline precision/recall | Selezionata precision/recall |
| --- | ---: | ---: |
| Eventi, train | 0.875 / 0.389 | **1.000 / 0.667** |
| Eventi, holdout | 0.000 / 0.000 | **1.000 / 0.800** |
| Eventi, totale | 0.778 / 0.304 | **1.000 / 0.696** |
| Topic, train | 0.600 / 1.000 | **1.000 / 0.667** |
| Topic, holdout | 0.857 / 0.857 | **1.000 / 0.857** |
| Topic, totale | 0.706 / 0.923 | **1.000 / 0.769** |

Il calo di richiamo sui topic è accettato perché la definizione di prodotto
preferisce separare casi dubbi. Sul ricalcolo completo risultano 604 eventi e
547 topic; 535 eventi (88,6%) e 499 topic (91,2%) sono singleton. Questi numeri
descrivono la struttura, non sostituiscono le etichette semantiche.

Regressioni verificate sul ricalcolo completo:

- il vecchio evento 22 separa il calo della vaccinazione HPV in Australia dal
  calo dei tumori cervicali in Irlanda;
- i 27 eventi scollegati del vecchio topic 53 finiscono in 24 topic distinti;
- il vecchio evento 119 conserva nello stesso evento tutti i 7 articoli Nvidia
  usati come esempio riuscito.

## Prove live

Database separato, configurazione candidata `0.83/0.76` con lo stesso guardrail
e la stessa revisione dell'algoritmo:

| Finestra | Dichiarati GNews | Ricevuti | Nuovi unici | Testate dei nuovi | Filtrati | Richieste | Fetch / clustering |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-11-14 | 8,902 | 450 | 377 | 201 | 14 | 18 | 20.092 s / 11.785 s |
| 2026-11-15 | 9,314 | 450 | 373 | 222 | 15 | 18 | 24.768 s / 10.696 s |
| 2026-11-16 | 13,225 | 450 | 388 | 226 | 8 | 18 | 27.727 s / 12.342 s |
| ciclo orario 1 | 127 | 72 | 70 | 39 | 0 | 10 | 10.219 s / 4.770 s |
| ciclo orario 2 sovrapposto | 126 | 71 | 2 | 2 | 0 | 10 | 14.190 s / 0.231 s |

I risultati dichiarati e ricevuti sommano le nove categorie e possono quindi
contenere sovrapposizioni. Le colonne “nuovi” e “testate” sono deduplicate nel
database. I tre giorni storici hanno prodotto 1.138 articoli nuovi; dopo i due
cicli orari l'archivio di verifica contiene 1.210 articoli di 475 testate.

Dopo la selezione è stato verificato anche un ingest incrementale con gli esatti
default finali `0.835/0.76`: 504 risultati dichiarati, 372 ricevuti, 190 nuovi
articoli di 106 testate, 6 privacy gate filtrati e 18 richieste. Il fetch ha
richiesto 15.873 s e il clustering 7.220 s. L'archivio finale di replay e ingest
contiene 900 articoli di 379 testate, 750 eventi e 667 topic attivi; le
regressioni HPV e Nvidia restano corrette e la dashboard continua a rispondere
con HTTP 200.

Con 18 richieste per strategia sul 2026-11-17:

| Strategia | Dichiarati | Ricevuti | Unici | Testate | Privacy gate | Tempo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| giorno intero, 2 pagine | 11,984 | 450 | **395** | 209 | 4 | 21.358 s |
| due mezze giornate, 1 pagina ciascuna | 12,006 | 450 | 390 | **234** | 13 | 22.466 s |

La finestra intera massimizza leggermente gli articoli unici (+5); le due mezze
giornate aumentano nettamente la varietà delle testate (+25). La scelta dipende
quindi dalla metrica operativa: per questo prodotto la varietà delle fonti è
prioritaria, perciò la strategia a mezze giornate è il candidato preferito per
gli import storici soggetti a paginazione.

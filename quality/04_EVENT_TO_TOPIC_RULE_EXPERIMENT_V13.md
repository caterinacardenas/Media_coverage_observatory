# Verifica del raggruppamento di eventi in topic

## Obiettivo

Riunire gli sviluppi della stessa vicenda in modo che il lettore trovi più copertura nella stessa pagina e nel grafico del topic. Nel benchmark precedente, Snowflake A raccoglieva 210 eventi su 401 nel frammento principale dei topic annotati con più eventi. Un controllo retrospettivo su eventi annotati ha trovato almeno un vicino corretto tra i primi dieci per 267 dei 286 eventi con uno sviluppo precedente della stessa vicenda. Il controllo usava i vettori calcolati alla fine di ciascun evento. Il replay qui sotto verifica come si comporta lo stesso approccio con le informazioni disponibili al momento dell’assegnazione. [Benchmark precedente](02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.md)

## Metodo

Tutte le prove ricevono la stessa partizione articolo-evento, costruita in ordine di pubblicazione con Snowflake A, soglia evento 0,88, override 0,95 e un termine informativo condiviso. Per ogni evento si aggiorna la media normalizzata dei vettori degli articoli già arrivati. Ciascun evento contribuisce un solo vettore alla media del topic. Il replay usa la data di pubblicazione come orologio e mantiene una finestra topic di 28 giorni.

- **Regola live**. Al primo articolo si confrontano il centroide del topic e il suo articolo iniziale. La soglia è 0,76, con un termine del titolo condiviso sotto l’override 0,90.
- **Eventi vicini**. Si cercano i dieci eventi precedenti più simili nella stessa lingua e nella finestra di attività. Per entrare in un topic servono vicinanza a un suo evento e coerenza con il centroide. Sotto l’override semantico servono due termini informativi condivisi, almeno uno dei quali è raro. La soglia di frequenza è il maggiore tra tre eventi e l’1% degli eventi già visti, arrotondato per difetto. I termini provengono dai titoli degli articoli già arrivati.
- **Eventi vicini con riesame**. Se l’evento è ancora solo nel proprio topic, si ritenta al secondo articolo o dopo 24 ore, al primo dei due momenti. Ogni evento ha al massimo un riesame. Il replay chiude alla pubblicazione dell’ultimo articolo disponibile.

La griglia prova quattro terne di soglie per i due approcci a eventi vicini. Per ogni approccio si sceglie sulla calibrazione il richiamo per assegnazione più alto tra le terne con precisione pairwise almeno pari alla regola live. Se nessuna soddisfa la soglia di precisione, si porta in verifica quella con la precisione più alta per diagnostica. La griglia, la soglia osservata e tutte le terne provate sono nel JSON del run. Si verifica anche il riesame con le stesse soglie della regola senza riesame, così si misura l’effetto del riesame a parità di parametri.

Si usa il riferimento v13 sullo snapshot del 19 novembre 2026, con calibrazione dal 4 al 17 novembre e verifica dal 18 al 19 novembre in Europe/Rome. Il periodo di verifica era già stato esaminato nel benchmark precedente. Una nuova settimana annotata servirà per valutare eventuali candidati alla sostituzione della regola live.


## Risultati della verifica

Il replay ha elaborato 8.253 articoli e ha prodotto 6.917 eventi. La valutazione dei topic per evento comprende 655 eventi annotati, di cui 401 appartenenti a topic con più eventi. La valutazione per articolo comprende 1.161 articoli annotati, di cui 1.044 appartenenti a topic con più articoli. La regola live ha riprodotto gli stessi conteggi pairwise del worker di produzione, eseguito su un archivio temporaneo con gli stessi articoli e vettori.

In calibrazione la regola live ha raggiunto il 76,07% di precisione pairwise. Le due terne selezionate hanno superato tale valore. La tabella riporta la prova del 18-19 novembre.

| Regola | Soglie vicino / override / centroide | Precisione pairwise | Richiamo pairwise | Eventi nel frammento principale | Articoli nel frammento principale | Topic recuperati esattamente |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Live | — | 78,49% | 7,40% | 222 / 401 (55,4%) | 692 / 1.044 (66,3%) | 46 / 115 |
| Eventi vicini | 0,76 / 0,86 / 0,76 | **80,05%** | 10,71% | 237 / 401 (59,1%) | 750 / 1.044 (71,8%) | 39 / 115 |
| Eventi vicini con riesame | 0,78 / 0,88 / 0,76 | 73,99% | 9,82% | 232 / 401 (57,9%) | 754 / 1.044 (72,2%) | 38 / 115 |
| Eventi vicini con riesame, stesse soglie | 0,76 / 0,86 / 0,76 | 65,77% | 12,24% | 247 / 401 (61,6%) | 776 / 1.044 (74,3%) | 42 / 115 |

Il recupero esatto richiede che un topic predetto contenga tutti e soli gli eventi annotati di quel topic, fra quelli valutati. A parità di soglie il riesame ha spostato 47 eventi in 693 tentativi nella finestra di verifica. Rispetto alla variante senza riesame ha recuperato 43 coppie corrette in più e ha aggiunto 104 coppie errate.

### Copertura delle cinque storie principali

Le storie sono ordinate per numero di articoli annotati. Ogni cella conta gli articoli della storia presenti nella pagina predetta che ne contiene di più. Il JSON riporta anche, per ciascuna pagina, i conteggi giornalieri e il numero di articoli annotati di altre storie.

| Storia per dimensione | Articoli annotati | Live | Eventi vicini | Con riesame | Con riesame a stesse soglie |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 123 | 9 | 18 | 15 | 20 |
| 2 | 45 | 22 | 21 | 21 | 22 |
| 3 | 30 | 16 | 29 | 28 | 29 |
| 4 | 23 | 15 | 11 | 12 | 11 |
| 5 | 21 | 8 | 19 | 19 | 19 |
| **Totale** | **242** | **70** | **98** | **95** | **101** |

### Indicazione per la prossima prova

La candidata è **eventi vicini con assegnazione iniziale**. Riunisce 15 eventi in più nel frammento principale e 28 articoli in più nelle pagine delle cinque storie maggiori, con precisione pairwise superiore alla regola live su questa finestra. Recupera esattamente sette topic in meno. Per la storia più grande la pagina principale contiene ancora solo 18 articoli su 123. La prova successiva confronterà questa candidata e la regola live su una nuova settimana annotata, con particolare attenzione alla copertura giornaliera delle storie maggiori.

## Risultati sull’intero periodo dal 4 al 19 novembre

Questo riepilogo usa le assegnazioni finali del replay su un unico riferimento per tutte le date. Include coppie e gruppi che attraversano il confine tra calibrazione e verifica. Le soglie sono quelle selezionate il 4-17 novembre e i punteggi includono quei giorni. La tabella del 18-19 novembre mostra il risultato sulle date riservate alla verifica.

Il punteggio per topic comprende 1.664 eventi annotati, di cui 1.208 in topic con più eventi. La valutazione per articolo comprende 2.995 articoli in topic con più articoli.

| Regola | Precisione pairwise | Richiamo pairwise | Eventi nel frammento principale | Articoli nel frammento principale | Topic recuperati esattamente | Articoli delle cinque storie principali |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Live | 75,01% | 14,68% | 716 / 1.208 (59,3%) | 1.985 / 2.995 (66,3%) | 126 / 317 | 148 / 495 |
| Eventi vicini | 73,56% | 21,61% | 742 / 1.208 (61,4%) | 2.132 / 2.995 (71,2%) | 98 / 317 | 205 / 495 |
| Eventi vicini con riesame | 72,34% | 20,64% | 730 / 1.208 (60,4%) | 2.134 / 2.995 (71,3%) | 99 / 317 | 201 / 495 |
| Eventi vicini con riesame, stesse soglie | 62,44% | 24,88% | 772 / 1.208 (63,9%) | 2.213 / 2.995 (73,9%) | 99 / 317 | 213 / 495 |

La regola a eventi vicini riunisce 653 coppie corrette in più e aggiunge 271 coppie errate rispetto alla regola live. Il recupero degli articoli delle cinque storie principali sale da 148 a 205. La pagina della storia più grande contiene 29 dei suoi 211 articoli con la regola a eventi vicini e 26 con la regola live. La regola a eventi vicini rimane la candidata per la prossima prova, con una perdita di 1,45 punti percentuali di precisione sull’intero periodo. Il riesame alle stesse soglie perde 11,12 punti rispetto all’assegnazione iniziale.

## Riproduzione

Imposta `BENCH_SNAPSHOT` e `BENCH_GOLD` sui file congelati v13 e indica la cartella con manifest ed embedding già presenti. Il comando scrive un nuovo JSON con le metriche e i conteggi per le cinque storie con più articoli annotati. Le chiavi `verification` e `full_window` contengono rispettivamente i risultati del 18-19 novembre e quelli di tutte le date.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  .venv-experiments/bin/python scripts/benchmark_topics.py \
  --cache var/experiments/clustering-v13 \
  --output var/experiments/topics-v13-recent-events/results.json
```

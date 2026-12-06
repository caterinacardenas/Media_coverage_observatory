# Validazione del clustering sul gold v0364

**Benchmark A mescola meno sviluppi di vicende distinte. Recent-event riunisce più sviluppi nella stessa pagina.** Rispetto a Live, Recent-event porta nel frammento principale della loro vicenda **200 eventi** e **664 articoli** in più. Sullo stesso campione, gli eventi mescolati passano da **172 a 284** e gli articoli mescolati da **797 a 1.041**.

## Campione e confronto

La finestra di verifica va dal **22 al 26 novembre 2026** in Europe/Rome. I **9.864 articoli** del 19–21 novembre preparano lo stato del replay. La verifica comprende **16.329 articoli**, di cui **14.219** con un topic gold utilizzabile, inclusi **1.167** annotati solo a livello topic. Le etichette del gold congelato v0364 servono solo per il punteggio. [Manifest dello snapshot](../var/datasets/topics-validation-2026-11-22--26/manifest.json) · [Verifica del riferimento v0364](../var/datasets/topics-validation-2026-11-22--26/continuation/final-v0364.json)

Il passaggio **articoli → eventi** viene eseguito una sola volta con Snowflake A. Usa soglia **0,88**, override semantico **0,95** e un termine informativo del titolo in comune sotto l’override. Tutte e tre le varianti ricevono gli stessi eventi.

- **Benchmark A** assegna gli eventi in ordine di prima pubblicazione, usando i centroidi calcolati su tutti gli articoli disponibili alla fine del replay. Confronta ciascun evento con il centroide del topic e con il primo evento del topic. La soglia è **0,80** e il requisito di termini condivisi è zero.
- **Live** assegna il topic quando arriva il primo articolo di un evento. Confronta l’articolo con il centroide del topic e con l’articolo di apertura. La soglia è **0,76**, con un termine informativo condiviso sotto l’override **0,90**.
- **Recent-event** sceglie il topic quando nasce l’evento, cercando fra i dieci eventi recenti più simili. Usa soglia **0,76** per l’evento vicino, override **0,86** e soglia **0,76** per il centroide del topic. Sotto l’override richiede due termini informativi condivisi, di cui almeno uno raro.

Benchmark A può usare articoli pubblicati dopo l’inizio di un evento. Live e Recent-event prendono la decisione con le informazioni disponibili all’arrivo del primo articolo. [Benchmark del clustering](02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.md) · [Esperimento precedente sul gold v13](04_EVENT_TO_TOPIC_RULE_EXPERIMENT_V13.md)

## Precisione e richiamo complessivi

Ogni cella riporta **precisione / richiamo**. B-cubed dà lo stesso peso a ogni unità. Nel pairwise le coppie sono le unità di misura, quindi i gruppi grandi hanno più peso. Il punteggio articoli → eventi usa **13.044 articoli** con una sola etichetta evento gold. Nel punteggio eventi → topic, ciascuno dei **9.697 eventi gold** vota per il topic predetto più frequente tra i suoi articoli. Le metriche complessive includono i gruppi con una sola unità.

| Passaggio e metrica | Benchmark A | Live | Recent-event |
| --- | ---: | ---: | ---: |
| Articoli → eventi, B-cubed | 93,70% / 87,25% | 93,70% / 87,25% | 93,70% / 87,25% |
| Articoli → eventi, pairwise | 68,95% / 33,41% | 68,95% / 33,41% | 68,95% / 33,41% |
| Eventi → topic, B-cubed | 83,31% / 91,86% | 76,69% / 91,97% | 76,87% / 94,01% |
| Eventi → topic, pairwise | 28,75% / 20,14% | 22,21% / 21,63% | 19,19% / 49,18% |

## Errori per assegnazione

Il conteggio segue la sezione *Precisione e richiamo per assegnazione* del benchmark. Entrano i gruppi gold con almeno due unità. Per **mescolati** si contano gli articoli o gli eventi che appartengono a un gruppo gold diverso da quello dominante nel loro gruppo predetto. Per **frammentati** si contano quelli fuori dal frammento predetto più grande del proprio gruppo gold. Una stessa unità può contribuire a entrambi i conteggi. La vista articoli → topic include anche gli articoli annotati solo a livello topic. [Benchmark del clustering, p. 8](02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.pdf#page=8)

| Passaggio ed errore | Unità valutate | Benchmark A | Live | Recent-event |
| --- | ---: | ---: | ---: | ---: |
| Articoli → eventi, mescolati | 5.138 | 181 (3,52%) | 181 (3,52%) | 181 (3,52%) |
| Articoli → eventi, frammentati | 5.138 | 1.439 (28,01%) | 1.439 (28,01%) | 1.439 (28,01%) |
| Eventi → topic, mescolati | 1.839 | 134 (7,29%) | 172 (9,35%) | 284 (15,44%) |
| Eventi → topic, frammentati | 1.839 | 684 (37,19%) | 680 (36,98%) | 480 (26,10%) |
| Articoli → topic, mescolati | 7.035 | 652 (9,27%) | 797 (11,33%) | 1.041 (14,80%) |
| Articoli → topic, frammentati | 7.035 | 1.688 (23,99%) | 1.719 (24,43%) | 1.055 (15,00%) |

## Collegamenti tra eventi distinti

Su **2.420 articoli** per cui esisteva già un articolo della stessa storia relativo a un evento gold distinto, Live ne lascia **948 (39,17%)** su pagine separate da tutta la copertura precedente pertinente. Recent-event scende a **650 (26,86%)**. L’ordine è quello di pubblicazione, con l’ID articolo a parità di orario.

Recent-event recupera **11.690** coppie corrette che Live aveva separato e introduce **29.460** nuove coppie errate tra storie distinte. Il conteggio usa coppie di articoli con etichette evento gold disgiunte.

- **Collegamento recuperato.** L’apertura della conferenza di sanità pubblica ad Addis Abeba (articolo 21547) e l’intervento del direttore di Africa CDC sulla sicurezza sanitaria (22344) sono due sviluppi della stessa vicenda. Recent-event li riunisce.
- **Fusione errata.** Recent-event unisce la stessa apertura (21547) con l’intervento di Abiy Ahmed al parlamento etiope sul dialogo nazionale (33366). Il riferimento assegna i due articoli a vicende distinte.

Il confronto a tre deriva dal riepilogo `historical_comparison.json`. Le metriche per assegnazione di Live e Recent-event coincidono con quelle del [replay a due varianti](../var/experiments/topics-validation-v364.pBbhtUfh/results.json).

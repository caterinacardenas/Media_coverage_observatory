# Benchmark del clustering

**Configurazione raccomandata per la presentazione — Snowflake · A.** F0.5 B-cubed evento **0,9700 [0,9704–0,9804]**, precisione B-cubed **0,9821** e richiamo **0,9243**.

Il punteggio puntuale migliore tra le configurazioni operative è 0,9737 [0,9717–0,9803], raggiunto da Mixedbread · C bloccato e Mixedbread · D bloccato. Il confronto per sovrapposizione degli intervalli comprende 8 configurazioni. Lo spareggio privilegia, nell’ordine, A, C bloccato, B e D bloccato. A parità di variante si usano la velocità di embedding, il tempo medio per ciclo e il picco RAM. Velocità di embedding misurate in testi/s Snowflake 18,26, Mixedbread 2,54, EmbeddingGemma 4,41.

Per gli eventi si usano soglia 0,88, parafrasi 0,95, termini condivisi 1. Per i topic si usano soglia 0,8, parafrasi 0,88, termini condivisi 0. La precisione e il richiamo pairwise sugli eventi sono 0,8405 e 0,4883.

## Risultati sugli eventi

Precisione e richiamo sono B-cubed. I tempi sono media e massimo dei cicli attivi di 30 minuti in verifica. La RAM è il picco RSS del processo di replay per configurazione. Il conteggio MiniLM indica le coppie uniche richieste nell’intero replay, inclusa la storia precedente alla verifica. Gli spostamenti indicano le transizioni degli articoli tra cicli di verifica e, dopo la barra, quelle degli articoli bloccati.

| Configurazione | Precisione | Richiamo | F0.5 B-cubed [IC 95%] | ARI | s/ciclo media / max | RAM MiB | Coppie MiniLM | Spostati / bloccati |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Snowflake · A | 0,9821 | 0,9243 | 0,9700 [0,9704–0,9804] | 0,6177 | 0,499 / 0,890 | 146 | 0 | — |
| Snowflake · B | 0,9828 | 0,9232 | 0,9703 [0,9703–0,9805] | 0,6122 | 0,731 / 4,625 | 644 | 342 | — |
| Snowflake · C bloccato | 0,9860 | 0,9240 | 0,9729 [0,9727–0,9817] | 0,6156 | 1,004 / 1,503 | 511 | 0 | 48 / 0 |
| Snowflake · D bloccato | 0,9830 | 0,9256 | 0,9710 [0,9713–0,9811] | 0,6329 | 12,675 / 27,288 | 1141 | 37410 | 30 / 0 |
| Mixedbread · A | 0,9929 | 0,9009 | 0,9731 [0,9705–0,9800] | 0,5319 | 1,013 / 1,681 | 234 | 0 | — |
| Mixedbread · B | 0,9933 | 0,9009 | 0,9734 [0,9710–0,9800] | 0,5325 | 1,115 / 4,887 | 731 | 183 | — |
| Mixedbread · C bloccato | 0,9931 | 0,9033 | 0,9737 [0,9717–0,9803] | 0,5591 | 0,366 / 0,637 | 246 | 0 | 27 / 0 |
| Mixedbread · D bloccato | 0,9931 | 0,9033 | 0,9737 [0,9717–0,9803] | 0,5591 | 1,962 / 8,149 | 832 | 17649 | 32 / 0 |
| EmbeddingGemma · A | 0,8870 | 0,9611 | 0,9009 [0,9240–0,9419] | 0,6027 | 0,524 / 0,838 | 175 | 0 | — |
| EmbeddingGemma · B | 0,9396 | 0,9516 | 0,9420 [0,9539–0,9677] | 0,6740 | 0,754 / 4,684 | 675 | 1607 | — |
| EmbeddingGemma · C bloccato | 0,8852 | 0,9566 | 0,8986 [0,9255–0,9413] | 0,5867 | 0,983 / 1,683 | 409 | 0 | 358 / 0 |
| EmbeddingGemma · D bloccato | 0,9407 | 0,9508 | 0,9427 [0,9545–0,9677] | 0,6469 | 4,413 / 7,708 | 1056 | 25644 | 167 / 0 |

### Riferimenti con raggruppamento completo

La colonna dei tempi include il passaggio globale nell’ultimo ciclo. Queste righe sono riferimenti offline.

| Configurazione | Precisione | Richiamo | F0.5 B-cubed [IC 95%] | ARI | s/ciclo media / max | RAM MiB | Coppie MiniLM | Spostati / bloccati |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Snowflake · C completo | 0,9832 | 0,9262 | 0,9713 [0,9714–0,9814] | 0,6289 | 0,225 / 9,700 | 469 | 0 | — |
| Snowflake · D completo | 0,9833 | 0,9249 | 0,9711 [0,9711–0,9812] | 0,6260 | 6,920 / 384,626 | 1001 | 13491 | — |
| Mixedbread · C completo | 0,9931 | 0,9033 | 0,9737 [0,9717–0,9803] | 0,5591 | 0,105 / 4,667 | 199 | 0 | — |
| Mixedbread · D completo | 0,9931 | 0,9033 | 0,9737 [0,9717–0,9803] | 0,5591 | 8,028 / 448,359 | 883 | 14865 | — |
| EmbeddingGemma · C completo | 0,8848 | 0,9560 | 0,8982 [0,9252–0,9411] | 0,5821 | 0,191 / 6,166 | 352 | 0 | — |
| EmbeddingGemma · D completo | 0,9399 | 0,9495 | 0,9418 [0,9542–0,9673] | 0,6358 | 3,515 / 192,289 | 932 | 12237 | — |

## Metriche aggiuntive

### Eventi

| Configurazione | Pairwise P / R / F1 | B-cubed P / R / F1 | F0.5 [IC 95%] | ARI | V-measure | Gold spezzati | Gruppi misti | Singleton |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Snowflake · A | 0,8405 / 0,4883 / 0,6177 | 0,9821 / 0,9243 / 0,9524 | 0,9700 [0,9704–0,9804] | 0,6177 | 0,9903 | 143 | 44 | 86,69% |
| Snowflake · B | 0,8428 / 0,4808 / 0,6123 | 0,9828 / 0,9232 / 0,9521 | 0,9703 [0,9703–0,9805] | 0,6122 | 0,9902 | 147 | 42 | 86,92% |
| Snowflake · C bloccato | 0,9025 / 0,4672 / 0,6157 | 0,9860 / 0,9240 / 0,9540 | 0,9729 [0,9727–0,9817] | 0,6156 | 0,9906 | 142 | 38 | 86,68% |
| Snowflake · D bloccato | 0,8501 / 0,5041 / 0,6329 | 0,9830 / 0,9256 / 0,9535 | 0,9710 [0,9713–0,9811] | 0,6329 | 0,9905 | 145 | 41 | 87,08% |
| Mixedbread · A | 0,9270 / 0,3730 / 0,5320 | 0,9929 / 0,9009 / 0,9447 | 0,9731 [0,9705–0,9800] | 0,5319 | 0,9888 | 198 | 20 | 89,47% |
| Mixedbread · B | 0,9305 / 0,3730 / 0,5325 | 0,9933 / 0,9009 / 0,9449 | 0,9734 [0,9710–0,9800] | 0,5325 | 0,9888 | 198 | 19 | 89,48% |
| Mixedbread · C bloccato | 0,9363 / 0,3986 / 0,5592 | 0,9931 / 0,9033 / 0,9461 | 0,9737 [0,9717–0,9803] | 0,5591 | 0,9891 | 199 | 19 | 89,55% |
| Mixedbread · D bloccato | 0,9363 / 0,3986 / 0,5592 | 0,9931 / 0,9033 / 0,9461 | 0,9737 [0,9717–0,9803] | 0,5591 | 0,9891 | 199 | 19 | 89,55% |
| EmbeddingGemma · A | 0,5121 / 0,7325 / 0,6028 | 0,8870 / 0,9611 / 0,9226 | 0,9009 [0,9240–0,9419] | 0,6027 | 0,9841 | 82 | 231 | 78,48% |
| EmbeddingGemma · B | 0,6821 / 0,6662 / 0,6740 | 0,9396 / 0,9516 / 0,9456 | 0,9420 [0,9539–0,9677] | 0,6740 | 0,9893 | 96 | 146 | 81,90% |
| EmbeddingGemma · C bloccato | 0,5568 / 0,6202 / 0,5868 | 0,8852 / 0,9566 / 0,9195 | 0,8986 [0,9255–0,9413] | 0,5867 | 0,9837 | 75 | 265 | 76,93% |
| EmbeddingGemma · D bloccato | 0,7085 / 0,5953 / 0,6470 | 0,9407 / 0,9508 / 0,9457 | 0,9427 [0,9545–0,9677] | 0,6469 | 0,9889 | 89 | 146 | 81,95% |
| Snowflake · C completo | 0,8622 / 0,4951 / 0,6290 | 0,9832 / 0,9262 / 0,9538 | 0,9713 [0,9714–0,9814] | 0,6289 | 0,9905 | 141 | 42 | 86,82% |
| Snowflake · D completo | 0,8624 / 0,4913 / 0,6260 | 0,9833 / 0,9249 / 0,9532 | 0,9711 [0,9711–0,9812] | 0,6260 | 0,9904 | 145 | 42 | 86,98% |
| Mixedbread · C completo | 0,9363 / 0,3986 / 0,5592 | 0,9931 / 0,9033 / 0,9461 | 0,9737 [0,9717–0,9803] | 0,5591 | 0,9891 | 199 | 19 | 89,55% |
| Mixedbread · D completo | 0,9363 / 0,3986 / 0,5592 | 0,9931 / 0,9033 / 0,9461 | 0,9737 [0,9717–0,9803] | 0,5591 | 0,9891 | 199 | 19 | 89,55% |
| EmbeddingGemma · C completo | 0,5546 / 0,6127 / 0,5822 | 0,8848 / 0,9560 / 0,9190 | 0,8982 [0,9252–0,9411] | 0,5821 | 0,9835 | 75 | 266 | 76,98% |
| EmbeddingGemma · D completo | 0,7022 / 0,5810 / 0,6359 | 0,9399 / 0,9495 / 0,9447 | 0,9418 [0,9542–0,9673] | 0,6358 | 0,9887 | 89 | 148 | 81,92% |

### Topic

| Configurazione | Pairwise P / R / F1 | B-cubed P / R / F1 | F0.5 [IC 95%] | ARI | V-measure | Gold spezzati | Gruppi misti | Singleton |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Snowflake · A | 0,8723 / 0,0729 / 0,1346 | 0,9681 / 0,6792 / 0,7983 | 0,8922 [0,9058–0,9304] | 0,1328 | 0,9304 | 73 | 16 | 80,78% |
| Snowflake · B | 0,8831 / 0,0726 / 0,1341 | 0,9711 / 0,6804 / 0,8002 | 0,8947 [0,9076–0,9318] | 0,1324 | 0,9310 | 72 | 15 | 80,43% |
| Snowflake · C bloccato | 0,8895 / 0,0573 / 0,1076 | 0,9738 / 0,6991 / 0,8139 | 0,9028 [0,9136–0,9360] | 0,1062 | 0,9294 | 59 | 16 | 77,97% |
| Snowflake · D bloccato | 0,8855 / 0,0825 / 0,1510 | 0,9678 / 0,7195 / 0,8254 | 0,9054 [0,9154–0,9382] | 0,1491 | 0,9336 | 58 | 17 | 78,38% |
| Mixedbread · A | 0,9106 / 0,0398 / 0,0763 | 0,9865 / 0,6452 / 0,7802 | 0,8921 [0,9075–0,9306] | 0,0753 | 0,9236 | 81 | 8 | 86,83% |
| Mixedbread · B | 0,9091 / 0,0391 / 0,0750 | 0,9865 / 0,6443 / 0,7795 | 0,8918 [0,9071–0,9304] | 0,0740 | 0,9233 | 81 | 8 | 86,86% |
| Mixedbread · C bloccato | 0,9299 / 0,0519 / 0,0984 | 0,9865 / 0,6661 / 0,7952 | 0,8999 [0,9124–0,9351] | 0,0971 | 0,9270 | 76 | 8 | 84,62% |
| Mixedbread · D bloccato | 0,9050 / 0,0779 / 0,1435 | 0,9738 / 0,7189 / 0,8271 | 0,9093 [0,9182–0,9406] | 0,1417 | 0,9338 | 56 | 15 | 78,36% |
| EmbeddingGemma · A | 0,6734 / 0,1306 / 0,2187 | 0,8701 / 0,7556 / 0,8088 | 0,8445 [0,8631–0,8974] | 0,2154 | 0,9286 | 46 | 54 | 66,75% |
| EmbeddingGemma · B | 0,6683 / 0,0968 / 0,1690 | 0,8858 / 0,7366 / 0,8044 | 0,8513 [0,8690–0,9034] | 0,1663 | 0,9259 | 50 | 48 | 67,76% |
| EmbeddingGemma · C bloccato | 0,7948 / 0,0868 / 0,1565 | 0,9232 / 0,7363 / 0,8192 | 0,8786 [0,8964–0,9240] | 0,1543 | 0,9306 | 48 | 43 | 67,71% |
| EmbeddingGemma · D bloccato | 0,8925 / 0,0679 / 0,1263 | 0,9712 / 0,7078 / 0,8189 | 0,9040 [0,9133–0,9374] | 0,1247 | 0,9312 | 57 | 17 | 78,85% |
| Snowflake · C completo | 0,8521 / 0,0779 / 0,1428 | 0,9566 / 0,7301 / 0,8282 | 0,9007 [0,9122–0,9361] | 0,1409 | 0,9326 | 52 | 24 | 74,69% |
| Snowflake · D completo | 0,9139 / 0,0868 / 0,1585 | 0,9760 / 0,7297 / 0,8351 | 0,9143 [0,9217–0,9440] | 0,1566 | 0,9360 | 55 | 13 | 78,59% |
| Mixedbread · C completo | 0,9321 / 0,0537 / 0,1016 | 0,9865 / 0,6667 / 0,7957 | 0,9002 [0,9127–0,9352] | 0,1003 | 0,9273 | 76 | 8 | 84,59% |
| Mixedbread · D completo | 0,9028 / 0,0793 / 0,1458 | 0,9723 / 0,7235 / 0,8297 | 0,9097 [0,9190–0,9412] | 0,1440 | 0,9339 | 55 | 16 | 78,07% |
| EmbeddingGemma · C completo | 0,7830 / 0,0886 / 0,1592 | 0,9189 / 0,7418 / 0,8209 | 0,8770 [0,8949–0,9220] | 0,1569 | 0,9305 | 45 | 44 | 66,37% |
| EmbeddingGemma · D completo | 0,8755 / 0,0800 / 0,1467 | 0,9630 / 0,7229 / 0,8258 | 0,9030 [0,9127–0,9384] | 0,1448 | 0,9331 | 55 | 21 | 76,73% |

## Costi del cross-encoder e stabilità dei topic

| Configurazione | Richieste evento | Richieste topic | Coppie uniche | Coppie inferite in questa prova | Spostati topic / bloccati |
| --- | --- | --- | --- | --- | --- |
| Snowflake · A | 0 | 0 | 0 | 0 | — |
| Snowflake · B | 342 | 0 | 342 | 182 | — |
| Snowflake · C bloccato | 0 | 0 | 0 | 0 | 458 / 0 |
| Snowflake · D bloccato | 1080 | 41986 | 37410 | 8651 | 271 / 0 |
| Mixedbread · A | 0 | 0 | 0 | 0 | — |
| Mixedbread · B | 183 | 0 | 183 | 63 | — |
| Mixedbread · C bloccato | 0 | 0 | 0 | 0 | 173 / 0 |
| Mixedbread · D bloccato | 444 | 19417 | 17649 | 918 | 238 / 0 |
| EmbeddingGemma · A | 0 | 0 | 0 | 0 | — |
| EmbeddingGemma · B | 1607 | 0 | 1607 | 114 | — |
| EmbeddingGemma · C bloccato | 0 | 0 | 0 | 0 | 972 / 0 |
| EmbeddingGemma · D bloccato | 3842 | 27574 | 25644 | 3145 | 241 / 0 |
| Snowflake · C completo | 0 | 0 | 0 | 0 | — |
| Snowflake · D completo | 731 | 12832 | 13491 | 7707 | — |
| Mixedbread · C completo | 0 | 0 | 0 | 0 | — |
| Mixedbread · D completo | 443 | 14424 | 14865 | 4195 | — |
| EmbeddingGemma · C completo | 0 | 0 | 0 | 0 | — |
| EmbeddingGemma · D completo | 2871 | 10015 | 12237 | 3537 | — |

## Errori della configurazione raccomandata

Gli errori sugli eventi sono ordinati per numero di coppie errate. Ogni riga riporta gli ID articolo, raggruppati per evento gold nelle unioni e per evento predetto nelle separazioni.

### Unioni di fatti distinti

| # | Evento predetto | Coppie errate | Eventi → ID articolo | Nota |
| --- | --- | --- | --- | --- |
| 1 | 5282 | 17 | brand-new-law → 9612 / brand-youtube-refusal → 9318, 9352 / brand-youtube-request → 7462, 7727, 7730, 7920, 8248 | Confluiscono la richiesta britannica a Google, il diniego e la successiva ipotesi di legge. |
| 2 | 5708 | 16 | anthropic-ipo-pricing → 7957, 8145, 8171, 8176, 8206, 8236, 8282, 9383 / anthropic-ipo-trading → 7873, 8084 | L’avvio delle contrattazioni viene unito alla precedente fissazione del prezzo di offerta. |
| 3 | 3174 | 11 | apec-arrival → 72, 81, 1362, 8220, 8404 / apec-xi-address → 1699 / v4-7541 → 7541 | L’arrivo di Trump viene unito a un intervento di Xi all’APEC e a un incontro tra leader. |
| 4 | 3958 | 10 | bancroft-claims → 26, 38, 236, 237, 249, 734, 747, 1262, 7423, 9248 / bancroft-statement → 8514 | Le accuse di Bancroft e la sua risposta successiva finiscono nello stesso evento. |
| 5 | 3986 | 10 | article-1137 → 1137, 1321 / article-231 → 50, 231, 242, 860, 1141 | Entrambe le etichette descrivono il ritiro di Mata. Possibile duplicato nel gold. |
| 6 | 5685 | 4 | article-8344 → 7963, 8344, 8400, 8464 / extension-8157 → 8157 | Vengono uniti un nuovo attacco al ponte di Crimea e la successiva valutazione dei danni. |
| 7 | 5869 | 4 | extension-8239 → 8239, 8371, 8851, 8853 / extension-8567 → 8567 | Le dichiarazioni di Musk sulla spesa elettorale e sul suo rapporto con MAGA confluiscono. |
| 8 | 3919 | 3 | extension-1017 → 1017 / extension-1397 → 1397 / v7-202 → 202 | Il gruppo riunisce novità, distribuzione stabile e apertura beta di versioni diverse di One UI. |
| 9 | 4022 | 3 | extension-7663 → 7663 / extension-9304 → 9304 / v7-128 → 128 | I resoconti sul video di successione, l’escalation della disputa e la risposta di Odukoya confluiscono. |
| 10 | 4087 | 3 | extension-7643 → 7643 / v6-983 → 983 / v7-12 → 12 | La preparazione del voto e i passaggi dell’abrogazione della riforma giudiziaria vengono uniti. |

### Separazioni dello stesso fatto

| # | Evento gold | Coppie errate | Eventi → ID articolo | Nota |
| --- | --- | --- | --- | --- |
| 1 | apec-arrival | 93 | 3174 → 72, 81, 1362, 8220, 8404 / 3373 → 7358 / 4207 → 746 / 4214 → 761, 8615 / 4225 → 758, 955 / 4738 → 1450 / 5018 → 1863 / 6147 → 8835 / 6280 → 8833 | I resoconti dell’accoglienza di Trump a Shenzhen si distribuiscono su più eventi. |
| 2 | bancroft-claims | 74 | 3958 → 26, 38, 236, 237, 249, 734, 747, 1262, 7423, 9248 / 4740 → 1695, 7354 / 5024 → 7330 / 5287 → 7520 / 5534 → 7648 / 5766 → 8055 | Le riprese della stessa accusa di Bancroft sulla manomissione sono frammentate. |
| 3 | extension-1818 | 51 | 4866 → 1818, 7401, 7986 / 5033 → 8883 / 5539 → 7638 / 5668 → 7983 / 5700 → 7959 / 5814 → 8253 / 5815 → 8048, 9711 / 5864 → 8252 | La stessa risposta pubblica di Florence Pugh alle speculazioni finisce in gruppi distinti. |
| 4 | article-229 | 27 | 3899 → 223, 227, 229 / 4086 → 13, 1022, 1492, 1663 / 5180 → 2107 / 5337 → 7446 | Gli annunci degli stessi artisti principali di Glastonbury 2027 risultano separati. |
| 5 | gaza-ground-op-yellow-line | 25 | 4575 → 1274, 1463 / 4804 → 1884 / 5368 → 7554 / 5561 → 7652, 7891 / 5622 → 7728, 8211 | I resoconti della medesima incursione oltre la linea gialla sono divisi. |
| 6 | england-australia-odi3 | 22 | 4185 → 861, 1044, 7320 / 4313 → 1037, 1038, 1136 / 4373 → 1220 / 4746 → 1694 | Le cronache della stessa vittoria inglese nell’ODI decisivo risultano separate. |
| 7 | prendergast-cleared | 21 | 4004 → 241, 879 / 4012 → 41 / 4056 → 27, 863, 874, 1862 / 4062 → 873 | La stessa decisione disciplinare sul caso Prendergast è distribuita su più eventi. |
| 8 | eagles-baboons-study | 17 | 3997 → 45 / 4005 → 278 / 4009 → 43, 275, 9630 / 4017 → 39, 1673 | La copertura dello stesso studio sulla predazione dei babbuini forma più gruppi. |
| 9 | icj-rohingya-ruling | 17 | 4466 → 1356 / 4714 → 1702, 8019, 9141 / 6096 → 8550, 9413 / 6810 → 9562 | La copertura della stessa decisione della Corte internazionale di giustizia è frammentata. |
| 10 | article-1879 | 16 | 4289 → 757, 1776, 1879, 8105 / 4946 → 1774, 7463, 7465, 7960 | La stessa nomina di Jeffries come candidato alla presidenza della Camera è separata. |

## Protocollo e copertura

- **A** è il replay incrementale dell’algoritmo attuale. **B** usa MiniLM nella sola zona incerta degli eventi. In calibrazione B ha confrontato l’uso congiunto di MiniLM e termini del titolo con la sostituzione del controllo lessicale.
- **C** usa Leiden CPM su grafi temporali di vicini reciproci e della stessa lingua. **D** filtra con MiniLM gli archi incerti degli eventi e dei topic. Le modalità bloccate simulano l’arrivo dei dati ogni 30 minuti e vincolano le unità più vecchie.
- MiniLM è eseguito su CPU con un massimo di 512 token. Il punteggio di coppia è la media delle due sigmoidi, una per ordine dei testi.
- Gold SQLite v13 sullo snapshot congelato del 19 novembre 2026. Il replay usa 8.253 articoli annotati. Calibrazione 4–17 novembre e verifica 18–19 novembre in Europe/Rome.
- In verifica entrano 3691 articoli nel replay e 3413 nelle metriche di partizione evento. Sono esclusi dal punteggio 197 articoli associati a eventi a cavallo del confine temporale. Le partizioni evento usano appartenenze gold univoche.
- La metrica topic primaria usa 655 eventi gold con topic univoco. Ogni evento vota per il topic predetto più frequente tra i suoi articoli. Il risultato a livello articolo copre 1161 unità e include i casi annotati solo per topic.
- Le coppie annotate costituiscono un controllo aggiuntivo. In verifica sono valutabili 1051 coppie evento e 393 coppie topic. Il riferimento contiene 0 coppie evento e 0 coppie topic marcate `ambiguous` nei giorni di verifica.
- Intervalli percentili al 95% su 1.000 ricampionamenti per blocco di evento gold, seed 42. Ogni configurazione riusa i parametri selezionati in calibrazione. I replay incrementali usano gli articoli precedenti come storia e i punteggi provengono dai giorni di verifica.
- La soglia evento selezionata è 0,88 in tutte le configurazioni, al limite superiore della griglia approvata. I risultati si riferiscono a quella griglia e ai due giorni di verifica.
- Il ricampionamento può omettere gruppi gold che condividono un gruppo predetto. Per questo, in alcuni casi l’intervallo percentile per B-cubed non include il punteggio puntuale calcolato sul campione originale.
- A e B valutano i topic a partire dagli eventi del replay, secondo il protocollo storico. C e D bloccati aggiornano il grafo topic quando cambia l’appartenenza di un evento. Le distribuzioni delle classi e la quota di singleton sono specifiche di questo campione.
- I tempi del replay riusano le cache esistenti e includono le inferenze MiniLM mancanti durante quella prova. Le durate di embedding sono misurate separatamente.
- Accordo tra annotatori **non disponibile**. Il gold v13 conserva una partizione consolidata e manca un secondo insieme indipendente di annotazioni sugli stessi casi.

## Riproduzione

Con `BENCH_SNAPSHOT`, `BENCH_GOLD` e `BENCH_OUT` impostate, cache complete e selezioni congelate

```bash
.venv-experiments/bin/python scripts/benchmark_clustering.py verify --bootstrap 1000
.venv-experiments/bin/python scripts/benchmark_clustering.py report --markdown quality/02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.md \
  --plot "$BENCH_OUT/precision-recall.png"
```

Il file runtime `verification.json` contiene gli intervalli per tutte le metriche di partizione, i conteggi per ciclo, le proiezioni aggregate e le impostazioni. `calibration.json` conserva le selezioni e la provenienza. La [griglia approvata](benchmark_grid.json) è nel repository.

## Precisione e richiamo per assegnazione

**Campione.** Il filtro esclude i gruppi con una sola unità nel riferimento v13, sullo stesso periodo di verifica del benchmark. Si applica alle assegnazioni finali del replay e lascia nel calcolo le unità che il modello ha isolato da un gruppo annotato più grande.

**Precisione (P).** Per ogni gruppo predetto si contano le unità del gruppo annotato più rappresentato. La somma è divisa per il totale della colonna. Il punteggio scende quando il modello fonde gruppi annotati distinti.

**Richiamo (R).** Per ogni gruppo annotato si contano le unità nel frammento predetto che ne raccoglie di più. La somma è divisa per lo stesso totale. Il punteggio scende quando il modello frammenta un gruppo annotato.

Ogni cella riporta P / R su scala da 0 a 1.

| Modello | Algoritmo | Eventi (1.107 articoli) | Topic per articolo (1.044 articoli) | Topic per evento (401 eventi) |
| --- | --- | ---: | ---: | ---: |
| Snowflake | A | 0,9883 / 0,7949 | 0,9770 / 0,6571 | 0,9751 / 0,5237 |
| Snowflake | B | 0,9883 / 0,7913 | 0,9761 / 0,6533 | 0,9800 / 0,5262 |
| Snowflake | C bloccato | 0,9928 / 0,7967 | 0,9914 / 0,6858 | 0,9950 / 0,5461 |
| Snowflake | D bloccato | 0,9883 / 0,8013 | 0,9847 / 0,7174 | 0,9875 / 0,5885 |
| Snowflake | C completo | 0,9883 / 0,8022 | 0,9789 / 0,7117 | 0,9825 / 0,6035 |
| Snowflake | D completo | 0,9883 / 0,7986 | 0,9866 / 0,7289 | 0,9875 / 0,6085 |
| Mixedbread | A | 0,9928 / 0,7218 | 0,9933 / 0,6102 | 0,9925 / 0,4613 |
| Mixedbread | B | 0,9937 / 0,7218 | 0,9933 / 0,6102 | 0,9925 / 0,4589 |
| Mixedbread | C bloccato | 0,9919 / 0,7308 | 0,9962 / 0,6734 | 0,9950 / 0,5012 |
| Mixedbread | D bloccato | 0,9919 / 0,7308 | 0,9875 / 0,7232 | 0,9875 / 0,5885 |
| Mixedbread | C completo | 0,9919 / 0,7308 | 0,9962 / 0,6762 | 0,9950 / 0,5037 |
| Mixedbread | D completo | 0,9919 / 0,7308 | 0,9866 / 0,7261 | 0,9875 / 0,5960 |
| EmbeddingGemma | A | 0,9530 / 0,8988 | 0,9243 / 0,7538 | 0,9551 / 0,6658 |
| EmbeddingGemma | B | 0,9693 / 0,8726 | 0,9301 / 0,7126 | 0,9551 / 0,6160 |
| EmbeddingGemma | C bloccato | 0,9675 / 0,8898 | 0,9483 / 0,7261 | 0,9900 / 0,6185 |
| EmbeddingGemma | D bloccato | 0,9765 / 0,8726 | 0,9856 / 0,7031 | 0,9900 / 0,5736 |
| EmbeddingGemma | C completo | 0,9657 / 0,8871 | 0,9598 / 0,7232 | 0,9850 / 0,6259 |
| EmbeddingGemma | D completo | 0,9747 / 0,8663 | 0,9751 / 0,7193 | 0,9825 / 0,5985 |

### Perché dare priorità alle assegnazioni

Per stimare quante assegnazioni sono coinvolte in un errore, queste metriche danno lo stesso peso a ogni unità. In un evento di 10 articoli diviso in 9 + 1, il richiamo per assegnazione è 9/10 (0,90). Il richiamo pairwise è 36/45 (0,80), perché l’unico articolo isolato interrompe 9 coppie.

Un gruppo di n unità genera n(n - 1)/2 coppie, quindi i gruppi grandi pesano di più nel risultato pairwise. Il pairwise resta utile per misurare le relazioni perse o aggiunte. Le tabelle pairwise precedenti usano il campione di partizione completo.

## Decisione per il prototipo

**Articoli → eventi.** Si adotta `snowflake-arctic-embed:33m` con l’algoritmo incrementale A (`centroid-anchor-and-title-2`). Si fissano la soglia di similarità a **0,88**, l’override semantico per le parafrasi a **0,95** e il requisito lessicale a **1 termine informativo del titolo**. La finestra di attività è di 96 ore e la durata massima di un evento è di 14 giorni.

**Motivazione.** Nel replay Snowflake · A, i frammenti più grandi degli eventi annotati con più articoli raccolgono 880 articoli su 1.107 (79,5%). Sul campione completo la precisione pairwise è dell’84,1% e il richiamo del 48,8%. La scelta privilegia la separazione di fatti distinti, come previsto dalla definizione del prodotto.

**Eventi → topic.** I parametri di questo livello restano aperti a una nuova calibrazione. Nel replay Snowflake · A, i frammenti più grandi dei topic annotati con più eventi raccolgono 210 eventi su 401 (52,4%). Il richiamo pairwise è del 7,3%. La baseline provvisoria in produzione usa una soglia di 0,76, un override di 0,90, 1 termine condiviso e una finestra di 28 giorni. La prossima verifica misurerà quanta copertura resta riunita nei principali topic della dashboard su una nuova settimana annotata.

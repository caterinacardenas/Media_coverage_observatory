# Precisione e richiamo della versione live sul dataset v0364

Misura del 6 dicembre 2026 sul codice live (release `main-20261206-near`, commit registrato nel suo `RELEASE_COMMIT`), con le stesse impostazioni del worker:

- **articolo → evento**: soglia `0.879`, override `0.95`, almeno un termine del titolo condiviso sotto l'override, finestra di 96 ore, durata massima di 14 giorni;
- **evento → topic**: regola `near` (`OBS_TOPIC_ASSIGNMENT=near`). È la regola ad ancore (evidenza stretta più ancore nominali, df ≤ 10, coseno ≥ 0,80, 7 giorni) con un collegamento in più: quando nasce un nuovo evento, se il matcher lo avrebbe unito a un evento esistente con soglia `0.85` (override `0.90`), i due eventi restano distinti ma il nuovo entra nel topic dell'altro. Revisione provvisoria di 48 ore, finestra dei topic di 28 giorni.

Le colonne "fino al 6 dicembre" riportano la regola ad ancore senza questo collegamento, in uso prima del passaggio.

## Aggiornamento del 7 dicembre 2026: collegamento `near` limitato a 24 ore

Dal 7 dicembre (release `main-20261207-near24h`, commit `08961d9`) il collegamento `near` considera solo eventi attivi nelle ultime 24 ore (`NEAR_GAP` in `observatory/topic_assignment.py`), invece delle 96 ore della finestra degli eventi. Il resto del documento descrive la regola del 6 dicembre, con 96 ore. Misure della regola attuale sullo stesso dataset:

| Misura | `anchor` | `near` 96 h (6 dicembre) | **`near` 24 h (live dal 7 dicembre)** |
|---|---:|---:|---:|
| Articolo → evento, BCubed P / R | 71,1 / 54,7 | 71,1 / 54,7 | **71,1 / 54,7** |
| Evento → topic, eventi del matcher, BCubed P / R | 36,1 / 14,9 | 35,1 / 27,9 | **38,4 / 24,8** |
| Evento → topic, eventi del matcher, pairwise P / R | 43,3 / 5,7 | 41,2 / 13,1 | **47,1 / 11,6** |
| Articolo → topic, BCubed P / R | 80,6 / 40,6 | 73,1 / 54,3 | **77,1 / 52,8** |
| Articolo → topic, pairwise P / R | 83,3 / 12,1 | 70,1 / 24,0 | **76,8 / 22,4** |
| Dieci pagine: articoli mancanti | 589 | 524 | **527** |
| Dieci pagine: articoli di altre storie | 2 | 13 | **6** |
| Dieci pagine: articoli aggiuntivi senza riferimento | 15 | 30 | **26** |
| Giorno di picco corretto | 6/10 | 7/10 | **7/10** |
| Precisione per collegamento evento → topic | 73% | 66% | **74%** |

La precisione per collegamento giudica ogni collegamento evento → topic del replay con il topic annotato dell'articolo di apertura degli eventi (`scripts/near_link_precision.py`). Sulla pagina Manchester United gli articoli di altre storie scendono da 9 a 4. Le varianti a 12, 48 e 72 ore sono nel registro degli esperimenti, voce del 7 dicembre.

## Aggiornamento del 9 dicembre 2026: unione giornaliera degli eventi

Dal 9 dicembre (release `main-20261209-daymerge2`, commit `b92a8af`, `OBS_EVENT_DAY_MERGE=0.88`) la vista giornaliera conta come una sola storia gli eventi dello stesso giorno e della stessa lingua con similarità ≥ 0,88 e almeno un termine del titolo in comune (`observatory/event_merges.py`). L'unione è solo di visualizzazione: le appartenenze articolo → evento e i topic non cambiano, quindi tutte le righe della sezione precedente restano identiche (verificato sul replay).

Per misurare la vista giornaliera ogni articolo è assegnato alla coppia (giorno di pubblicazione, evento), sia nel riferimento sia nel replay: è ciò che mostra il cruscotto per un giorno. Gli eventi uniti ad un altro nei cinque giorni sono 825.

| Articolo → evento, vista giornaliera | Senza unione | **Con unione a 0,88 (live)** |
|---|---:|---:|
| Tutti gli articoli, BCubed P / R | 83,5 / 56,6 | **78,4 / 69,4** |
| Tutti gli articoli, pairwise P / R | 82,8 / 38,7 | **60,0 / 65,4** |
| Gruppi annotati di almeno due, BCubed P / R | 95,9 / 56,6 | **92,5 / 69,4** |
| Gruppi annotati di almeno due, pairwise P / R | 92,7 / 38,7 | **73,3 / 65,4** |
| Coppie corrette / coppie previste | 2.736 / 3.303 | **4.629 / 7.710** |

Il richiamo per coppie quasi raddoppia (38,7 → 65,4), ma la precisione per coppie scende molto più che sull'insieme annotato dell'8 dicembre (0,965 → 0,978 lì, 82,8 → 60,0 qui). Le due misure non sono in contraddizione: il riferimento v0364 separa eventi a grana fine (la partita e i commenti del giorno dopo, la reintegrazione di Huang e le reazioni del Congresso, il crollo della COP31 e le richieste di riforma), mentre l'insieme dell'8 dicembre annota storie. Delle 2.514 coppie sbagliate aggiunte dall'unione, 2.008 (80%) uniscono articoli che il riferimento mette nello stesso topic; contandole come corrette la precisione per coppie sarebbe 86,1%. Le restanti 506 sono soprattutto mercati: il 24 e il 25 novembre la storia Nvidia/Huang si unisce ai pezzi sui listini asiatici e sul calo dei titoli AI.

Storie unite con più coppie sbagliate (campo `worst_joined_stories` del JSON):

| Giorno | Storia | Articoli | Coppie sbagliate aggiunte | Di cui stesso topic |
|---|---|---:|---:|---:|
| 24 nov | Huang torna in Nvidia, Congresso, borse | 33 | 477 | 340 |
| 22 nov | Liverpool 4-0 Manchester United e commenti | 45 | 437 | 437 |
| 23 nov | Reintegrazione di Huang | 30 | 321 | 192 |
| 25 nov | Vendite sui titoli AI, dazi | 25 | 205 | 86 |
| 22 nov | Crollo della COP31 | 21 | 115 | 115 |
| 22 nov | Gran Premio di Las Vegas | 18 | 83 | 83 |

Lettura: 0,88 è sicura a livello di storia, non a livello di evento annotato. Il punto da controllare sono le storie di mercato, dove titoli diversi condividono parole come Nvidia, AI e stocks.

## In breve

| Passaggio | Precisione BCubed | Richiamo BCubed | Precisione BCubed, solo gruppi annotati ≥ 2 | Precisione pairwise | Richiamo pairwise |
|---|---:|---:|---:|---:|---:|
| Articolo → evento | 71,1% | 54,7% | 91,8% | 69,3% | 34,0% |
| Evento → topic, partendo dagli eventi annotati | 53,1% | 5,4% | 84,7% | 64,0% | 3,3% |
| Evento → topic, partendo dagli eventi del matcher (come in live) | 35,1% | 27,9% | 83,2% | 41,2% | 13,1% |
| Articolo → topic, intera catena | 73,1% | 54,3% | 90,0% | 70,1% | 24,0% |

Confronto con la regola in uso fino al 6 dicembre (solo le righe che cambiano):

| Passaggio | Precisione BCubed | Richiamo BCubed | Precisione pairwise | Richiamo pairwise |
|---|---|---|---|---|
| Evento → topic, eventi del matcher | 36,1% → 35,1% | 14,9% → **27,9%** | 43,3% → 41,2% | 5,7% → **13,1%** |
| Articolo → topic, intera catena | 80,6% → 73,1% | 40,6% → **54,3%** | 83,3% → 70,1% | 12,1% → **24,0%** |

Gli eventi non cambiano: il nuovo collegamento agisce solo fra eventi e topic. Il richiamo dei topic sale di circa 14 punti BCubed (articolo → topic), con circa 7 punti di precisione in meno. La riga "partendo dagli eventi annotati" non cambia perché il nuovo collegamento si basa sugli eventi del matcher, che in quella misura non vengono usati.

Sulle dieci storie con più articoli, come le vedrebbe la dashboard alla fine del replay:

| Misura | Fino al 6 dicembre | Live attuale |
|---|---:|---:|
| Articoli della storia mancanti dalla pagina | 589 | **524** |
| Articoli confermati di un'altra storia | **2** | 13 |
| Articoli aggiuntivi senza riferimento | **15** | 30 |
| Errore dei conteggi giornalieri (articoli / testate) | 598 / 377 | **533 / 332** |
| Giorno di picco corretto | 6/10 | **7/10** |
| Sviluppo responsabile del picco identificabile | 3/10 | **6/10** |

Dei 13 articoli di altre storie, 9 sono sulla pagina Manchester United (altre partite della squadra). Alcuni titoli di pagina sono diventati meno precisi, perché i topic contengono più sviluppi: per esempio la pagina COP31 prende il titolo di un articolo su un'indagine sismica e due pagine mostrano solo un nome.

Il sistema resta **prudente sugli eventi** (oltre il 90% di precisione per gli articoli che hanno davvero compagni) e ora **unisce di più nei topic**, al prezzo di qualche contaminazione nelle storie molto grandi.

## Che cosa significano le statistiche

### Gruppi e riferimento annotato

Il sistema forma **gruppi**: raggruppa gli articoli in eventi e gli eventi in topic. Il riferimento v0364 è una suddivisione fatta a mano degli stessi articoli, la "risposta corretta". Le misure confrontano i gruppi del sistema con quelli annotati.

I nomi dei gruppi non contano: il sistema chiama un evento "n. 4812", l'annotazione "Ebola in Ituri". Conta solo **chi sta insieme a chi**. Per questo non si possono usare precisione e richiamo "classici" (giusto/sbagliato per etichetta) e servono misure costruite sulle compagnie.

### Precisione e richiamo, in generale

- **Precisione**: di quello che il sistema ha messo insieme, quanto è corretto. Alta precisione = poche fusioni sbagliate, cioè poca contaminazione.
- **Richiamo**: di quello che andava messo insieme, quanto il sistema ha effettivamente unito. Alto richiamo = poca frammentazione.

Unire tutto in un solo gruppo dà richiamo 100% e precisione bassissima; lasciare ogni elemento da solo fa il contrario. Le due misure vanno sempre lette insieme.

### BCubed: un voto per ogni elemento

Per ogni articolo (o evento) si guardano i suoi **compagni**, cioè gli altri elementi del suo gruppo, escludendo l'elemento stesso.

- **Precisione dell'elemento**: quota dei compagni assegnati dal sistema che sono compagni anche nell'annotazione.
- **Richiamo dell'elemento**: quota dei compagni annotati che il sistema gli ha davvero messo accanto.

Poi si fa la media su tutti gli elementi: ognuno pesa uguale, qualunque sia la dimensione del suo gruppo.

Esempio. L'annotazione dice che A, B e C sono lo stesso evento e D è un evento diverso. Il sistema forma i gruppi {A, B, D} e {C}.

- A ha compagni B e D: uno su due è corretto, precisione 50%. Dei suoi compagni annotati B e C ne ha accanto solo B, richiamo 50%.
- D ha compagni A e B, nessuno corretto: precisione 0%. Non ha compagni annotati, quindi il suo richiamo non è definito.
- C è da solo: la sua precisione non è definita (non ha compagni da giudicare) e il suo richiamo è 0%, perché è separato da A e B.

Due conseguenze di questa scelta:

- un elemento che il sistema lascia da solo **non entra nella precisione** ma **entra nel richiamo con 0**: la frammentazione si vede;
- un elemento che nell'annotazione è da solo **non entra nel richiamo** ma **entra nella precisione**: se il sistema lo attacca a un gruppo, quella contaminazione si vede.

Se l'elemento contasse come compagno di sé stesso, come nella versione più diffusa di BCubed, tutti gli elementi isolati avrebbero precisione e richiamo perfetti. In questo dataset quasi tutti gli eventi annotati sono singoli, quindi le misure salirebbero oltre l'85–99% senza dire nulla di utile.

### BCubed solo sui gruppi annotati di almeno due elementi

Si tolgono dal calcolo gli elementi che nell'annotazione sono soli, cioè gli articoli che sono l'unico articolo del proprio evento o gli eventi che sono l'unico sviluppo della propria storia. La domanda diventa: **per gli elementi che hanno davvero dei compagni, quanto bene li raggruppiamo?**

Il richiamo non cambia, perché gli elementi soli non vi entravano comunque. La precisione sale, perché sparisce la contaminazione causata dagli elementi soli attaccati a un gruppo altrui. La differenza fra le due precisioni misura proprio quanto pesa quella contaminazione.

Gli elementi soli si tolgono solo in base all'annotazione, mai in base ai gruppi del sistema: altrimenti un sistema che isola ogni elemento dubbio sembrerebbe migliore di quanto è.

### Pairwise: un voto per ogni coppia

Si considerano tutte le coppie di elementi.

- **Precisione pairwise**: delle coppie che il sistema mette nello stesso gruppo, quante stanno insieme anche nell'annotazione.
- **Richiamo pairwise**: delle coppie che stanno insieme nell'annotazione, quante il sistema mette insieme.

È la misura più usata e confrontabile con i rapporti precedenti, ma i gruppi grandi pesano molto di più: un gruppo di 100 articoli contiene 4.950 coppie, uno di 3 articoli ne contiene 3. Un solo grande gruppo sbagliato può quindi dominare il risultato. Gli elementi soli non formano coppie e non entrano nel calcolo.

### Le quattro righe della tabella

- **Articolo → evento.** Unità: gli articoli dello snapshot v0364 annotati con un solo evento. Gruppo del sistema: l'evento assegnato dal matcher.
- **Evento → topic, partendo dagli eventi annotati.** Il replay riceve gli eventi già corretti e deve solo collegarli in topic. Misura la sola regola evento → topic, senza gli errori del matcher.
- **Evento → topic, partendo dagli eventi del matcher.** Il replay usa gli eventi prodotti dal matcher, come avviene in live. Per confrontarli con l'annotazione, ogni evento annotato riceve il topic in cui è finita la maggioranza dei suoi articoli. Misura il risultato reale dei due passaggi insieme, letto a livello di eventi.
- **Articolo → topic, intera catena.** Unità: gli articoli annotati con un topic. Gruppo del sistema: il topic in cui è finito l'articolo. È ciò che determina i conteggi delle pagine dei topic.

Le righe evento → topic contano solo coppie di eventi annotati **distinti**: non ripetono l'errore articolo → evento.

## Risultati dettagliati

### Articolo → evento

13.044 articoli annotati, in 9.697 eventi; 7.906 eventi annotati hanno un solo articolo. Il sistema ha formato 10.243 eventi, di cui 8.408 con un solo articolo annotato.

| Misura | Tutti gli articoli | Solo eventi annotati ≥ 2 articoli |
|---|---:|---:|
| Precisione BCubed | 71,11% (su 4.636 articoli) | 91,83% (su 3.734) |
| Richiamo BCubed | 54,67% (su 5.138 articoli) | 54,67% (su 5.138) |
| Precisione pairwise | 69,25% (3.383 coppie corrette su 4.885) | 85,69% (3.383 su 3.948) |
| Richiamo pairwise | 33,97% (3.383 coppie su 9.960) | 33,97% |

Quando il matcher unisce un articolo a un evento che nell'annotazione ha altri articoli, ha ragione in oltre il 90% dei casi. La precisione complessiva scende al 71% per gli articoli annotati come unici del proprio evento che il matcher attacca a un evento vicino. Il richiamo dice che, in media, ogni articolo ritrova poco più della metà dei suoi compagni; contando per coppie solo un terzo, perché i grandi eventi annotati sono i più spezzati.

### Evento → topic, partendo dagli eventi annotati

9.697 eventi annotati, in 8.396 topic; 7.858 topic hanno un solo evento, 538 ne hanno almeno due (1.839 eventi).

| Misura | Tutti gli eventi | Solo topic annotati ≥ 2 eventi |
|---|---:|---:|
| Precisione BCubed | 53,07% (su 337 eventi) | 84,68% (su 222) |
| Richiamo BCubed | 5,43% (su 1.839 eventi) | 5,43% |
| Precisione pairwise | 64,04% (228 coppie corrette su 356) | 87,69% (228 su 260) |
| Richiamo pairwise | 3,29% (228 coppie su 6.925) | 3,29% |

La regola collega pochissimi eventi: solo 337 su 9.697 finiscono in un topic con altri. Fra gli eventi che hanno davvero altri sviluppi, i collegamenti sono corretti all'85–88%. La precisione complessiva scende al 53% perché 115 eventi che nell'annotazione sono una storia a sé vengono attaccati a un topic esistente.

### Evento → topic, partendo dagli eventi del matcher (come in live)

| Misura | Tutti gli eventi | Solo topic annotati ≥ 2 eventi |
|---|---:|---:|
| Precisione BCubed | 35,09% (su 1.891 eventi) | 83,21% (su 864) |
| Richiamo BCubed | 27,88% (su 1.839 eventi) | 27,88% |
| Precisione pairwise | 41,22% (909 coppie corrette su 2.205) | 71,41% (909 su 1.273) |
| Richiamo pairwise | 13,13% (909 coppie su 6.925) | 13,13% |

Il collegamento a soglia 0,85 ha proposto un topic per 2.478 nuovi eventi. Una parte del richiamo viene anche dal matcher, che a volte mette nello stesso evento articoli di sviluppi diversi della stessa storia: quei due eventi annotati finiscono così automaticamente nello stesso topic. Per lo stesso motivo la precisione complessiva è più bassa. A fine replay 4.645 eventi erano ancora provvisori, cioè nelle 48 ore di revisione o senza evidenze per un collegamento, e quindi soli nel proprio topic.

Con la regola precedente: precisione BCubed 36,08%, richiamo 14,90%; pairwise 43,30% / 5,69%.

### Articolo → topic, intera catena

14.219 articoli annotati con un topic, in 9.085 topic; 7.184 topic hanno un solo articolo.

| Misura | Tutti gli articoli | Solo topic annotati ≥ 2 articoli |
|---|---:|---:|
| Precisione BCubed | 73,13% (su 6.501 articoli) | 89,98% (su 5.486) |
| Richiamo BCubed | 54,34% (su 7.035 articoli) | 54,34% |
| Precisione pairwise | 70,06% (11.732 coppie corrette su 16.746) | 77,99% (11.732 su 15.042) |
| Richiamo pairwise | 23,96% (11.732 coppie su 48.966) | 23,96% |

Questa riga include le coppie di articoli dello stesso evento, che sono le più facili. Il richiamo pairwise del 24% riflette soprattutto le grandi storie annotate, ancora divise dal sistema in più topic.

Con la regola precedente: precisione BCubed 80,55%, richiamo 40,59%; pairwise 83,33% / 12,07%.

### Altre soglie provate per il collegamento

| Soglia del collegamento | Articolo → topic BCubed P / R | Pairwise P / R |
|---|---|---|
| nessun collegamento (fino al 6 dicembre) | 80,6 / 40,6 | 83,3 / 12,1 |
| 0,86 | 76,0 / 49,8 | 77,0 / 20,1 |
| **0,85 (live)** | **73,1 / 54,3** | **70,1 / 24,0** |
| 0,835 | 68,1 / 61,1 | 61,4 / 30,7 |
| tutto il matcher a 0,835, senza collegamento | 70,8 / 54,8 | 75,6 / 23,5 |

Portare l'intero matcher a 0,835 darebbe ai topic un richiamo simile a 0,85, ma con eventi molto meno precisi (articolo → evento: precisione BCubed 58,0% invece di 71,1%). Con 0,835 come soglia del collegamento i topic si concatenano e la precisione pairwise scende al 61%.

## Avvertenze

- **È un replay, non una lettura del database live.** Gli articoli del 22–26 novembre nel database live sono stati assegnati con le regole in vigore allora e non vengono ricalcolati. Questi numeri dicono come si comporta il codice live di oggi su quei giorni.
- **Partenza a freddo.** Il replay parte dagli articoli del 18 novembre. Il lessico dei nomi propri e l'indice delle frequenze delle ancore si costruiscono durante il replay, mentre in live coprono già le settimane precedenti. Nei primi giorni alcuni nomi comuni sembrano rari, quindi il replay tende a sovrastimare la contaminazione delle ancore.
- **Il collegamento vale solo per i nuovi eventi.** In live il collegamento a soglia 0,85 si applica agli eventi creati dopo l'attivazione, il 6 dicembre 2026; i topic già formati non vengono ricalcolati.
- **Articoli considerati.** Solo gli articoli dello snapshot v0364 con un'annotazione univoca: 8 articoli annotati con due eventi e gli articoli esclusi dall'annotazione non entrano nel calcolo, ma sono comunque passati dal replay come in live.
- **Differenza con i numeri di `quality/06`.** Quei replay usavano per il matcher la soglia `0.835` con override `0.90` (`var/experiments/story-retrieval-settings.json`), non `0.879` e `0.95` del live. Con eventi più larghi il matcher univa più sviluppi della stessa storia, e il pairwise evento → topic con eventi del matcher era 43,77% / 14,45%; con le impostazioni live e la sola regola ad ancore è 43,30% / 5,69%, con il collegamento a 0,85 è 41,22% / 13,13%. Con eventi annotati i due replay coincidono quasi: 60,66% / 3,16% prima, 64,04% / 3,29% ora.

## Riproduzione

```bash
D=var/datasets/topics-validation-2026-11-22--26
OPENBLAS_NUM_THREADS=1 OBS_EMBEDDING_MODEL=snowflake-arctic-embed:33m OBS_EMBEDDING_REVISION='' \
OBS_EVENT_THRESHOLD=0.879 OBS_EVENT_SEMANTIC_OVERRIDE=0.95 OBS_EVENT_MIN_SHARED_TERMS=1 \
OBS_EVENT_GAP_HOURS=96 OBS_EVENT_SPAN_DAYS=14 \
.venv-experiments/bin/python scripts/live_metrics.py \
  --snapshot "$D/articles.sqlite3" --gold "$D/clustering-reference/reference.sqlite3" \
  --history "$D/replay-history.sqlite3" \
  --embedding-archive var/experiments/labels-live-1e8078c/before-live-migration.sqlite3 \
  --near-threshold 0.85 --near-override 0.90 --near-gap-hours 24 \
  --output var/experiments/live-metrics-v364/scores-near0.85-gap24.json
```

Con `--day-merge 0.88` lo script aggiunge le righe della vista giornaliera (`article_event_by_day`, `article_event_by_day_merged`) e l'elenco `day_merge.worst_joined_stories` (`scores-near0.85-gap24-daymerge0.88.json`).

Senza `--near-gap-hours` lo script usa la finestra di 96 ore della regola del 6 dicembre (`scores-near0.85.json`).

Senza `--near-threshold` lo script misura la regola ad ancore in uso fino al 6 dicembre. Le metriche delle dieci pagine si ottengono con `scripts/benchmark_stories.py --rule near --near-threshold 0.85 --near-gap-hours 24 --anchor-df 10 --anchor-cos 0.80 --settings var/experiments/live-settings-20261206.json` e gli stessi file di input (risultati in `var/experiments/near-085-gap24`; con 96 ore in `var/experiments/near-085-live`). La precisione per collegamento si ottiene con `scripts/near_link_precision.py <cartella>/decisions.jsonl --gold <reference.sqlite3>`. Ogni replay richiede circa 7–10 minuti. Il file JSON prodotto contiene, per ogni riga, anche il numero di gruppi, i gruppi singoli e i conteggi delle coppie.

# Aggancio evento→topic tramite nomi rari: esperimento in replay

Questo esperimento cerca di recuperare il richiamo perso con la regola a evidenza stretta senza riportare la contaminazione della regola precedente. È solo un replay: il worker live e `observatory/story_evidence.py` non sono stati modificati.

## Perché non bastano nuovi estrattori regex

Nel replay v364 con eventi previsti, la regola stretta aggancia in tutto **16 eventi** su circa 26.000 articoli: 14 tramite `edition` e 2 tramite `budget`. Sulle storie corrette precedenti l'esito è questo:

| Esito | Storie |
|---|---:|
| Non recuperate dal candidato | 3.114 |
| Recuperate ma senza link d'azione | 1.708 |
| Agganciate | 4 |

Le dieci storie principali sono legate da nomi distintivi (Leny Yoro, Jensen Huang, Sandpapergate, Section 301, Ituri, Rodgers e McCarthy), non da sentenze, budget o numeri di causa. Famiglie regex strette come partita o focolaio coprirebbero pochi casi. Per questo l'esperimento verifica un tipo di evidenza più generale.

## Regola sperimentale `evidence_anchor`

Il codice è in `experiments/clustering/story_anchors.py` e nella classe `AnchorTopics` di `experiments/clustering/story_replay.py`.

- **Ancore.** Sono nomi propri, sequenze di nomi o identificatori alfanumerici presi dal titolo e dalla prima frase della descrizione. Un nome è considerato proprio se, nelle descrizioni già viste, compare in maiuscolo nel corpo della frase almeno nell'85% dei casi. L'apprendimento è online, quindi causale.
- **Ancore di un evento.** Sono quelle presenti in almeno il 30% dei suoi articoli.
- **Condizioni per l'aggancio.** Tutte e quattro devono valere rispetto a **un singolo evento precedente** del topic, non all'unione delle ancore del topic:
  - almeno 2 nomi distinti condivisi (un nome e le sue parti contano una volta);
  - almeno uno è composto da più parole o alfanumerico;
  - ogni nome compare in al più `df` eventi negli ultimi 28 giorni;
  - coseno tra gli eventi ≥ `cos`;
  - ultimo articolo del topic entro 7 giorni.
- **Precedenze.** Le regole esistenti restano prioritarie: un identificatore in conflitto esclude il topic e un link esatto vince sulle ancore. Se più topic hanno ancore, vince il punteggio più alto; in caso di parità l'evento resta provvisorio.
- **Primo tentativo scartato.** Il confronto con l'unione delle ancore del topic, senza richiedere un nome specifico, faceva concatenare storie diverse. Con df ≤ 25 e coseno 0,75 produceva 946 articoli estranei sulle pagine.

## Risultati v364, eventi previsti, dieci pagine principali

| Regola | Mancanti | Estranei confermati | Extra non giudicati | Errore articoli | Errore testate | Picco corretto | Sviluppo del picco | Precisione/richiamo pairwise eventi |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Precedente (live) | 365 | 139 | 157 | 503 | 322 | 6/10 | 6/10 | 10,99 / 32,10 |
| Evidenza stretta | 572 | 1 | 32 | 589 | 362 | 5/10 | 2/10 | 35,25 / 8,25 |
| Ancore df ≤ 10, cos ≥ 0,80 | 492 | 11 | 45 | 504 | 322 | 6/10 | 3/10 | 43,77 / 14,45 |
| Ancore df ≤ 15, cos ≥ 0,80 | 462 | 28 | 73 | 509 | 321 | 6/10 | 3/10 | 43,41 / 17,18 |
| Ancore df ≤ 20, cos ≥ 0,80 | 443 | 38 | 75 | 494 | 307 | 6/10 | 3/10 | 41,66 / 18,61 |
| Ancore df ≤ 25, cos ≥ 0,80 | 364 | 65 | 114 | 441 | 295 | 7/10 | 4/10 | 44,04 / 25,68 |

Con df ≤ 10 la precisione e il richiamo globali migliorano entrambi rispetto alla regola stretta. Gli errori giornalieri tornano al livello della regola precedente, con 11 articoli estranei confermati invece di 139.

Con df ≤ 25 gli articoli mancanti scendono al livello della regola precedente e gli errori giornalieri sono i più bassi misurati. Gli estranei confermati sono però 65: 29 sulla pagina del Manchester United, per altre partite della squadra, e 17 su quella di Las Vegas.

Per pagina, con df ≤ 10:

| Storia | Mancanti, stretta → ancore |
|---|---:|
| Manchester United | 114 → 87 |
| Huang | 83 → 72 |
| Las Vegas | 73 → 50 |
| Steelers | 23 → 6 |

Sulla pagina Steelers compaiono anche 4 estranei, che appartengono al topic gold adiacente sul cambio di quarterback. Le pagine COP31, GTA VI, Ebola, dazi e Sandpapergate non cambiano.

## Controllo v13, solo articoli revisionati, eventi previsti

| Regola | Mancanti | Estranei | Errore articoli | Errore testate | Precisione/richiamo pairwise articoli |
|---|---:|---:|---:|---:|---:|
| Evidenza stretta | 377 | 2 | 375 | 286 | 96,69 / 9,23 |
| Ancore df ≤ 10, cos ≥ 0,80 | 354 | 9 | 347 | 263 | 90,71 / 12,07 |
| Ancore df ≤ 25, cos ≥ 0,80 | 311 | 16 | 299 | 223 | 85,41 / 15,39 |

Su v13 il guadagno va nella stessa direzione, ma la precisione per articolo scende sotto il 95% anche con df ≤ 10.

## Errori residui

Gli agganci errati più frequenti riguardano:

- **Stesse entità in episodi diversi:** Aaron Rodgers e Steelers, partite NBA della stessa squadra, Abiy Ahmed, Atiku Abubakar.
- **Storie gold molto vicine:** bilancio e legge di bilancio di Osun, dimissioni del capo HSE e disputa dell'ospedale di Cork.

La soglia `df` è un conteggio assoluto, quindi dipende dal volume del campione.

## Riproduzione

```bash
OPENBLAS_NUM_THREADS=1 OBS_EMBEDDING_MODEL=snowflake-arctic-embed:33m OBS_EMBEDDING_REVISION='' \
.venv-experiments/bin/python scripts/benchmark_stories.py --rule anchor --anchor-df 10 --anchor-cos 0.80 \
  --settings var/experiments/story-retrieval-settings.json \
  --snapshot "$D/articles.sqlite3" --gold "$D/clustering-reference/reference.sqlite3" \
  --history "$D/replay-history.sqlite3" \
  --embedding-archive var/experiments/labels-live-1e8078c/before-live-migration.sqlite3 \
  --output var/experiments/<nuova-cartella>
```

Qui `D=var/datasets/topics-validation-2026-11-22--26`. Con `--rule both`, il replay della regola stretta riproduce esattamente i valori di riferimento della tabella.

## Seconda prova: soglia proporzionale e conflitto di episodio

Tutte le prove usano coseno ≥ 0,80 ed eventi previsti.

- **Soglia proporzionale (`--anchor-share`).** Il nome deve comparire in al massimo una quota degli eventi creati nella finestra di 28 giorni, invece che in un numero fisso di eventi.
- **Conflitto di episodio (`--anchor-episodes`).** Blocca un aggancio tramite ancore quando i due eventi riportano punteggi diversi, oppure partite con una squadra in comune ma avversari diversi. Nomi parziali della stessa squadra, come "Warriors" e "Golden State Warriors", non generano conflitto.

| Regola | v364 mancanti | v364 estranei | v364 errore articoli / testate | v364 P/R eventi | v13 mancanti | v13 estranei | v13 P articoli |
|---|---:|---:|---:|---:|---:|---:|---:|
| Evidenza stretta | 572 | 1 | 589 / 362 | 35,25 / 8,25 | 377 | 2 | 96,69 |
| df ≤ 10 | 492 | 11 | 504 / 322 | 43,77 / 14,45 | 354 | 9 | 90,71 |
| quota 0,08% | 514 | 9 | 521 / 329 | 42,34 / 13,08 | 377 | 2 | 96,15 |
| quota 0,15% | 475 | 26 | 488 / 311 | 41,80 / 16,79 | 373 | 2 | 95,93 |
| quota 0,15% + episodi | 475 | 26 | 488 / 311 | 41,86 / 16,78 | 373 | 2 | 95,93 |
| df ≤ 25 + episodi | 364 | 65 | 441 / 295 | 44,10 / 25,68 | 311 | 16 | 85,41 |

- **Effetto della quota.** La soglia proporzionale mantiene la precisione su v13, ma lì quasi non aggiunge agganci. Il campione è piccolo, quindi il tetto scende a pochi eventi. Su v364 si colloca fra df ≤ 10 e df ≤ 20.
- **Effetto del conflitto di episodio.** Non cambia i risultati in modo misurabile. Le fusioni errate quasi mai mettono a confronto due titoli che riportano entrambi una partita o un punteggio.
  - Le esecuzioni con df ≤ 10 e df ≤ 25 sono partite prima della correzione sui nomi parziali delle squadre. Quella con quota 0,15% usa il codice corretto e dà gli stessi numeri.

## Due cause emerse dall'analisi della pagina Manchester United (df ≤ 25)

1. **Partenza a freddo.**
   - La storia del replay v364 inizia il 18 novembre, quindi l'indice delle frequenze è vuoto nei primi giorni. Anche nomi comuni, come "manchester united" e "liverpool", risultano rari e producono agganci.
   - Nel worker live l'indice coprirebbe già 28 giorni. Il replay è perciò pessimista sulla contaminazione dovuta ai nomi frequenti, ma va verificato.
2. **Catene di persone ricorrenti.**
   - Allenatori e giocatori collegano sviluppi diversi della stessa squadra: Florian Wirtz e Andoni Iraola uniscono analisi su Liverpool e la partita con il Club Brugge.
   - Il conflitto di episodio non interviene perché di solito solo un lato riporta la partita.

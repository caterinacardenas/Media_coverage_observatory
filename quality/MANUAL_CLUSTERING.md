# Clustering manuale per il benchmark degli embedding

Il riferimento manuale stabilisce quali articoli raccontano lo stesso evento e quali eventi appartengono alla stessa vicenda. Serve come fonte di verità per confrontare modelli di embedding sullo stesso corpus, con gli stessi ID e le stesse coppie di valutazione. La definizione di evento e topic è in [PRODUCT_DEFINITION.md](../PRODUCT_DEFINITION.md).

## Dove riprendere

Lo snapshot è `var/datasets/articles-benchmark-2026-11-19/articles.sqlite3`. Nella stessa cartella, `manifest.json` identifica lo snapshot e il suo SHA-256. Il riferimento attivo è `clustering-reference/reference.sqlite3`. La versione effettiva è nella voce `version` di `metadata`. Il `README.md` accanto al database riepiloga lo stato e spiega come valutare le predizioni. `casi-da-decidere.md` raccoglie i precedenti e le decisioni dell’operatore. Le cartelle `clustering-reference-vN` conservano le versioni precedenti.

Segui il flusso Git di [AGENTS.md](../AGENTS.md), poi confronta l’hash dello snapshot con il manifest e con `metadata.source_sha256`. Apri lo snapshot e il riferimento attivo in sola lettura. Lavora su una copia privata del riferimento, fuori dai file tracciati da Git. Riparti dagli articoli con stato `not_reviewed` e riprendi i casi `pending_user` per cui l’operatore ha già risposto.

```sql
SELECT status, COUNT(*) FROM article_labels GROUP BY status;

ATTACH DATABASE 'file:../articles.sqlite3?mode=ro' AS snapshot;
SELECT a.id, a.publication_day, a.description, a.title
FROM snapshot.articles AS a
JOIN article_labels AS l ON l.article_id = a.id
WHERE l.status = 'not_reviewed'
ORDER BY a.id;
```

La query presuppone che la sessione SQLite sia avviata dalla cartella `clustering-reference`. La vista `assignments` restituisce evento, topic, stato ed evidenza per ogni assegnazione. Per contare gli articoli, usa `article_labels` o gli ID distinti.

## Come decidere

- Leggi la **descrizione** per identificare il fatto principale. Usa titolo, data, testata e articoli già annotati per chiarire riferimenti e distinguere episodi simili. La ricerca lessicale e i vicini proposti da un modello servono a trovare candidati da leggere. L’assegnazione si decide a mano confrontando le descrizioni.
- Segna `reviewed_event` quando la descrizione identifica un fatto specifico. Riusa l’evento esistente se coincidono fatto, protagonisti e contesto. Se il fatto è distinto, crea un evento anche quando ha un solo articolo. Un topic riunisce sviluppi distinti della stessa vicenda circoscritta. Una testata, una persona o un settore in comune da soli non bastano.
- Segna `reviewed_topic` se la descrizione identifica chiaramente una vicenda senza precisare un evento. Registra il topic in `topic_only_id`. Per un articolo con eventi, il topic deriva dagli eventi assegnati.
- Assegna più eventi quando si applica una decisione dell’operatore. I resoconti che descrivono più partite identificabili ricevono un’appartenenza per ogni partita e il topic del torneo. Nei live con più fatti centrali applica l’esclusione concordata, salvo eccezioni documentate.
- Segna `excluded` con una motivazione per oroscopi, aiuti per giochi periodici, offerte, rubriche e rassegne prive di un fatto specifico, oppure per descrizioni che secondo i precedenti sono inutilizzabili. Una notizia su un fatto preciso può essere un evento anche se appare in una rubrica.
- Escludi gli annunci funebri di routine. Gli articoli di cronaca e gli obituari redazionali che raccontano una morte come fatto di cronaca sono valutabili.
- Quando manca un criterio per un caso che può cambiare la valutazione, registra `pending_user`, gli ID, il dubbio e le opzioni in `questions`, `question_articles` e `casi-da-decidere.md`. Chiedi all’operatore e continua con i casi indipendenti. Registra la decisione ricevuta e i precedenti a cui si applica.

## Come salvare un lotto

1. Registra lo stato e l’evidenza in `article_labels` e le appartenenze in `event_memberships`. Mantieni gli ID dello snapshot e riusa gli ID stabili di eventi e topic. Se correggi una decisione già pubblicata, documenta l’articolo, la motivazione e le coppie interessate.
2. Mantieni le coppie precedenti valide e aggiungi confronti giustificati dalle assegnazioni. Al livello evento, usa articoli con un solo evento ciascuno. Al livello topic, usa topic univoci e confronta eventi distinti. Mantieni lo split `pilot` per casi legati al pilot e `new` per gli altri. Le coppie con descrizione coincidente dopo normalizzazione hanno evidenza `identical_description` e restano disponibili come diagnostica in `pairs`. La vista `scoring_pairs` filtra queste coppie.
3. Nella copia aggiorna la versione in `metadata` e rigenera i conteggi del README locale. Verifica `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, SHA-256 e corrispondenza degli ID con lo snapshot, coerenza di stati e appartenenze, target delle coppie e conservazione delle assegnazioni precedenti. Usa le descrizioni per ricontrollare un campione delle nuove assegnazioni e dei confini fra eventi vicini.
4. Verifica che il riferimento attivo non sia cambiato durante il lotto. Archivia la versione uscente in `clustering-reference-vN` e sostituisci il riferimento attivo con la copia verificata. Riaprilo in sola lettura per confermare versione e conteggi. Database, snapshot e dati runtime restano in `var/`.
5. Ripeti finché termina la revisione o si raggiunge il limite chiesto per la sessione. A fine sessione comunica versione e percorso, conteggi per stato ed eventuali decisioni aperte. Se il limite è il consumo della finestra di cinque ore, usa la percentuale misurata. Se il dato manca, segnala che non hai potuto verificare la soglia.

Per confrontare i modelli, usa copie separate dello stesso snapshot e la stessa versione del riferimento. Segui il README locale per la query e riporta copertura, precisione, richiamo e F1 per split e livello. Specifica quali campi sono entrati negli embedding. Il riferimento etichetta il fatto dalla descrizione, mentre la pipeline del progetto può usare anche il titolo.

## Punto di arresto del 25 novembre 2026

La revisione è completa e il riferimento attivo è **v13**. In questa sessione sono stati esaminati i 2.193 articoli rimasti dopo la v8. La verifica finale ha aggiornato le assegnazioni di 34 articoli, consolidato 17 coppie di cluster di evento e applicato la decisione sugli annunci funebri. Gli articoli n. 4634 e 4646 condividono il solo topic delle modifiche brasiliane a visti e soggiorno.

| Stato | Articoli |
| --- | ---: |
| Assegnati a uno o più eventi | 8.090 |
| Assegnati solo a un topic | 163 |
| Esclusi dalla valutazione | 1.501 |
| Da rivedere | 0 |
| In attesa di una decisione | 0 |
| Totale | 9.754 |

La vista `scoring_pairs` contiene 3.768 coppie per gli eventi e 1.902 per i topic. Gli split `pilot` e `new` condividono alcuni topic. Il riferimento attivo e la copia v12 sono in `var/datasets/articles-benchmark-2026-11-19/`. I dettagli della verifica sono nel [registro delle decisioni](../var/datasets/articles-benchmark-2026-11-19/clustering-reference/casi-da-decidere.md).

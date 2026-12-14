---
name: media-observatory-dataviz
description: Use for any chart, view or data UI in Media Coverage Observatory (events, topics, coverage over time, outlets). Applies the product's measure policy, view catalog and data-integrity rules.
---

# Media Coverage Observatory: data visualization

Questa skill guida la progettazione e l'implementazione di **ogni grafico e vista dati** di
Media Coverage Observatory. Usala prima di scrivere codice per un grafico, scegliere un tipo
di grafico, una metrica, dei colori o il numero di elementi da mostrare, e prima di rivedere
una vista esistente.

L'interfaccia è **in inglese**: tutte le etichette, i titoli e i tooltip che scrivi nel codice
sono in inglese. Queste istruzioni sono in italiano.

## Il prodotto in 6 righe

- Sito pubblico, senza login. Raccoglie periodicamente articoli (oggi dall'API GNews).
- Raggruppa gli articoli in due livelli: **Event** (un fatto specifico, di breve durata) e
  **Topic** (un tema che raccoglie eventi collegati su giorni o settimane).
- Mostra **come cambia nel tempo la copertura nel corpus raccolto**. Non misura importanza,
  interesse del pubblico o veridicità.
- Il pubblico non conosce il clustering: ogni vista deve capirsi senza spiegazioni tecniche.
- Il clustering ha **recall basso**: una stessa storia è spesso divisa in più gruppi, quindi
  il conteggio di un gruppo è una **stima per difetto**.
- I dati sono un **campione** della sorgente, non tutte le notizie.

Contesto completo: `references/product-context.md`.

## Vincoli fermi (non negoziabili)

1. **Un giorno senza dati non è un giorno senza copertura.** Mai zero, mai interpolazione,
   mai una linea che attraversa il buco. Vedi `references/data-integrity.md`.
2. **Giorni e periodi in fuso Europe/Rome.** Il bucketing per giorno avviene nel backend in
   Europe/Rome; il frontend formatta sempre con `timeZone: 'Europe/Rome'`, mai il fuso del
   browser.
3. **Articoli simili di testate diverse contano separatamente.** Non deduplicare tra testate
   (agenzie riprese, testi quasi identici: sono articoli distinti).
4. **Niente testi generati automaticamente sui grafici** (didascalie, "insight", frasi
   riassuntive), **niente sentiment**, **niente classifiche "fastest growing" / "trending"**
   né badge equivalenti ("rising", "hot", frecce di crescita).
5. **Il campione non deve sembrare la totalità.** Mai "all news", "the media", "most covered
   story in the world". Si dice "articles collected", "in our sample".

## Politica delle misure (sintesi)

Dettagli e motivazioni: `references/measures.md`.

| Domanda | Misura predefinita | Perché |
|---|---|---|
| Confrontare gruppi (classifica del giorno, topic tra loro) | **Distinct outlets** (testate distinte), con articoli come valore secondario | Satura invece di frammentarsi: meno sensibile al recall basso e a una testata che pubblica molto |
| Andamento di **un** gruppo nel tempo | **Articles per day** (valore minimo) | La forma della serie è affidabile anche se il livello è sottostimato |
| Confrontare **più** topic nel tempo | **Articles per day** (valore minimo) in small multiples a scala condivisa (una riga per topic), con la striscia "Total articles collected" sotto e i weekend marcati | Il volume raccolto varia molto (weekend −35/40%): la striscia dà il contesto senza calcolare rapporti. La share è rinviata (decisione D2) |

Regole di comunicazione sempre attive:
- Nomi delle metriche: "Articles collected", "Outlets" ("Share of collected articles" è rinviata).
- Nei tooltip e nelle tabelle il conteggio di un gruppo si legge come minimo: **"at least 42
  articles"**. Il valore minimo è un concetto di prodotto, non una nota a piè di pagina.
- Niente rapporti calcolati tra gruppi ("2× more than…"), niente decimali sui conteggi,
  percentuali arrotondate all'intero (sotto l'1%: "<1%").
- Non sommare nel frontend i conteggi degli eventi per ottenere quello del topic: usa il
  valore del backend (un articolo non va contato due volte).

## Livello in primo piano: eventi per il giorno, topic per il periodo (deciso)

- **Un giorno → eventi**: la panoramica del giorno mostra i 5 eventi principali (ordinati per
  Outlets, a parità per articoli), ciascuno con il proprio topic come etichetta cliccabile,
  così due eventi della stessa storia si riconoscono senza unirli.
- **Più giorni → topic**: confronto nel tempo, elenco dei topic, pagina topic.
- Gli **eventi** spiegano i picchi di un topic (vista Peak & cause).
- **Categorie GNews**: non si usano nelle viste principali (le categorie sono dei flussi di
  raccolta, si sovrappongono e i loro volumi dipendono dalla raccolta). Mai confrontare
  volumi tra categorie.

Motivazioni e stato della decisione: `references/open-decisions.md`. Se il team ha deciso
diversamente, quel file è la fonte di verità: aggiornalo e segui lui.

## Catalogo delle viste (sintesi)

Specifiche complete, quantità iniziali e anti-pattern per vista: `references/views.md`.

| Vista | Forma | Elementi iniziali |
|---|---|---|
| Day overview | Barre orizzontali ordinate (eventi, con etichetta del topic); strip KPI del giorno; date picker con copertura dati | 5 eventi |
| Topics over time | **Small multiples** (deciso dic. 2026): una riga di colonne giornaliere per topic, scala x e y condivisa, nome sopra la riga; striscia del totale raccolto sotto. Heatmap solo per molti topic o periodi lunghi | 5 topic |
| Peak & cause | Barre giornaliere del topic + giorno selezionato → eventi che contribuiscono quel giorno, con marcatore "first seen" | Giorno di picco del range selezionato |
| Outlet distribution | Barre orizzontali ordinate + "Other (N outlets)" | 15 testate |
| Event detail | Istogramma per fascia oraria (tutte le testate) + dot timeline articoli × testata ordinata per primo articolo + tabella articoli | Tutti, paginati a 50 |
| Data status | Componente persistente: fonte, periodo coperto, ultimo aggiornamento (i buchi stanno nei grafici e in "Data and gaps") | Sempre visibile |

Forme escluse in tutto il prodotto: torte e donut con più di 3 fette, word cloud, treemap e
bubble pack per confrontare gruppi, streamgraph e stacked area di topic, grafici 3D, doppio
asse y, gauge, rainbow palette, mappe "di calore" con interpolazione sui giorni mancanti.

## Procedura per ogni grafico

1. **Identifica la domanda dell'utente** tra le cinque del prodotto (giorno, andamento,
   causa del picco, dettaglio fino agli articoli, provenienza dei dati). Se non ne serve
   nessuna, probabilmente il grafico non serve.
2. **Scegli livello e misura** con le due tabelle sopra. Scrivi nel codice, in un commento
   accanto alla definizione del grafico, livello e misura scelti.
3. **Scegli la forma** da `references/views.md`. Se la vista non è nel catalogo, parti dalla
   forma più semplice che risponde alla domanda (spesso una barra ordinata o una tabella).
4. **Gestisci i buchi e il giorno parziale** con i pattern di `references/data-integrity.md`
   prima di occuparti dello stile.
5. **Colore per ultimo** (regole sotto).
6. **Interazione**: tooltip su ogni marca, valore minimo esplicito, link al livello sotto.
7. **Accessibilità**: tabella alternativa, tastiera, identità mai affidata al solo colore.
8. **Renderizza e guarda** il risultato (screenshot) a 360px, 768px e 1280px, in tema chiaro
   e scuro.
9. **Passa la checklist** `references/checklist.md` prima di dichiarare finito.

## Struttura di lettura (decisa)

Ogni grafico o lista segue lo stesso ordine, per separare spiegazione e dato:
1. **Titolo breve** (`Events · <giorno>`, `Topics over time · <periodo>`): tipo di dato e quando,
   niente frasi.
2. **Spiegazione** (`explain` in `macros.html`): testo sullo sfondo normale della pagina, sopra
   il grafico, sempre visibile, senza icone decorative; una o due frasi su cosa si legge. I dettagli sul
   metodo (recall, buchi, campione) vanno nel bottoncino info, visibile al passaggio del mouse,
   al focus o al tocco. Anche stato del giorno, KPI, legenda, "View as table" e controlli delle
   liste stanno fuori dal box.
3. **Box del grafico** (`chart-box`): superficie bianca con **solo il grafico** (barre con le loro
   etichette, grafico a linee, timeline, tabelle di dati). Niente testi di spiegazione dentro.

Nomi: i **topic** si mostrano con i loro tag (max 3, `short_topic`) e il titolo completo nel
`title`; gli **eventi** sempre con il titolo completo, mai troncato. Si mantiene "at least".
Nelle barre il numero della misura principale sta grande a sinistra della barra, la misura
secondaria piccola a destra. Negli small multiples dei topic ogni topic ha un colore categoriale
(5 slot validati, `--viz-cat-0..4`) che si ripete accanto al suo nome nella tabella dei topic;
con anche una forma di marcatore propria, perché la palette non regge il confronto tra tutte le coppie.

## Colore e marche

- Di default le barre sono **neutre** (un solo colore); l'accento serve solo per selezione o
  evidenza attiva dell'utente.
- Il colore categoriale si usa solo dove servono identità multiple (confronto di topic): al
  massimo 8 colori, in **ordine fisso**, e il colore **segue il topic**, non la sua posizione.
  Un topic mantiene il suo colore tra le viste per tutta la sessione: nella panoramica
  `charts.js` (`topicSlots`) ricorda in sessionStorage topic → slot; i topic già visti
  riprendono il loro slot se libero, i nuovi prendono gli slot liberi.
- Sequenziale (heatmap): una sola tinta, dal chiaro allo scuro. Nessun colore per lo zero
  diverso dalla scala; il **no data** ha una texture (tratteggio), non un colore della scala.
- I colori di stato (warning per "data gap", "partial day") sono riservati e vanno sempre con
  icona + testo.
- Valida contrasto e distinguibilità per daltonici con uno strumento (es. un validatore di
  palette o un simulatore CVD); non decidere a occhio. Target: contrasto testo ≥ 4.5:1,
  marche ≥ 3:1 sulla superficie, sia in chiaro sia in scuro.
- Marche sottili: linee 2px, barre con piccolo arrotondamento solo all'estremità dati,
  griglia e assi recessivi, etichette dirette selettive (mai un numero su ogni punto).

## Scelta della libreria

Deciso: **Observable Plot**, incluso come file statico in `observatory/static/vendor/`
(con versione e licenza, senza fase di build), dentro i template Flask/Jinja esistenti.
Usa D3 solo per i pezzi che Plot non copre. Non introdurre altre librerie di grafici.

## Quando aggiornare questa skill

Se una decisione aperta viene chiusa (livello, misura, set di grafici, numero di elementi),
aggiorna `references/open-decisions.md` e, se cambia una regola, il riepilogo qui sopra.

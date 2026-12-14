# Catalogo delle viste

Ogni vista indica: domanda a cui risponde, livello, misura, forma, elementi iniziali,
interazioni, forme da evitare. Le quantità iniziali sono proposte (vedi open-decisions.md).

Regola generale per "quanti elementi": la vista iniziale mostra quanto si legge senza
scorrere su un laptop (~10 righe ordinate, ~5 serie), poi "Show more" / "Show all N".
Mostra sempre il totale nascosto: "Showing 10 of 37 topics".

---

## 1. Day overview — "Di cosa si parla in questo giorno?"

- **Livello**: eventi (decisione D1). Ogni evento porta il suo topic come etichetta
  cliccabile, così due eventi della stessa storia si riconoscono.
- **Misura**: Outlets (barra), a parità articoli; articoli come testo secondario.
- **Forma**: lista a barre orizzontali ordinate per Outlets decrescente.
  - Ogni riga: nome dell'evento · etichetta del topic · barra · "23 outlets · at least 41
    articles".
- **In testa alla vista**: strip KPI del giorno, 3 numeri, senza grafico:
  "812 articles collected · 164 outlets · 37 events with 2+ outlets" (formulazione da
  verificare sui dati). Più l'indicatore di stato del giorno (complete / partial / no data).
- **Elementi iniziali**: 5 eventi, poi "Show 10" / "Show all".
- **Interazioni**: date picker con stato dei giorni (vedi data-integrity), frecce giorno
  precedente/successivo, click sull'etichetta del topic → pagina topic, click sull'evento → event detail.
- **Evita**: treemap, bubble chart, word cloud, torta (aree difficili da confrontare e
  aspetto "da totale"); numerazione "#1, #2" in grande (sembra una classifica di importanza).

## 2. Topics over time — "Come evolvono i temi?"

- **Livello**: topic.
- **Misura**: Articles per day ("at least"), con la striscia "Total articles collected" sotto
  (stessa scala x, scala y propria, grigio) e i weekend marcati sull'asse. Share rinviata (D2).
- **Forma A — small multiples (decisa e in uso dal 14 dicembre 2026, sostituisce la C)**:
  - Una riga di colonne giornaliere per topic, una sotto l'altra a tutta larghezza, **stessa
    scala x e y** per tutte; i giorni sono allineati tra le righe e con la striscia "All
    articles collected" sotto. Ogni riga etichetta solo 0 e il massimo della scala comune.
  - Ordine delle righe: per Outlets nel periodo, decrescente (stabile, non per crescita).
  - Nome del topic sopra la sua riga (link alla pagina topic) con simbolo e colore della
    sessione e i totali del periodo ("at least N articles · M outlets"); niente legenda.
  - Giorni parziali: colonna chiara con bordo tratteggiato; giorni senza dati tratteggiati.
  - Motivo (slide "Multiple lines visual", Data visualization p. 110–113): le linee
    sovrapposte con legenda si intrecciano e costringono a decodificare colori e marcatori;
    gli small multiples a scala condivisa si leggono riga per riga e restano confrontabili.
- **Forma B — heatmap topic × giorno** (più di 8 topic o periodi > 60 giorni):
  - Righe = topic, colonne = giorni, colore sequenziale a una tinta = articoli al giorno.
  - Celle No data tratteggiate; legenda con scala e voce "No data".
  - Ordine righe: per prima attività (cronologico) o per Outlets nel periodo; selezionabile.
- **Forma C — linee sovrapposte (usata fino al 13 dicembre 2026, sostituita dalla A)**: una linea per topic,
  **un punto al giorno** (i conteggi orari sono troppo piccoli e diventerebbero rumore),
  **scala condivisa in articoli "at least"** (scelta A: niente indicizzazione al picco).
  - Segmenti diritti, **niente smoothing** (sposta i picchi e inventa valori); un marcatore
    per giorno con **forma diversa per topic** (cerchio, quadrato, triangolo, rombo, croce),
    così l'identità non dipende solo dal colore.
  - Giorno senza dati: la linea si interrompe e il giorno è tratteggiato sullo sfondo. Giorno
    parziale (oggi compreso): segmento tratteggiato e marcatore vuoto.
  - **Nomi solo nella legenda** sopra il grafico (decisione del team: niente etichette sulle
    linee); legenda con linea + marcatore + nome breve (tag), titolo completo nel tooltip.
  - Passando su un punto o su un nome della legenda il topic resta pieno e gli altri sbiadiscono;
    il tooltip elenca i valori di tutti e cinque i topic in quel giorno.
  - Sotto, la striscia "All articles collected" con stessa x e scala propria (mai secondo asse).
- **Elementi iniziali**: 5 topic (i primi per Outlets nel periodo), ricalcolati per ogni
  periodo. Nella panoramica il periodo si sceglie **nella sezione dei topic, indipendente dal
  giorno degli eventi**: preset 7 / 14 / 30, "Custom" (N giorni fino a una data) e frecce che
  spostano il periodo di un giorno (parametri `end` e `days`, predefinito 7 giorni fino a oggi).
  Il giorno degli eventi si sceglie nell'intestazione degli eventi. Niente barra di filtri in
  alto e niente filtro per testata nella panoramica.
- **Interazioni**: selettore periodo (7 / 30 / 90 giorni / custom), aggiungi/rimuovi topic,
  crosshair con tooltip per giorno, click su un giorno → Peak & cause di quel topic.
- **Evita**: streamgraph e stacked area (implicano un totale che non esiste, i topic non
  sommano al corpus, le fasce centrali sono illeggibili); doppio asse y; più di 8 linee in un
  grafico; smoothing.

## 3. Peak & cause — "Cosa ha causato l'aumento?"

- **Livello**: un topic → i suoi eventi.
- **Misura**: Articles per day (minimo), con strip "Total articles collected" sotto se il
  volume di raccolta varia molto nel periodo.
- **Forma**:
  1. In alto: colonne giornaliere del topic nel periodo. Il giorno selezionato è evidenziato
     con il colore accento, gli altri neutri.
  2. Sotto: per il giorno selezionato, barre orizzontali degli **eventi del topic** ordinate
     per articoli in quel giorno. Accanto a ogni evento: "First seen: 6 Dec". Gli eventi la
     cui prima attività coincide con il giorno selezionato hanno un marcatore testuale
     "New on this day" (fatto verificabile, non un giudizio).
  3. Opzionale: per ciascun evento, una mini-serie (sparkline) nel periodo, stessa scala.
- **Giorno selezionato predefinito**: il giorno con più articoli del topic nel range, esclusi
  i giorni parziali; etichetta neutra "Highest day in this range".
- **Interazioni**: click su qualsiasi colonna per cambiare giorno; tastiera ← →.
- **Evita**: rilevamento automatico di "spike" con badge, frecce o percentuali di crescita;
  testi del tipo "Coverage surged because…"; colonne impilate per evento (troppi colori,
  eventi frammentati).

## 4. Outlet distribution — "Chi ne ha scritto?"

- **Livello**: un topic o un evento, in un periodo.
- **Misura**: articoli per testata.
- **Forma**: barre orizzontali ordinate, 15 testate + riga "Other (42 outlets, 63 articles)".
  Sopra: "Covered by at least 57 outlets".
- **Interazioni**: "Show all outlets" apre la tabella completa ordinabile; click su una testata
  → articoli di quella testata nel gruppo.
- **Evita**: torte e donut; mappe geografiche se non c'è un dato di paese affidabile; loghi
  delle testate al posto dei nomi.

## 5. Event detail — "Fammi vedere gli articoli"

- **Livello**: evento (o topic filtrato).
- **Forma**:
  1. Header: nome dell'evento, "Active from 5 Dec to 9 Dec", "at least 41 articles from 23
     outlets", topic di appartenenza (link).
  2. Timeline (dal 14 dicembre 2026):
     - Sopra, istogramma degli articoli di **tutte** le testate per fascia oraria (1, 2, 3, 6,
       12 o 24 ore secondo la durata, fasce allineate alla mezzanotte di Roma): mostra quando
       la storia è stata coperta di più, anche dove i punti si sovrappongono (istogramma
       marginale, slide "Scatterplots with histograms").
     - Sotto, dot timeline: righe = testate (prime 15 per articoli) **ordinate per primo
       articolo**, così si legge l'ordine in cui le testate hanno ripreso la storia; dopo il
       nome il numero di articoli della testata. Punti semitrasparenti (le sovrapposizioni
       risultano più scure); hover → titolo + testata + ora; click → articolo in nuova scheda.
     - Giorni senza dati tratteggiati in entrambe le parti; fasce dei giorni parziali più chiare.
  3. Tabella articoli: Published (Rome time) · Outlet · Title (link originale, `rel="noopener
     noreferrer"`, `target="_blank"`). Ordinabile, paginata a 50.
- **Evita**: anteprime con testo dell'articolo copiato; riassunti generati.

## 6. Data status — "Da dove vengono questi dati?"

Specifica completa in data-integrity.md. Non è un grafico ma è parte di ogni vista.

---

## Elementi comuni a tutte le viste

- Titolo del grafico come domanda o descrizione neutra ("Topics by number of outlets, Mon 7
  Dec"), mai una conclusione ("Elections dominate the news").
- Sottotitolo con misura e periodo: "Outlets with at least one article · Rome time".
- Tabella alternativa ("View as table") per ogni grafico.
- Stati: loading (skeleton della forma, non spinner), empty (con motivo: "No data collected"
  vs "No articles in this topic on this day"), error.
- Responsive: sotto i 600px le small multiples vanno a una colonna; la dot timeline diventa
  la sola tabella; le barre orizzontali restano (sono già adatte al mobile).

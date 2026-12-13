# Integrità dei dati: buchi, giorno parziale, fuso, campione

## Tre stati di un giorno (mai confonderli)

| Stato | Significato | Rappresentazione |
|---|---|---|
| **Covered** | Acquisizione avvenuta, il gruppo ha N ≥ 1 articoli | Marca normale |
| **Zero** | Acquisizione avvenuta, il gruppo ha 0 articoli | Nessuna barra / linea a zero (lo zero è un dato vero) |
| **No data** | Nessuna acquisizione in quel giorno (o in parte di esso) | Banda tratteggiata a tutta altezza dietro il grafico + etichetta "No data" nel tooltip |

Regole:
- Nella serie, i giorni **No data** sono `null`, non `0`. Verifica il tipo prima di passare i
  dati alla libreria: molte librerie convertono `undefined`/`null` in zero o li uniscono.
- Le linee si **interrompono** sui buchi (segmenti separati). Mai collegare i punti attraverso
  un buco, mai interpolare, mai media mobile che attraversa un buco.
- Nelle heatmap la cella No data ha una texture (tratteggio diagonale) su fondo neutro, e
  nella legenda c'è una voce "No data" con la stessa texture.
- Le aggregazioni di periodo (es. "articles in the last 7 days") che includono giorni No data
  lo dicono: "7 days, 1 without data". Non riscalare per compensare.
- Acquisizione parziale in un giorno (es. alcune ore mancanti): se il backend lo espone,
  trattala come "Partial data" (stesso tratteggio, più leggero, con testo dedicato).

## Il giorno in corso

Il giorno corrente è incompleto fino a mezzanotte (Europe/Rome) e fino all'ultimo
aggiornamento.
- Marca "Today (partial)" sull'asse; barra o punto con riempimento più leggero o bordo
  tratteggiato; tooltip con "Updated at 10:40 (Rome time)".
- Non scegliere il giorno in corso come "giorno di picco" predefinito.
- La panoramica del giorno, aperta su oggi, mostra in evidenza l'ora dell'ultimo
  aggiornamento.

## Fuso orario Europe/Rome

- Il bucketing per giorno è fatto nel backend in Europe/Rome. Il frontend **non ricalcola** i
  giorni dai timestamp.
- Formattazione: sempre `Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Rome', ... })` o
  equivalente della libreria; mai `new Date().getDate()` o metodi che usano il fuso del
  browser.
- Le date "giorno" (YYYY-MM-DD) vanno trattate come date di calendario, non come istanti:
  non fare `new Date('2026-12-07')` (diventa UTC midnight e può slittare di un giorno).
- Indica il fuso dove serve leggerlo: "Days in Rome time (CET/CEST)" nella nota di lettura e
  nei timestamp di aggiornamento ("Updated 8 Dec, 10:40 Rome time").
- I giorni del cambio d'ora hanno 23 o 25 ore: non normalizzare per ora.

## Campione, non totalità

- Wording consentito: "articles collected", "in our sample", "outlets in our sample",
  "coverage in the collected articles".
- Wording vietato: "all news", "every article", "the media covered…", "most covered story",
  "the world is talking about", "trending", "viral".
- Nel componente Data status c'è sempre la frase statica: "Articles are a sample collected
  from GNews; they are not all news published."

## Componente Data status (sempre presente)

Visibile in ogni pagina con grafici (header o footer fisso della vista), con:
- Source: GNews API (nome della fonte, aggiornabile).
- Period covered: prima e ultima data con dati.
- Last successful update: data e ora, Europe/Rome.
- Gaps: non più nella barra (la riga "This view" è stata tolta su richiesta, dicembre 2026):
  i buchi si vedono nei grafici (giorni tratteggiati, giorni parziali) e nella pagina
  "Data and gaps", raggiungibile dalla navigazione.
- Se l'ultimo aggiornamento è più vecchio dell'intervallo di raccolta atteso: stato warning
  con icona + testo "Data may be out of date", mai solo colore.

## Date picker

- Il calendario mostra lo stato di ogni giorno: con dati, senza dati (tratteggio, comunque
  selezionabile), futuro (disabilitato).
- Aprendo un giorno senza dati la pagina dice "No data was collected on this day", non
  "Nothing was covered".

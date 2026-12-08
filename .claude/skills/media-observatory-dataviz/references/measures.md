# Politica delle misure

## Il problema

Il conteggio degli articoli è la misura più intuitiva, ma con un clustering a recall basso
ogni gruppo contiene solo una parte degli articoli della sua storia. Conseguenze:

- Il **livello** di un gruppo è sottostimato (è un minimo).
- Il **confronto tra gruppi** è distorto: una storia frammentata in 4 gruppi sembra meno
  coperta di una rimasta in un gruppo solo.
- La **forma nel tempo** di un singolo gruppo resta abbastanza affidabile, perché la
  sottostima è simile da un giorno all'altro.
- Il **volume totale raccolto** varia da giorno a giorno per ragioni di acquisizione: un
  aumento assoluto può essere solo "più articoli raccolti", non "più copertura".

## Le tre misure e quando usarle

### 1. Distinct outlets ("Outlets") — confronto tra gruppi

Numero di testate diverse che hanno almeno un articolo nel gruppo, nel periodo.

- Uso: ordinare e confrontare topic o eventi nella panoramica del giorno e nelle classifiche
  di periodo.
- Perché: se una storia è divisa in più gruppi, le testate principali tendono a comparire in
  ciascuno, quindi la misura si "divide" meno degli articoli. Inoltre non premia una singola
  testata che pubblica molti pezzi sullo stesso fatto.
- Etichetta: "Outlets". Tooltip: "Covered by at least 23 outlets · at least 41 articles".
- Gli articoli restano visibili come valore secondario (testo accanto alla barra, tooltip).

### 2. Articles per day — un singolo gruppo nel tempo

- Uso: dettaglio di un topic o di un evento, vista "Peak & cause".
- Etichetta asse: "Articles collected per day". Tooltip: "At least 18 articles collected on
  Mon 7 Dec".
- Quando la vista copre giorni con volume di raccolta molto diverso, aggiungi sotto il
  grafico una strip sottile "Total articles collected" (stessa scala temporale, scala y
  propria, in grigio): permette di distinguere un picco della storia da un picco di raccolta.
  È un secondo grafico allineato, **non** un secondo asse y.

### 3. Share of the day's collected articles — più topic nel tempo

`share(topic, day) = articoli del topic nel giorno / articoli raccolti nel giorno`

- Uso: confronto di più topic nel tempo (small multiples, heatmap).
- Perché: neutralizza le variazioni di volume della raccolta. Il numeratore resta
  sottostimato, quindi la share è anch'essa un minimo, ma i confronti tra giorni diventano
  onesti.
- Etichetta: "Share of collected articles". Tooltip: "At least 4% of articles collected on
  Mon 7 Dec (at least 31 of 812)".
- Richiede il totale giornaliero del corpus (vedi product-context).
- Offri un toggle "Share / Articles" solo se serve davvero; default: Share.

## Come comunicare che il valore è un minimo

Fai tutte queste cose, non una sola:
1. **Linguaggio**: "at least N" nei tooltip e nelle tabelle; metriche chiamate "collected".
2. **Una nota "How to read these numbers"**, una sola volta per pagina, vicino al primo
   grafico, con un link alla pagina About/Methodology. Testo statico scritto dal team, non
   generato.
3. **Niente precisione falsa**: interi per i conteggi, percentuali intere, assi con tick
   arrotondati.
4. **Niente confronti numerici calcolati** tra gruppi (rapporti, differenze percentuali,
   "x more than").
5. **Niente totali sommati nel frontend** tra gruppi diversi.

Da evitare come segnale di "minimo": barre di errore o intervalli inventati (non abbiamo una
stima dell'errore), barre sfumate verso l'alto, simboli "+" sull'asse. Sembrano precisi e
non lo sono.

## Classifiche e valori relativi

- Le classifiche per testate distinte vanno bene; mostrale con i valori, non come rank nudi.
- Non mostrare variazioni di posizione ("↑3") né ordinamenti per crescita: equivalgono a una
  classifica "fastest growing", che è vietata.
- Il rank di un topic nel tempo (bump chart) non è nel set iniziale: con topic che appaiono e
  scompaiono diventa illeggibile e suggerisce una gara.

## Conteggio degli articoli

- Un articolo identico (stesso URL) va contato una volta.
- Articoli simili o ripresi da agenzia su testate diverse: articoli distinti, contano
  separatamente.
- Il conteggio di un topic viene dal backend; non sommare quelli degli eventi.

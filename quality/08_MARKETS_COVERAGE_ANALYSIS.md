# Copertura e mercati: risultato ufficiale

> **In aggiornamento.** Questo resoconto descrive il primo calcolo sulle 31 sedute dal 21 ottobre. Con la decisione 7 del [protocollo](07_MARKETS_COVERAGE_PROTOCOL.md) lo storico è stato esteso al 9 settembre e l'analisi è una sola, quella estesa. Il resoconto sarà riscritto con i nuovi numeri.

**Dati fino all'8 dicembre 2026.** Il metodo e le decisioni sono nel [protocollo](07_MARKETS_COVERAGE_PROTOCOL.md). I numeri vengono da `markets-report` (file `report-2026-12-08.json` sul server, fuori dal repository). I grafici sono nella pagina `/markets`.

## In breve

Nelle 34 sedute dal 21 ottobre all'8 dicembre 2026, per 8 aziende del Dow Jones, **i giorni con una copertura GNews più alta del solito non hanno avuto movimenti del titolo più ampi del solito**, al netto del mercato (SPY).

- La correlazione dello stesso giorno (H1) è praticamente nulla: **0,01**, con intervallo al 95% da −0,07 a 0,09.
- L'intervallo esclude un legame positivo superiore a circa 0,1. Un'associazione forte, in questo periodo e per queste aziende, è quindi improbabile. Un legame debole non si può escludere.
- Lo stesso vale togliendo i giorni delle trimestrali, togliendo Microsoft o tenendo solo le 5 aziende più pulite.
- Nessuna delle altre ipotesi (H2–H4) dà un risultato chiaro.

Lo studio misura un'associazione, non una causa, e non fa previsioni.

## Dati

| Voce | Valore |
| --- | --- |
| Aziende | AAPL, AMZN, BA, DIS, GOOGL, MCD, MSFT, NKE |
| Sedute analizzate | 34 (21 ottobre – 8 dicembre 2026) |
| Finestre di notizie | 272 su 272: 125 complete, 147 con più di 25 articoli (si usa il totale dichiarato da GNews), 0 mancanti |
| Coppie azienda-giorno per H1 | 272 |
| Giorni di trimestrale (comunicato) | 7 |
| Picchi di copertura (z > 2) | 12, di cui 10 fuori dai giorni di trimestrale |

## Le quattro ipotesi

Correlazione di Spearman fra copertura anomala e movimento anomalo. Intervalli al 95% con bootstrap a blocchi di 5 giorni. `q` è il valore corretto con Benjamini–Hochberg sulle quattro ipotesi.

| Ipotesi | Cosa misura | Tutti i giorni | Senza trimestrali | q | Esito |
| --- | --- | --- | --- | --- | --- |
| **H1** | Copertura e ampiezza del movimento, stesso giorno | 0,01 (−0,07; 0,09) | −0,02 (−0,11; 0,07) | 0,92 | Nessun legame |
| H2 | Copertura di oggi, movimento di domani | −0,07 (−0,20; 0,05) | −0,08 (−0,20; 0,04) | 0,47 | Non chiaro |
| H3 | Movimento di oggi, copertura di domani | −0,07 (−0,23; 0,09) | −0,09 (−0,26; 0,07) | 0,47 | Non chiaro |
| H4 | Copertura e direzione del movimento | −0,04 (−0,19; 0,06) | −0,04 (−0,20; 0,06) | 0,47 | Non chiaro |

**Come leggerlo.**

- **H1.** Il risultato principale è nullo e preciso abbastanza da escludere un legame moderato.
- **H2.** Ce lo aspettavamo debole: le finestre vanno da una chiusura all'altra e le grandi aziende reagiscono in fretta.
- **H3.** Non c'è segno che la stampa insegua i movimenti del giorno prima.
- **H4.** Le due spiegazioni opposte, la stampa che privilegia le cattive notizie e l'attenzione che spinge gli acquisti, non lasciano una direzione prevalente.

### Regressione

Ampiezza del movimento anomalo, in punti percentuali, spiegata dalla copertura anomala dello stesso giorno e del giorno prima. Sono esclusi i giorni di trimestrale. La regressione ha effetti fissi per azienda ed errori standard raggruppati per giorno (258 osservazioni, 34 giorni).

| Variabile | Coefficiente | Errore standard | p |
| --- | --- | --- | --- |
| Copertura anomala, stesso giorno | −0,04 | 0,06 | 0,55 |
| Copertura anomala, giorno prima | −0,08 | 0,06 | 0,23 |

Un'unità di copertura anomala (una deviazione standard in più del solito) non si accompagna a movimenti più ampi. Il risultato è coerente con H1 e H2.

### Testate distinte

Misurando la copertura con il numero di testate diverse invece che con il numero di articoli, H1 vale −0,03 (−0,10; 0,07). Il risultato non dipende quindi da poche testate che pubblicano molti articoli.

## Giorni di picco

Movimento anomalo medio intorno ai giorni di picco di copertura, confrontato con i giorni di copertura normale (|z| ≤ 1). Sono esclusi i giorni di trimestrale (10 picchi).

| Giorno rispetto al picco | Ampiezza, picchi | Ampiezza, giorni normali | Direzione, picchi | Direzione, giorni normali |
| --- | --- | --- | --- | --- |
| 2 giorni prima | 1,86% (1,35; 2,48) | 1,50% (1,31; 1,81) | −0,47% | −0,01% |
| 1 giorno prima | 1,49% (0,89; 2,34) | 1,42% (1,23; 1,64) | +0,63% | +0,07% |
| **Giorno del picco** | **0,79% (0,46; 1,29)** | **1,45% (1,29; 1,64)** | **+0,73% (0,34; 1,24)** | **+0,07%** |
| 1 giorno dopo | 0,93% (0,60; 1,61) | 1,68% (1,46; 2,06) | −0,24% | +0,10% |
| 2 giorni dopo | 0,89% (0,63; 1,11) | 1,60% (1,48; 1,82) | +0,31% | +0,15% |

Nei 10 giorni di picco, fuori dalle trimestrali, il titolo si è mosso **meno** del solito e ha fatto leggermente meglio del mercato. È l'opposto di quanto avrebbe suggerito H1. Con 10 picchi però il risultato dipende da pochi episodi, e questa analisi non era fra le ipotesi principali: è un'indicazione da verificare con più dati, non una conclusione.

Includendo le trimestrali (12 picchi), il giorno del picco ha un movimento medio dell'1,78%, con un intervallo molto largo (0,59; 3,86). I giorni dei risultati sono quelli in cui notizie e prezzo si muovono insieme. Per questo il protocollo li tratta a parte.

## Ritardi da −2 a +2

Correlazioni fra la copertura anomala del giorno `t` e il movimento del giorno `t + k`. Un `k` negativo significa che il movimento viene prima della notizia.

| k | Ampiezza, tutti i giorni | Ampiezza, senza trimestrali | Direzione, tutti i giorni |
| --- | --- | --- | --- |
| −2 | 0,06 (−0,02; 0,12) | 0,11 (0,01; 0,20) | 0,12 (−0,01; 0,27) |
| −1 | −0,07 (−0,23; 0,09) | −0,09 (−0,26; 0,07) | −0,05 (−0,24; 0,14) |
| 0 | 0,01 (−0,07; 0,09) | −0,02 (−0,11; 0,07) | −0,04 (−0,19; 0,06) |
| +1 | −0,07 (−0,20; 0,05) | −0,08 (−0,20; 0,04) | −0,05 (−0,15; 0,08) |
| +2 | −0,02 (−0,20; 0,18) | 0,00 (−0,20; 0,20) | 0,04 (−0,09; 0,14) |

L'unico intervallo che non comprende lo zero è a `k = −2` senza trimestrali: un movimento ampio due giorni prima di un aumento della copertura. Su 20 correlazioni non corrette per test multipli, uno o due intervalli fuori dallo zero sono attesi anche per caso. Va letto come esplorativo.

## Per azienda

Correlazione H1 per singola azienda (34 giorni ciascuna). Questi risultati sono solo illustrativi.

| Azienda | Stima | Intervallo | q |
| --- | --- | --- | --- |
| AAPL | 0,17 | (−0,24; 0,45) | 0,70 |
| AMZN | −0,21 | (−0,52; 0,02) | 0,30 |
| BA | 0,04 | (−0,23; 0,44) | 0,78 |
| DIS | 0,00 | (−0,41; 0,30) | 0,82 |
| GOOGL | 0,31 | (0,01; 0,63) | 0,30 |
| MCD | −0,09 | (−0,48; 0,44) | 0,86 |
| MSFT | −0,16 | (−0,43; 0,09) | 0,42 |
| NKE | 0,03 | (−0,23; 0,28) | 0,82 |

Alphabet ha l'unico intervallo sopra lo zero, ma dopo la correzione per gli 8 confronti (q = 0,30) non è significativa. Le stime vanno da −0,21 a 0,31 e si compensano nel risultato complessivo.

## Analisi di sensibilità

| Variante | Aziende | Coppie | H1 | H1 senza trimestrali |
| --- | --- | --- | --- | --- |
| **Principale** | 8 | 272 | 0,01 (−0,07; 0,09) | −0,02 (−0,11; 0,07) |
| Senza Microsoft | 7 | 238 | 0,04 (−0,06; 0,13) | 0,00 (−0,10; 0,11) |
| Soglia di pertinenza al 15% | 5 | 170 | 0,05 (−0,11; 0,20) | 0,00 (−0,15; 0,16) |

La conclusione non cambia togliendo Microsoft (decisione 6) né restringendo la soglia di pertinenza. Anche H2–H4 restano non chiare in tutte le varianti.

## Limiti

- **Periodo breve.** 34 sedute e 8 aziende. L'intervallo di H1 esclude un legame moderato, non uno debole.
- **Aziende molto grandi e molto seguite.** Per loro le notizie importanti vengono incorporate nel prezzo in fretta. Il risultato non si estende ad aziende più piccole.
- **Misura della copertura.** GNews restituisce un campione di notizie in inglese e `totalArticles` è una stima. La ricerca per nome può includere articoli non pertinenti: la revisione ne ha tollerati fino al 20%.
- **Finestre giornaliere.** La finestra va da chiusura a chiusura. Le notizie del fine settimana cadono nella finestra del lunedì, che è più lunga.
- **Pochi picchi.** Il confronto fra giorni di picco e giorni normali si basa su 10 episodi.
- **Selezione delle aziende.** Con soglie diverse le aziende cambiano. Le varianti calcolate (senza Microsoft, soglia al 15%) danno lo stesso quadro. La variante con soglia al 25% non è stata calcolata.

## Prossimi passi

- L'aggiornamento giornaliero continua: i risultati dopo l'8 dicembre sono provvisori e si leggono nella pagina `/markets`. Con più sedute gli intervalli si restringono e il confronto sui giorni di picco diventa più solido.

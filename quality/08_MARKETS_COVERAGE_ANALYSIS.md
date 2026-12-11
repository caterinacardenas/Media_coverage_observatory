# Copertura e mercati: risultato ufficiale

**Dati dal 9 settembre all'8 dicembre 2026.** Il metodo e le decisioni sono nel [protocollo](07_MARKETS_COVERAGE_PROTOCOL.md). I numeri vengono da `markets-report` (file `report-esteso-2026-12-08.json` sul server, fuori dal repository). I grafici sono nella pagina `/markets`, che dopo l'8 dicembre mostra il risultato provvisorio aggiornato ogni sera.

## In breve

Nelle 64 sedute dal 9 settembre all'8 dicembre 2026, per 8 aziende del Dow Jones, **i giorni con una copertura GNews più alta del solito non hanno avuto movimenti del titolo più ampi del solito**, al netto del mercato (SPY).

- La correlazione dello stesso giorno (H1) è nulla: **0,00**, con intervallo al 95% da −0,06 a 0,07.
- L'intervallo esclude un legame positivo superiore a circa 0,07. Un'associazione apprezzabile, in questo periodo e per queste aziende, è quindi improbabile. Un legame molto debole non si può escludere.
- Il risultato non cambia togliendo i giorni delle trimestrali, togliendo Microsoft o tenendo solo le 5 aziende più pulite.
- Nessuna delle altre ipotesi (H2–H4) dà un risultato chiaro.

Lo studio misura un'associazione, non una causa, e non fa previsioni.

## Dati

| Voce | Valore |
| --- | --- |
| Aziende | AAPL, AMZN, BA, DIS, GOOGL, MCD, MSFT, NKE |
| Sedute analizzate | 64 (9 settembre – 8 dicembre 2026) |
| Base per la prima copertura anomala | 20 sedute (11 agosto – 8 settembre), fuori dall'analisi |
| Finestre di notizie analizzate | 512 su 512: 234 complete, 278 con più di 25 articoli (si usa il totale dichiarato da GNews), 0 mancanti |
| Coppie azienda-giorno per H1 | 512 |
| Giorni di trimestrale (comunicato) | 8 |
| Picchi di copertura (z > 2) | 23, di cui 21 fuori dai giorni di trimestrale |

Lo storico è stato esteso il 10 dicembre (decisione 7 del protocollo). Questa è l'unica analisi: sostituisce il primo calcolo sulle 31 sedute dal 21 ottobre.

## Le quattro ipotesi

Correlazione di Spearman fra copertura anomala e movimento anomalo. Intervalli al 95% con bootstrap a blocchi di 5 giorni. `q` è il valore corretto con Benjamini–Hochberg sulle quattro ipotesi.

| Ipotesi | Cosa misura | Tutti i giorni | Senza trimestrali | q | Esito |
| --- | --- | --- | --- | --- | --- |
| **H1** | Copertura e ampiezza del movimento, stesso giorno | 0,00 (−0,06; 0,07) | −0,02 (−0,09; 0,05) | 0,91 | Nessun legame |
| H2 | Copertura di oggi, movimento di domani | −0,03 (−0,11; 0,04) | −0,04 (−0,12; 0,02) | 0,75 | Non chiaro |
| H3 | Movimento di oggi, copertura di domani | −0,03 (−0,13; 0,07) | −0,05 (−0,16; 0,06) | 0,75 | Non chiaro |
| H4 | Copertura e direzione del movimento | −0,06 (−0,15; 0,01) | −0,05 (−0,16; 0,02) | 0,38 | Non chiaro |

**Come leggerlo.**

- **H1.** Il risultato principale è nullo e preciso: l'intervallo è largo circa ±0,06.
- **H2.** Le notizie non anticipano movimenti più ampi il giorno dopo. Ce lo aspettavamo: le finestre vanno da una chiusura all'altra e le grandi aziende reagiscono in fretta.
- **H3.** Non c'è segno che la stampa insegua i movimenti del giorno prima.
- **H4.** La stima è leggermente negativa: nei giorni con più notizie i titoli hanno fatto un po' peggio del mercato. Sarebbe la direzione attesa se la stampa privilegia le cattive notizie. L'intervallo però comprende lo zero e, dopo la correzione per le quattro ipotesi, il risultato non è significativo (q = 0,38). Il confronto sui giorni di picco, più sotto, va nella direzione opposta. Non c'è quindi una direzione prevalente.

### Regressione

Ampiezza del movimento anomalo, in punti percentuali, spiegata dalla copertura anomala dello stesso giorno e del giorno prima. Sono esclusi i giorni di trimestrale. La regressione ha effetti fissi per azienda ed errori standard raggruppati per giorno (496 osservazioni, 64 giorni).

| Variabile | Coefficiente | Errore standard | p |
| --- | --- | --- | --- |
| Copertura anomala, stesso giorno | −0,01 | 0,04 | 0,75 |
| Copertura anomala, giorno prima | −0,02 | 0,05 | 0,71 |

Una deviazione standard di copertura in più del solito non si accompagna a movimenti più ampi, né lo stesso giorno né il giorno dopo. Il risultato è coerente con H1 e H2.

### Testate distinte

Misurando la copertura con il numero di testate diverse invece che con il numero di articoli, H1 vale −0,02 (−0,06; 0,06). Il risultato non dipende quindi da poche testate che pubblicano molti articoli.

## Giorni di picco

Movimento anomalo medio intorno ai giorni di picco di copertura, confrontato con i giorni di copertura normale (|z| ≤ 1). Sono esclusi i giorni di trimestrale (21 picchi).

| Giorno rispetto al picco | Ampiezza, picchi | Ampiezza, giorni normali | Direzione, picchi | Direzione, giorni normali |
| --- | --- | --- | --- | --- |
| 2 giorni prima | 1,72% (1,20; 2,30) | 1,23% (1,05; 1,44) | −0,32% | +0,05% |
| 1 giorno prima | 1,45% (0,93; 2,12) | 1,22% (1,05; 1,38) | +0,44% | +0,01% |
| **Giorno del picco** | **0,84% (0,53; 1,08)** | **1,21% (1,02; 1,38)** | **+0,37% (−0,24; 0,73)** | **+0,01%** |
| 1 giorno dopo | 1,09% (0,70; 1,33) | 1,38% (1,17; 1,64) | +0,21% | +0,01% |
| 2 giorni dopo | 1,16% (0,84; 1,53) | 1,27% (1,08; 1,49) | +0,19% | +0,04% |

Nei giorni di picco, fuori dalle trimestrali, il titolo si è mosso **un po' meno** del solito: 0,84% contro 1,21%. Gli intervalli quasi non si sovrappongono. È l'opposto di quanto avrebbe suggerito H1, ma con 21 picchi la differenza resta un'indicazione. Questa analisi non era fra le ipotesi principali.

C'è anche un andamento curioso: movimenti più ampi del solito nei due giorni **prima** del picco (1,72% e 1,45%), più calmi il giorno stesso. Può voler dire che a volte la copertura arriva dopo il movimento del titolo. La correlazione corrispondente (H3 e ritardo −2), però, non è chiara. Lo segnaliamo come esplorativo.

Includendo le trimestrali (23 picchi), il giorno del picco ha un movimento medio dell'1,36%, con un intervallo molto largo (0,60; 2,54). I giorni dei risultati sono quelli in cui notizie e prezzo si muovono insieme. Per questo il protocollo li tratta a parte.

## Ritardi da −2 a +2

Correlazioni fra la copertura anomala del giorno `t` e il movimento del giorno `t + k`. Un `k` negativo significa che il movimento viene prima della notizia.

| k | Ampiezza, tutti i giorni | Ampiezza, senza trimestrali | Direzione, tutti i giorni |
| --- | --- | --- | --- |
| −2 | 0,04 (−0,03; 0,11) | 0,06 (−0,01; 0,15) | 0,05 (−0,06; 0,16) |
| −1 | −0,03 (−0,13; 0,07) | −0,05 (−0,16; 0,06) | −0,06 (−0,16; 0,07) |
| 0 | 0,00 (−0,06; 0,07) | −0,02 (−0,09; 0,05) | −0,06 (−0,15; 0,01) |
| +1 | −0,03 (−0,11; 0,04) | −0,04 (−0,12; 0,02) | −0,05 (−0,12; 0,04) |
| +2 | −0,09 (−0,19; 0,01) | −0,08 (−0,18; 0,03) | 0,01 (−0,06; 0,12) |

Tutti gli intervalli comprendono lo zero. Il segnale a `k = −2` visto nel primo calcolo sulle 31 sedute non regge con lo storico più lungo.

## Per azienda

Correlazione H1 per singola azienda (64 giorni ciascuna). Questi risultati sono solo illustrativi.

| Azienda | Stima | Intervallo | q |
| --- | --- | --- | --- |
| AAPL | 0,17 | (0,00; 0,34) | 0,42 |
| AMZN | −0,21 | (−0,40; 0,04) | 0,50 |
| BA | 0,08 | (−0,13; 0,35) | 0,58 |
| DIS | −0,06 | (−0,28; 0,10) | 0,58 |
| GOOGL | 0,04 | (−0,16; 0,30) | 0,69 |
| MCD | −0,10 | (−0,35; 0,10) | 0,58 |
| MSFT | 0,12 | (−0,21; 0,40) | 0,71 |
| NKE | 0,06 | (−0,11; 0,25) | 0,58 |

Nessuna azienda ha un risultato significativo dopo la correzione per gli 8 confronti. Apple è la più vicina a un legame positivo (0,17, intervallo che parte da zero), Amazon va nella direzione opposta (−0,21). Le stime si compensano nel risultato complessivo.

## Analisi di sensibilità

| Variante | Aziende | Coppie | H1 | H1 senza trimestrali |
| --- | --- | --- | --- | --- |
| **Principale** | 8 | 512 | 0,00 (−0,06; 0,07) | −0,02 (−0,09; 0,05) |
| Senza Microsoft | 7 | 448 | −0,01 (−0,06; 0,06) | −0,03 (−0,09; 0,05) |
| Soglia di pertinenza al 15% | 5 | 320 | 0,02 (−0,08; 0,12) | −0,01 (−0,11; 0,10) |

La conclusione non cambia togliendo Microsoft (decisione 6) né restringendo la soglia di pertinenza. Senza Microsoft, H4 ha un intervallo che sfiora lo zero, −0,07 (−0,18; 0,00), ma dopo la correzione per le quattro ipotesi non è significativo (q = 0,19).

## Limiti

- **Periodo.** 64 sedute e 8 aziende. L'intervallo di H1 esclude un legame apprezzabile, non uno molto debole.
- **Aziende molto grandi e molto seguite.** Per loro le notizie importanti vengono incorporate nel prezzo in fretta. Il risultato non si estende ad aziende più piccole.
- **Misura della copertura.** GNews restituisce un campione di notizie in inglese e `totalArticles` è una stima. La ricerca per nome può includere articoli non pertinenti: la revisione ne ha tollerati fino al 20%.
- **Finestre giornaliere.** La finestra va da chiusura a chiusura. Le notizie del fine settimana cadono nella finestra del lunedì, che è più lunga.
- **Pochi picchi.** Il confronto fra giorni di picco e giorni normali si basa su 21 episodi.
- **Decisioni prese durante lo studio.** L'estensione dello storico e il criterio per Microsoft sono stati decisi dopo aver visto dati parziali. Sono dichiarati nel protocollo, e le varianti mostrano che non cambiano la conclusione.

## Prossimi passi

L'aggiornamento giornaliero continua. Dopo l'8 dicembre i risultati sono provvisori e si leggono nella pagina `/markets`. Con più sedute gli intervalli si restringono: se un legame dovesse emergere, si vedrà lì.

## Aggiunte per la pagina (11 dicembre 2026)

Le nuove viste della pagina non cambiano le stime del protocollo. Il file dei risultati contiene in più:

- `points`: una riga per azienda e giorno di studio (copertura rispetto al solito, scarto dal mercato con segno, giorni dei risultati, picchi), usata dai grafici a punti;
- `event.events`: ogni giorno di picco con lo scarto dal mercato da due giorni prima a due giorni dopo;
- `event.difference`: differenza fra la media dei giorni di picco e quella dei giorni normali, con intervallo al 95% dallo stesso bootstrap a blocchi di 5 giorni, ricampionando insieme i due gruppi. È un riassunto **esplorativo**, non un'ipotesi del protocollo;
- `companies[].thirds`: scarto medio nel terzo dei giorni con più notizie e nel terzo con meno, per azienda (descrittivo).

Aggiornamento della pagina, sempre l'11 dicembre:

- il grafico a punti diventa quattro pannelli affiancati, uno per ipotesi. H2 e H3 abbinano la copertura di un giorno allo scarto del giorno di borsa successivo o precedente, come `Panel.pairs`; con l'opzione "Leave out results announcements" la coppia è esclusa se uno dei due giorni è nel periodo dei risultati, come nelle stime;
- la linea nera unisce le **mediane** di ogni fascia (copertura e scarto) e include i giorni dei risultati, perché le stime sono correlazioni di rango sugli stessi giorni;
- sono stati tolti dalla pagina la vista "Difference" e il grafico dei ritardi: quest'ultimo disegnava gli stessi valori del grafico delle risposte. I campi `event.difference` e `lag` restano nel file dei risultati, ma la pagina non li mostra più. Anche `companies[].thirds` non è più mostrato.

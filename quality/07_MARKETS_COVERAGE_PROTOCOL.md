# Protocollo dello studio "Coverage and markets"

**Stato: congelato l'8 dicembre 2026**, dopo il secondo giro di controllo. Da qui in poi ogni deviazione va dichiarata nel report. Le aziende analizzate sono in `observatory/markets/companies.json`.

## Domanda

Per le aziende del Dow Jones, i giorni di borsa in cui un'azienda riceve una copertura GNews insolitamente alta coincidono con movimenti del titolo più ampi del solito, al netto del mercato (SPY)? Lo studio misura un'associazione, non una causa, e non fa previsioni.

## Periodi

Il 10 dicembre 2026 lo storico è stato esteso di 30 sedute con la decisione 7. È una deviazione dichiarata, e da quel momento l'analisi è una sola: quella estesa.

- **Base iniziale**: 20 sedute, 11 agosto – 8 settembre 2026. Servono solo a misurare cosa è "più del solito" per i primi giorni analizzati. Non entrano nell'analisi.
- **Storico analizzato**: 61 sedute, 9 settembre – 3 dicembre 2026.
- **Aggiornamento giornaliero**. Dal 14 dicembre 2026 il risultato ufficiale si ricalcola su un campione crescente fino all’ultima chiusura SPY acquisita. L’8 dicembre resta un riferimento storico riproducibile con `markets-report --through 2026-12-08`. La correzione per quattro ipotesi vale per ciascuna elaborazione e non copre le verifiche ripetute nel tempo.

Periodi precedenti, conservati per la storia delle decisioni:

- la prima revisione delle ricerche usava la preparazione originale (4 settembre – 2 ottobre);
- dal 7 al 10 dicembre (decisione 4) la preparazione era il 23 settembre – 20 ottobre, che è servita per il secondo controllo delle ricerche, e lo storico il 21 ottobre – 3 dicembre (31 sedute).

## Variabili e ipotesi

Le definizioni sono nel [README](../README.md#copertura-e-mercati-studio-facoltativo) e in `observatory/markets/analysis.py`.

- **Copertura**: `C = log(1 + totalArticles)`.
- **Copertura anomala**: `C` rispetto ai 20 giorni di borsa precedenti.
- **Rendimento anomalo**: `AR` = rendimento logaritmico dell'azienda meno quello di SPY.
- **Giorni di trimestrale**: il giorno del comunicato e la seduta successiva.

| Ipotesi | Contenuto | Perché |
| --- | --- | --- |
| H1 (principale) | Copertura anomala e `\|AR\|` nello stesso giorno | Verifica se le due cose coincidono. Si usa l'ampiezza perché una notizia importante può far salire o scendere il titolo. |
| H2 | Copertura di `t` e `\|AR\|` di `t+1` | Verifica se le notizie anticipano il prezzo. Ce lo aspettiamo debole: le finestre vanno da una chiusura all'altra e le grandi aziende reagiscono in fretta. |
| H3 | `\|AR\|` di `t` e copertura di `t+1` | Verifica se la stampa insegue il mercato. Aiuta a leggere H1. |
| H4 | Copertura anomala e segno di `AR` | Verifica la direzione. Due spiegazioni opposte, la stampa che privilegia le cattive notizie e l'attenzione che spinge gli acquisti, possono compensarsi. È l'unica cosa che possiamo dire sulla direzione senza leggere il tono degli articoli. |

Ogni analisi si ripete escludendo i giorni di trimestrale. I risultati sono una causa comune sia delle notizie sia del movimento, e da soli potrebbero creare la correlazione. Se il legame resta anche senza di loro, riguarda le notizie in generale. Se sparisce, era dovuto ai risultati trimestrali.

## Controllo delle ricerche

Per ogni azienda si valuta un campione di 20 articoli del periodo di preparazione, scelti con seed fisso `20261204`. Le regole:

- un'azienda con più del 20% di articoli fuori tema ha diritto a una sola correzione della ricerca, poi un nuovo controllo;
- se resta sopra il 20% è esclusa;
- è esclusa anche un'azienda con una mediana di `totalArticles` inferiore a 5 al giorno nel periodo di preparazione.

### Decisione 1 · Criterio largo di pertinenza

Un articolo è **pertinente** se l'azienda, i suoi prodotti e servizi, il suo titolo o i suoi dirigenti che agiscono per l'azienda sono un soggetto principale dell'articolo. Sono quindi pertinenti anche:

- offerte e liste dedicate ai prodotti dell'azienda stessa (per esempio gli zaini Nike, una promozione di Microsoft Office);
- clienti che comprano o usano i suoi prodotti (per esempio un cloud che affitta GPU Nvidia, una compagnia aerea con un problema a un Boeing 787);
- note di analisti sul titolo dell'azienda stessa;
- dirigenti che parlano a nome dell'azienda.

È **fuori tema** quando l'azienda è solo:

- un luogo (un fatto di cronaca in un ristorante McDonald's, un palazzetto con il suo nome);
- una coincidenza di nome (`J&J` che trova gli sportivi J.J., l'Institute of Business Management di Karachi);
- un analista che commenta altri titoli o l'economia;
- un negozio che vende prodotti di altri;
- una voce in una rassegna di molti titoli;
- un nome citato di passaggio.

**Perché.** Lo studio misura l'attenzione mediatica verso un'azienda, non solo le notizie "societarie". Un articolo sui prodotti o sui clienti di un'azienda fa parte di quell'attenzione e può muovere il titolo. Il criterio stretto escludeva troppo e lasciava solo 2 aziende, rendendo l'analisi complessiva molto debole. Resta però escluso ciò che non riguarda l'azienda, perché aggiungerebbe solo rumore al conteggio.

### Decisione 2 · Una correzione della ricerca anche per il volume

Il protocollo prevedeva la correzione solo per le aziende con troppi articoli fuori tema. La estendiamo, una sola volta, alle aziende escluse per volume. È una **deviazione dichiarata**.

**Perché.** Diverse aziende risultavano con 0 articoli in 7–10 giorni su 10–11 (Home Depot, Visa, Travelers, Caterpillar, Honeywell, 3M, Merck, P&G). Per grandi aziende del Dow Jones non è credibile: il volume basso dipendeva da ricerche troppo strette, non dalla scarsità di notizie. Per le aziende la cui ricerca era già ampia (Amgen, American Express, Salesforce, Cisco, Sherwin-Williams, UnitedHealth) la ricerca resta invariata, e il volume si giudicherà su tutti i 20 giorni.

### Decisione 3 · Escluse Goldman Sachs e JPMorgan

**Perché.** Il 70% (GS) e il 75% (JPM) degli articoli erano la banca che commenta altri titoli, il petrolio o i tassi. È un problema strutturale delle banche d'affari: una ricerca più stretta perderebbe anche le notizie vere. Contare quei commenti come "copertura della banca" falserebbe la misura.

### Decisione 4 · Un mese e mezzo di storico invece di due, preparazione spostata

**Perché.** I risultati servono entro mercoledì 9 dicembre. Con il worker live rallentato a un ciclo ogni 60 minuti per due giorni, lo studio dispone di circa 500 richieste GNews al giorno. Due mesi di storico (~1.630 richieste) non ci stanno. Un mese e mezzo (31 sedute, ~1.120 richieste per 22 aziende) si completa nella notte fra martedì e mercoledì. È il massimo compatibile con la scadenza, e dà circa il 50% di giorni in più rispetto a un mese (~900 richieste).

La preparazione si sposta subito prima del mese analizzato perché la copertura anomala confronta ogni giorno con i 20 giorni di borsa precedenti, che devono essere raccolti e consecutivi. Una base fissa su settembre avrebbe risparmiato poche richieste, ma avrebbe confrontato il periodo analizzato con settimane lontane, invece che con quelle immediatamente precedenti.

Costo: meno giorni significa intervalli più larghi e meno picchi di copertura. I risultati per singola azienda sono solo illustrativi.

### Decisione 5 · Escluse subito sei aziende a basso volume

Amgen, American Express, Salesforce, Cisco, Sherwin-Williams e UnitedHealth sono escluse prima del secondo giro.

**Perché.** Nella prima revisione avevano una mediana tra 0 e 3 articoli al giorno con ricerche già ampie, quindi non c'era una correzione possibile. Il controllo completo le avrebbe quasi certamente escluse, e raccoglierle avrebbe consumato circa 250 richieste del budget di decisione 4. Restano 22 aziende.

### Prima revisione (7 dicembre 2026)

Campione su 10–11 sedute di preparazione su 20, 300 articoli valutati per le 15 aziende con volume sufficiente. Percentuali fuori tema con il criterio largo:

| Esito | Aziende |
| --- | --- |
| Passano | AAPL 5%, NKE 5%, DIS 10%, MSFT 10% |
| Da correggere | BA 25%, GOOGL 25%, AMZN 30%, IBM 30%, NVDA 35%, KO 40%, MCD 40%, WMT 45%, JNJ 100% |
| Escluse | GS 70%, JPM 75% |
| Volume insufficiente | AMGN, AXP, CAT, CRM, CSCO, CVX, HD, HON, MMM, MRK, PG, SHW, TRV, UNH, V (mediana sotto 5) |

Su 32 articoli valutati anche nella revisione provvisoria del 4 dicembre, i giudizi coincidono in 27 casi.

### Secondo giro

Partecipano 22 aziende: 18 con ricerca corretta e 4 con ricerca invariata (AAPL, DIS, MSFT, NKE). La raccolta usa `markets-review --round 2`, con un budget separato dal primo giro, sui 20 giorni della nuova preparazione (23 settembre – 20 ottobre). Per ogni azienda:

- nuovo campione di 20 articoli;
- mediana sui 20 giorni.

Le finestre raccolte servono anche come base della copertura anomala: non sono richieste sprecate.

### Decisione 6 · Due campioni insieme per le ricerche invariate

Per AAPL, DIS, MSFT e NKE la ricerca non è cambiata fra i due giri. Il giudizio di pertinenza usa quindi i 40 articoli dei due campioni insieme. Per le ricerche corrette conta solo il secondo campione, perché il primo misurava una ricerca diversa.

**Perché.** Con la stessa ricerca, due campioni di 20 articoli sono una misura sola più precisa: un campione di 20 ha un margine di circa ±18 punti, e un singolo giro può cadere per caso sopra o sotto la soglia. La regola è stata scelta dopo aver visto il secondo campione, ed è una **deviazione dichiarata**: decide l'inclusione di Microsoft (30% fuori tema nel secondo giro, 10% nel primo, 20% insieme). Escludere Microsoft lascerebbe fuori una delle aziende più seguite dalla stampa; il report presenterà anche il risultato senza Microsoft.

### Secondo giro (8 dicembre 2026)

Volume: mediana di `totalArticles` sui 20 giorni della nuova preparazione. Pertinenza: 20 articoli per azienda, criterio largo, giudicati solo per le aziende con volume sufficiente. La soglia di esclusione è "più del 20%" fuori tema, quindi il 20% passa.

| Esito | Azienda | Fuori tema | Mediana articoli |
| --- | --- | --- | --- |
| Inclusa | AAPL | 5% (5% su 40) | 63 |
| Inclusa | AMZN | 20% | 6,5 |
| Inclusa | BA | 10% | 5,0 |
| Inclusa | DIS | 20% (15% su 40) | 87,5 |
| Inclusa | GOOGL | 20% | 44 |
| Inclusa | MCD | 0% | 5,5 |
| Inclusa | MSFT | 30% (20% su 40) | — (19 giorni su 20, volume alto) |
| Inclusa | NKE | 10% (7,5% su 40) | 12,5 |
| Esclusa per pertinenza | NVDA | 25% | 23 |
| Esclusa per pertinenza | WMT | 25% | 5,0 |
| Esclusa per pertinenza | V | 70% | 8,5 |
| Esclusa per volume | CAT, CVX, HD, HON, IBM, JNJ, KO, MMM, MRK, PG, TRV | — | da 0 a 3 |

Note:

- **NVDA**: gli articoli fuori tema riguardano Jensen Huang come persona (patrimonio, onorificenze, una cena con la CEO di Denny's) e aziende partecipate da Nvidia. Gli interventi di Huang come CEO sull'IA sono pertinenti.
- **WMT**: richiami di prodotti di altri marchi venduti da Walmart, concorrenti ed ex dirigenti. I richiami del marchio proprio `bettergoods` sono pertinenti.
- **V**: la parola "visa" trova soprattutto i visti H-1B e le green card.
- **MSFT**: gli articoli fuori tema sono soprattutto ETF che contengono "MSFT" nel nome, liste di prodotti e citazioni di passaggio. Manca una finestra (6 ottobre, risposta GNews non valida).
- AMZN, DIS e GOOGL sono esattamente al 20%: un solo articolo giudicato diversamente le escluderebbe. Il report lo segnalerà.

Restano **8 aziende**: AAPL, AMZN, BA, DIS, GOOGL, MCD, MSFT, NKE. Con 8 aziende e 31 sedute l'analisi complessiva ha circa 250 osservazioni per ritardo. I risultati per singola azienda restano illustrativi.

### Decisione 7 · Storico esteso di 30 sedute, un'analisi sola (10 dicembre 2026)

Lo storico parte dal 9 settembre invece che dal 21 ottobre: 61 sedute fino al 3 dicembre, 64 fino alla data di riferimento. La base iniziale si sposta all'11 agosto – 8 settembre. Aziende, ricerche, soglie, variabili e ipotesi non cambiano. Il risultato calcolato il 9 dicembre sulle 31 sedute non è un'analisi a parte: è sostituito da quello esteso.

**Perché.** Più storico significa stime più precise e più giorni di picco. Le osservazioni per H1 passano da 272 a circa 530 e i giorni di picco da circa 10 a circa 20. La deadline del 9 dicembre (decisione 4) non vincola più la raccolta: le 30 sedute in più costano al massimo 240 richieste GNews, perché le notizie dal 23 settembre al 20 ottobre erano già state raccolte per il secondo controllo.

**Cosa va dichiarato.**

- La decisione è stata presa dopo aver visto il risultato sulle 31 sedute, che non mostrava un legame. Per questo è stata fissata prima di vedere i nuovi dati, con le stesse regole e nessun'altra modifica.
- Le sedute dal 23 settembre al 20 ottobre sono servite per controllare la pertinenza delle ricerche. Il controllo leggeva campioni di articoli, non i prezzi, quindi non orienta il confronto con la borsa.
- Le sedute aggiunte al calendario vengono dal calendario NYSE 2026. Ogni seduta è confermata dalla chiusura di SPY; quelle senza chiusura sono segnalate da `markets-daily`.

**Raccolta (10 dicembre 2026).** 648 finestre su 648 per le 81 sedute di base e storico, nessuna mancante: 418 erano già state raccolte nella revisione e nello storico precedente, 231 sono state raccolte il 10 dicembre (compresa MSFT del 6 ottobre, fallita il 7 dicembre). Prezzi di SPY e delle 8 aziende riscaricati dall'11 agosto: tutte le sedute aggiunte dal calendario NYSE hanno una chiusura di SPY.

### Primo calcolo sulle 31 sedute (9 dicembre 2026, sostituito)

Data di riferimento: 8 dicembre 2026 (`OBS_MARKETS_OFFICIAL_DATE`). Il primo calcolo del 9 dicembre mancava di 10 finestre: il 21 ottobre per tutte le aziende e il 22 ottobre per MSFT e NKE. La raccolta storica procede dalla seduta più recente e il suo tetto di 682 richieste contava anche i tentativi ripetuti, quindi si è fermata prima delle sedute più vecchie. Le finestre sono state raccolte e il risultato ufficiale ricalcolato lo stesso giorno, prima di leggerlo. Il primo calcolo è conservato a parte. È una correzione di dati mancanti, non di metodo.

Quel calcolo copriva 34 sedute (21 ottobre – 8 dicembre) e 272 finestre su 272, con H1 = 0,01 (−0,07; 0,09). È sostituito dal risultato sullo storico esteso (decisione 7) ed è conservato sul server in `<db>.official-31-sedute.json`.

### Analisi di sensibilità

Il report affianca al risultato principale due varianti, calcolate da `markets-report`:

- **senza Microsoft**, perché la sua inclusione dipende dalla decisione 6;
- **soglia al 15%**: AAPL, BA, DIS, MCD, NKE.

La variante con soglia al 25% (le 8 aziende più NVDA e WMT) è stata considerata e poi tolta il 9 dicembre. Le due varianti calcolate danno già lo stesso quadro del risultato principale. Inoltre per NVDA e WMT mancano le notizie dopo il 3 dicembre e i prezzi.

**Perché.** La soglia del 20% è una regola pratica fissata prima di vedere i dati, non un valore derivato. Diverse aziende sono vicine al confine. Se le varianti danno lo stesso quadro, la conclusione non dipende dalla soglia. Se no, il report lo dice.

## Contenuto della pagina

È descritto nel README e nei template `observatory/templates/markets*.html`.

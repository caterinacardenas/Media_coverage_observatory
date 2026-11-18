# Media Coverage Observatory — definizione del prodotto

## Obiettivo

Realizzare in un mese un sito web pubblico, accessibile a chiunque senza account, che acquisisca articoli da dataset e archivi di notizie disponibili online, li organizzi semanticamente e mostri in modo chiaro come cambia la copertura mediatica. Deve servire per esplorare gli eventi di un giorno, seguire i topic nel tempo e navigare l'archivio storico per date.

[Europe Media Monitor](https://knowledge4policy.ec.europa.eu/text-mining/europe-media-monitor_en) è un riferimento per l'idea di raccogliere e organizzare molte notizie in una vista esplorabile. Il nostro prototipo si concentra su un corpus limitato e sulle analisi descritte qui sotto.

Il prodotto misura la **copertura mediatica nel corpus osservato**, cioè quanti articoli e quante fonti parlano di qualcosa. Non misura l'interesse del pubblico, l'importanza o la veridicità di una notizia.

## Modello concettuale

La struttura principale è gerarchica:

```text
Topic
└── Evento
    └── Articolo
```

- **Articolo**: singola pubblicazione presente in un dataset, con titolo, descrizione se disponibile, URL, testata e data.
- **Evento**: fatto specifico raccontato da uno o più articoli. È l'unità principale per mostrare la copertura mediatica nel giorno selezionato.
- **Topic**: tema specifico che raccoglie eventi correlati. È l'unità principale per mostrare la copertura mediatica in un periodo di più giorni o settimane. Non deve essere una categoria generica e permanente come «politica italiana».

Sviluppi distinti della stessa vicenda sono eventi separati nello stesso topic. Un evento può comunque ricevere nuovi articoli nei giorni successivi, se continuano a parlare dello stesso fatto.

Esempio:

```text
Topic: Elezioni presidenziali statunitensi del 2028
├── Evento: Primo dibattito tra i candidati
├── Evento: Pubblicati i risultati delle primarie in California
└── Evento: Un candidato annuncia il ritiro
```

La gerarchia viene costruita tramite clustering semantico su due livelli:

1. gli articoli vengono raggruppati in eventi;
2. gli eventi vengono raggruppati in topic.

Eventi e topic vengono creati automaticamente, senza un elenco di categorie definito in anticipo.

## Funzioni del prototipo

### 1. Acquisizione e archivio storico

- Importare articoli dalla API GNews; mantenere la possibilità di sostituire la sorgente se il pilot ne mostra limiti incompatibili con il prodotto.
- Tentare un aggiornamento ogni 30 minuti, per una vista quasi in tempo reale nei limiti della sorgente scelta. Il test iniziale deve verificare se i nuovi dati arrivano davvero con questa frequenza e senza superare la quota giornaliera.
- Non restringere il prodotto a un settore tematico; dichiarare però quali query, categorie e intervalli temporali di GNews compongono il corpus effettivamente osservato.
- Normalizzare i dati in un formato comune.
- Evitare duplicati esatti dello stesso articolo.
- Contare separatamente gli articoli pubblicati da testate diverse, anche quando riprendono un testo molto simile.
- Conservare localmente gli articoli e le loro relazioni con eventi e topic, per formare un archivio storico consultabile.
- Registrare dataset di origine, testata, data di pubblicazione e data di acquisizione, così da distinguere i periodi osservati dai buchi nei dati.

Per avere uno storico già alla prima apertura, provare a importare una tantum gli articoli dell'ultimo mese. È una proposta da confermare in base ai dati storici realmente accessibili; dopo l'importazione iniziale, l'archivio continua a crescere con gli aggiornamenti. Nella scelta della sorgente conta prima la presenza di più testate, poi la profondità dello storico già disponibile.

GNews è la sorgente scelta per il pilot. L'[accesso accademico](https://gnews.io/student-education), previa approvazione, offre gratuitamente le funzioni Essential: 1.000 richieste/giorno, fino a 25 articoli per richiesta, disponibilità in tempo reale e ricerca storica dal 2020. La durata dell'accesso dipende dall'approvazione ricevuta. Verificare con GNews che il progetto accademico pubblico e la conservazione dei dati necessari all'archivio siano compatibili con i [termini](https://gnews.io/legal/terms-of-service); non pubblicare per default i testi completi degli articoli. Il codice di acquisizione resta isolato in un adapter.

GNews non fornisce un flusso completo e non filtrato di tutte le notizie: la [ricerca](https://docs.gnews.io/endpoints/search-endpoint) richiede una query, mentre [Top Headlines](https://docs.gnews.io/endpoints/top-headlines-endpoint) restituisce titoli selezionati per categoria. Prima di interpretare i grafici, fissare e documentare il metodo di raccolta, i limiti di paginazione e la quota di risultati effettivamente recuperata. I conteggi descrivono solo quel campione.

La lingua iniziale sarà decisa dopo aver esaminato quali articoli di GNews sono recuperabili in modo abbastanza coerente per il clustering.

### 2. Clustering semantico

- Creare una rappresentazione semantica degli articoli usando il titolo e, se disponibile, la descrizione.
- Assegnare articoli simili e temporalmente vicini allo stesso evento.
- Raggruppare eventi semanticamente collegati nello stesso topic.
- Salvare nel database sia i gruppi sia le relazioni tra articolo, evento e topic.
- Conservare versione e parametri del clustering, per poter ricostruire i risultati.

Punto di partenza tecnico: il modello di embedding già presente sul server, `snowflake-arctic-embed:33m` tramite Ollama, trasforma i testi in vettori; un algoritmo di similarità e regole temporali costruiscono eventi e topic. Un LLM generativo locale non è richiesto. Le etichette possono partire da un titolo rappresentativo degli articoli del gruppo. Il modello è la baseline iniziale, da confermare con una prova della qualità dei cluster nella lingua del corpus scelto; se gli articoli sono in italiano o in più lingue, confrontarlo con un modello adatto a quelle lingue.

Caratteristiche riferite per il modello installato: massimo 512 token per testo, vettori di 384 dimensioni, 33 milioni di parametri, versione F16 e circa 67 MB su disco. Benchmark già misurati sul server: 74,65 testi/s in isolamento con batch 8; 35,27 testi/s nella pipeline live breve contro circa 24,8 testi/s in ingresso, senza backlog finale; in 120 secondi, 3.206/3.206 testi elaborati, 35,49 testi/s di elaborazione contro circa 26,72 testi/s in ingresso, senza errori o scarti; replay di 6.737 embedding a circa 48 testi/s, senza errori o scarti. Queste misure dimostrano la capacità di produrre embedding nei carichi provati, non la precisione dei gruppi evento/topic né le prestazioni dell'intero sito. [Scheda del modello Snowflake](https://huggingface.co/Snowflake/snowflake-arctic-embed-s); [variante Ollama](https://ollama.com/library/snowflake-arctic-embed).

Il clustering deve essere prudente: è preferibile separare due eventi dubbi invece di unire fatti diversi. Durante lo sviluppo valuteremo ripetutamente un campione di risultati, correggeremo modello o parametri e ripeteremo la valutazione finché i raggruppamenti di eventi e topic non saranno soddisfacenti. Questo descrive il lavoro di sviluppo, non una funzione di correzione manuale richiesta agli utenti della dashboard.

### 3. Analisi degli eventi

Per ogni evento mostrare almeno:

- titolo o etichetta sintetica;
- articoli e testate che lo compongono;
- data di inizio e ultimo aggiornamento;
- numero di articoli nel giorno selezionato;
- numero di testate distinte;
- andamento giornaliero della copertura;
- link agli articoli originali.

La vista giornaliera raggruppa gli articoli in eventi e li ordina per numero di articoli nel giorno selezionato. Per il giorno in corso mostra il totale aggiornato dopo ogni acquisizione, senza un grafico per ora. Le testate che ne hanno parlato restano consultabili nel dettaglio.

### 4. Analisi dei topic

Per ogni topic mostrare almeno:

- eventi che lo compongono;
- numero totale di articoli ed eventi nel periodo selezionato;
- andamento giornaliero della copertura nel periodo scelto;
- distribuzione della copertura tra le testate;
- eventi che hanno generato i principali picchi.

Questa vista serve soprattutto per intervalli superiori a un giorno: permette di vedere quali topic hanno attirato più copertura e quali eventi spiegano i picchi. Il grafico principale confronta nello stesso spazio l'andamento giornaliero dei 5 topic con più articoli nel periodo scelto. Un elenco ordinato con lo stesso criterio mostra fino a 20 topic consultabili; gli altri non compaiono nella vista iniziale. Le serie indicano eventuali giorni senza dati, così da non confonderli con giorni senza copertura.

### 5. Dashboard

L'interfaccia del sito è in inglese, indipendentemente dalla lingua degli articoli disponibili nel corpus.

La schermata iniziale mostra insieme gli eventi del giorno, il grafico dei 5 topic principali e l'elenco di massimo 20 topic degli ultimi 7 giorni, inclusa la giornata corrente. Da entrambe le viste si può entrare nei dettagli o cambiare le date.

La dashboard deve permettere di:

- scegliere anche un giorno passato e vedere gli eventi pubblicati in quel giorno;
- vedere gli eventi del giorno ordinati per numero di articoli;
- scegliere un intervallo di date e confrontare nello stesso grafico i topic principali e il loro andamento giornaliero;
- aprire il dettaglio di un evento o di un topic;
- filtrare per testata, se i dati lo consentono;
- navigare i giorni e i periodi disponibili nell'archivio e aprire gli eventi e i topic mostrati;
- vedere quali dataset alimentano i grafici, il loro intervallo disponibile, la data dell'ultimo aggiornamento e gli eventuali buchi di acquisizione.

I giorni e i periodi scelti dall'utente seguono il fuso orario italiano (Europe/Rome), anche quando la sorgente fornisce gli orari in un altro fuso.

Vista degli eventi, vista dei topic ed esplorazione storica per data sono tre funzioni centrali. L'interfaccia deve rendere comprensibili i risultati anche a chi non conosce il metodo di clustering. La misura principale è il numero di articoli; non serve una classifica degli eventi in più rapida crescita. Il confronto tra testate è un approfondimento. La ricerca per parole non è necessaria nel prototipo.

L'analisi «intelligente» consiste nel raggruppamento automatico e nei grafici. Non sono richiesti riassunti o spiegazioni generate automaticamente in testo.

## Flusso del sistema

```text
Dataset / archivio online
→ importazione e aggiornamento
→ normalizzazione e deduplicazione
→ archivio degli articoli
→ rappresentazione semantica
→ clustering articoli in eventi
→ clustering eventi in topic
→ calcolo delle metriche
→ dashboard
```

Il database locale conserva i dati importati e i risultati del clustering. La dashboard legge questo archivio, anche per periodi storici non più presenti nella sorgente online.

## Esecuzione continua e server

Il sito pubblico e l'archivio devono restare disponibili in modo continuativo. Un processo separato tenta l'acquisizione e l'aggiornamento dei gruppi ogni 30 minuti; il modello semantico lavora sui nuovi articoli quando serve, senza rielaborare l'intero archivio a ogni ciclo. Dopo un riavvio, il sistema deve riprendere senza duplicare dati e mostrare l'ultimo aggiornamento riuscito.

È disponibile un Dell OptiPlex 7040 Micro con Ubuntu Linux, Intel i5-6400T (4 core/4 thread), 8 GB di RAM espandibili a 32 GB, SSD da 256 GB e sola grafica integrata. Il modello di embedding già installato ha superato i carichi di prova descritti sopra. Resta da misurare il carico completo: importazione, clustering, database e risposta del sito mentre arrivano nuovi articoli. Verificare anche RAM e spazio occupato nel tempo. Evitare algoritmi che richiedono di confrontare in memoria ogni articolo storico con tutti gli altri.

La scelta fra server domestico e hosting esterno resta aperta. Prima di deciderla, verificare anche continuità della connessione, raggiungibilità pubblica, HTTPS e backup; se si usa un host esterno, ripetere il test delle prestazioni sulle risorse disponibili lì.

Stima iniziale dei costi: sul server domestico non c'è un canone di hosting aggiuntivo, ma vanno considerati elettricità, eventuale dominio e backup. Un VPS sempre acceso con risorse simili richiede un canone: come riferimento di novembre 2026, [Hetzner CX33](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/) da 8 GB è indicato a €8,49/mese più IVA, IPv4, backup ed eventuale dominio. Non considerare il prezzo come scelta dell'host o garanzia di disponibilità. Misurare il consumo reale del server domestico prima di stimare la bolletta.

## Dati minimi da conservare

- **Dataset e testata**: nome, origine, dominio, intervallo disponibile e modalità di acquisizione.
- **Articolo**: ID, ID nel dataset, URL, titolo, descrizione disponibile, testata, lingua, data di pubblicazione e data di acquisizione.
- **Evento**: ID stabile, etichetta, date di prima e ultima attività.
- **Topic**: ID stabile, etichetta, date di prima e ultima attività.
- **Relazioni**: articolo-evento ed evento-topic, con versione del clustering e punteggio di assegnazione.
- **Esecuzioni di acquisizione**: orario, sorgente, esito ed eventuali errori.

Gli articoli originali non devono essere eliminati dopo il clustering: sono necessari per ricostruire l'archivio e ricalcolare eventi e topic.

## Priorità per il mese di sviluppo

Ordine di lavoro:

1. ottenere l'accesso accademico GNews e testare il campionamento per varietà delle testate, storico, lingue, aggiornamenti ogni 30 minuti e uso dei dati su un sito pubblico;
2. definire schema dati e archivio persistente;
3. implementare importazione, aggiornamento, normalizzazione e deduplicazione;
4. creare il clustering articolo → evento e ripetere la valutazione su esempi controllati;
5. creare il raggruppamento evento → topic e ripetere la valutazione su esempi controllati;
6. calcolare le metriche giornaliere;
7. costruire una dashboard essenziale;
8. misurare il carico sul server candidato, verificare il flusso completo su più giorni e dati storici, scegliere dove ospitare il servizio e renderlo accessibile online.

Il risultato atteso è un prototipo completo e dimostrabile su un corpus limitato, non una piattaforma già pronta per scala globale.

## Fuori dallo scope iniziale

- copertura completa di tutte le notizie mondiali;
- verifica automatica della veridicità delle notizie;
- analisi del sentimento o dell'opinione pubblica;
- breaking-news o allarmi di emergenza;
- garanzia di aggiornamento con latenza fissa, indipendentemente dalla disponibilità dei dati alla sorgente;
- supporto avanzato per molte lingue;
- correzioni automatiche complesse di merge e split dei cluster;
- infrastrutture distribuite o scalabilità elevata;
- un LLM generativo locale necessario al funzionamento del sito;
- redistribuzione del testo completo degli articoli;
- riassunti o commenti generati automaticamente sui grafici.

## Criterio di successo

Il prototipo è riuscito se, su un dataset documentato:

- il sito è accessibile a chiunque via web, senza registrazione o login, e l'interfaccia è in inglese;
- importa e conserva gli articoli senza duplicarli a ogni esecuzione;
- integra nuovi articoli con aggiornamenti frequenti e indica quando è avvenuto l'ultimo aggiornamento riuscito;
- raggruppa articoli sullo stesso fatto in eventi comprensibili;
- organizza gli eventi in topic utili per analisi su periodi più lunghi;
- mostra sulla home il confronto dei topic principali degli ultimi 7 giorni;
- permette di scegliere giorni e periodi passati e di navigare gli eventi e i topic mostrati;
- mostra per gli eventi la copertura del giorno e per i topic l'andamento nel periodo, con grafici coerenti con gli articoli archiviati;
- rende sempre chiari fonti, intervallo temporale e limiti dei dati mostrati.

## Decisioni ancora aperte

- conferma del piano accademico GNews e del metodo di campionamento; alternativa solo se il pilot non soddisfa i requisiti;
- lingua iniziale del corpus;
- quantità di storico disponibile e acquisibile;
- fattibilità dell'importazione iniziale dell'ultimo mese;
- conferma o sostituzione del modello di embedding installato in base alla lingua e alla qualità dei cluster; algoritmo e parametri di clustering;
- eventuale limite geografico del corpus: non assumere che un solo paese migliori automaticamente i cluster; confrontare, per quanto possibile, campioni con la stessa lingua e un numero simile di articoli/testate prima di decidere;
- sostenibilità dell'aggiornamento ogni 30 minuti rispetto alla quota e alla disponibilità della sorgente;
- hosting domestico o esterno, stack tecnico, backup e risorse necessarie;
- eventuali metriche aggiuntive per confrontare fonti, eventi e topic.
- utilità di mostrare anche la quota percentuale di articoli di un topic rispetto a tutti gli articoli raccolti nel giorno; per ora il grafico richiesto mostra il numero di articoli.

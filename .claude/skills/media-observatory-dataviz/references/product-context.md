# Contesto di prodotto

Fonte: brief del team. Tienilo aggiornato quando il brief cambia.

## Cos'è

Media Coverage Observatory è un sito pubblico, senza login e con l'interfaccia in inglese.
Raccoglie periodicamente articoli di notizie (oggi dall'API GNews) e li raggruppa
automaticamente per significato in due livelli:

- **Event**: un fatto specifico raccontato da più articoli (es. "First debate between the
  candidates").
- **Topic**: un tema che raccoglie eventi collegati su più giorni o settimane (es. "US
  Elections 2028").

Il prodotto mostra come cambia nel tempo la copertura mediatica: di cosa si parla in un
giorno, come evolvono i temi, come esplorare l'archivio storico per date. Misura la copertura
**nel corpus raccolto**, non l'importanza, l'interesse del pubblico o la veridicità.

## Cosa deve permettere di fare

1. Vedere di cosa si parla in un giorno, anche passato.
2. Seguire l'andamento dei temi su più giorni.
3. Capire cosa ha causato un aumento di copertura.
4. Entrare nel dettaglio di un gruppo fino agli articoli e alle testate, con link agli
   originali.
5. Sapere sempre da dove vengono i dati, che periodo coprono, quando sono stati aggiornati
   l'ultima volta e se ci sono buchi.

Il pubblico non conosce il metodo di clustering: niente termini come "cluster", "embedding",
"recall", "similarity" nell'interfaccia.

## Grandezze disponibili

- Numero di articoli, per giorno o per periodo.
- Numero di testate distinte.
- Numero di eventi in un topic.
- Serie giornaliere per evento e per topic.
- Distribuzione per testata.
- Date di prima e ultima attività di un gruppo.
- Data dell'ultimo aggiornamento riuscito e periodi senza acquisizione.

Grandezza **non disponibile** ma necessaria per la misura "share of the day": il totale
degli articoli raccolti per giorno. Se non è già esposto dall'API, va chiesto al backend
(è una somma sul corpus, non sui gruppi).

## Limiti noti dei dati

- **Recall basso del clustering**: gli articoli di una stessa storia restano spesso divisi
  in più gruppi. Il conteggio di un gruppo è parziale e sottostimato; i confronti tra gruppi
  possono ingannare.
- **Campione**: la sorgente restituisce un sottoinsieme delle notizie; il volume raccolto
  può variare da un giorno all'altro per ragioni di acquisizione, non di copertura.
- **Buchi di acquisizione**: esistono periodi senza raccolta.

## Vincoli fermi

- Un giorno senza dati non va mostrato come un giorno senza copertura.
- Giorni e periodi seguono il fuso Europe/Rome.
- Articoli simili di testate diverse contano separatamente.
- Niente testi generati automaticamente sui grafici, niente sentiment, niente classifiche
  "in più rapida crescita".
- I dati sono un campione della sorgente: i grafici non devono suggerire il contrario.

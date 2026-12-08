# Checklist prima di consegnare un grafico o una vista

Passa ogni punto. Se uno fallisce, correggi prima di dichiarare finito. Riporta all'utente
quali punti erano in stato Proposed (open-decisions.md).

## Domanda e misura
- [ ] La vista risponde a una delle cinque domande del prodotto.
- [ ] Livello (topic/evento) e misura seguono SKILL.md o open-decisions.md, e sono annotati
      in un commento nel codice.
- [ ] Nessun conteggio di topic ottenuto sommando eventi nel frontend.

## Onestà dei dati
- [ ] I giorni No data sono `null`, disegnati con texture, mai come zero, mai interpolati.
- [ ] Il giorno in corso è marcato come parziale con l'ora dell'ultimo aggiornamento.
- [ ] Tutte le date sono formattate in Europe/Rome; nessun calcolo di giorno lato browser.
- [ ] I conteggi di gruppo si leggono come minimi ("at least") in tooltip e tabelle.
- [ ] Nessun rapporto o confronto numerico calcolato tra gruppi.
- [ ] Il wording dice "collected" / "in our sample"; niente "all news", "trending", "most
      important".
- [ ] Il componente Data status è visibile.

## Vietato
- [ ] Nessun testo generato automaticamente sul grafico (didascalie, insight, riassunti).
- [ ] Nessun sentiment, nessuna classifica o badge di crescita, nessuna freccia di variazione
      di rank.
- [ ] Nessuna torta/donut > 3 fette, word cloud, treemap/bubble per confronti, streamgraph,
      stacked area di topic, 3D, doppio asse y, rainbow.

## Forma e lettura
- [ ] Barre con asse che parte da zero; ordinamento per valore (salvo serie temporali).
- [ ] Small multiples con scale condivise.
- [ ] Elementi iniziali secondo views.md, con "Showing N of M" e "Show more".
- [ ] Titolo neutro (descrizione, non conclusione) e sottotitolo con misura e periodo.
- [ ] Etichette dirette selettive, griglia recessiva, niente numero su ogni punto.

## Colore
- [ ] Neutro di default, accento solo per selezione.
- [ ] Categoriali ≤ 8, in ordine fisso, colore legato al topic e non alla posizione.
- [ ] Contrasto e distinguibilità per daltonici verificati con uno strumento, in chiaro e in
      scuro.
- [ ] Stati (gap, parziale, dati vecchi) con icona + testo, mai solo colore.

## Interazione e accessibilità
- [ ] Tooltip su ogni marca, area di hover più grande della marca.
- [ ] Navigazione da tastiera e focus visibile.
- [ ] "View as table" disponibile.
- [ ] Link agli articoli originali in nuova scheda con `rel="noopener noreferrer"`.
- [ ] Stati loading / empty (con motivo) / error presenti.

## Verifica visiva
- [ ] Screenshot a 360px, 768px, 1280px, tema chiaro e scuro: nessuna sovrapposizione di
      etichette, niente overflow, nessun elemento tagliato.
- [ ] Provato con dati reali che includono almeno un giorno No data e il giorno in corso.

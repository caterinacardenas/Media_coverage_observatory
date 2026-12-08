# Decisioni aperte: stato e proposta predefinita

Questo file è la fonte di verità sulle scelte di prodotto. Quando il team decide, cambia lo
stato in **Decided**, scrivi la decisione e aggiorna SKILL.md se cambia una regola.
Finché lo stato è **Proposed**, applica la proposta, ma segnalala come tale quando presenti
il lavoro.

---

## D1. Eventi o topic in primo piano?

**Stato**: Proposed

**Proposta**: topic come livello di navigazione, eventi come livello di spiegazione.
- Day overview e Topics over time partono dai topic.
- Gli eventi appaiono nel drill-down del topic e nella vista Peak & cause.
- Gli eventi orfani sono visibili in "Not grouped into a topic".

**Perché**:
- Gli eventi sono frammentati (recall basso) e brevi: una lista di eventi del giorno mostra
  spesso più righe per la stessa storia, e una serie temporale di eventi è quasi tutta vuota.
- I topic reggono nel tempo e sono più leggibili per un pubblico che non conosce il metodo.
- Gli eventi sono però la risposta giusta a "cosa è successo": per questo spiegano i picchi.

**Alternativa da valutare**: Day overview a livello di eventi, se i dati mostrano che in un
singolo giorno gli eventi sono abbastanza puliti. Test: su 10 giorni campione, contare
quante storie compaiono divise in più eventi nella top 10.

## D2. Quale misura?

**Stato**: Proposed

**Proposta**: vedi measures.md.
- Confronto tra gruppi: Outlets.
- Un gruppo nel tempo: Articles per day (minimo).
- Più topic nel tempo: Share of collected articles.
- "At least" esplicito in tooltip e tabelle, nessun rapporto calcolato tra gruppi.

**Dipendenza**: serve il totale degli articoli raccolti per giorno (da chiedere al backend se
non c'è).

**Da verificare con i dati**: che Outlets sia davvero meno sensibile alla frammentazione degli
articoli. Test: per alcune storie note divise in più gruppi, confrontare articoli e outlets
del gruppo più grande con quelli dell'unione dei gruppi.

## D3. Quali grafici?

**Stato**: Proposed

**Proposta**: vedi views.md.
- Panoramica del giorno: barre orizzontali ordinate, espandibili.
- Confronto tra temi nel tempo: small multiples a scala condivisa (≤ 8) o heatmap.
- Picchi e causa: colonne giornaliere + eventi del giorno selezionato con "First seen".
- Distribuzione tra testate: barre orizzontali ordinate + "Other".

## D4. Quanti elementi nella vista iniziale?

**Stato**: Proposed

| Vista | Iniziale | Massimo prima di cambiare forma |
|---|---|---|
| Day overview | 10 topic, 3 eventi per topic | lista completa con "Show all" |
| Topics over time | 5 topic, 30 giorni | 8 in small multiples, poi heatmap |
| Peak & cause | tutti gli eventi del giorno fino a 10 | "Show all" |
| Outlet distribution | 15 testate + Other | tabella completa |
| Event detail | 15 testate nella dot timeline, 50 articoli per pagina | tabella |

## D5. Libreria e framework

**Stato**: Open. Vedi library-choice.md. Non sceglierla senza chiedere.

## Interpretazioni assunte (da confermare)

- "Niente testi generati automaticamente sui grafici" è inteso come: niente didascalie,
  insight o frasi riassuntive generate. I **nomi** di eventi e topic prodotti dalla pipeline
  sono ammessi come etichette.
- "Highest day in this range" come giorno selezionato di default nella vista Peak & cause è
  considerato un fatto all'interno di un solo topic, non una classifica di crescita.
- "New on this day" (prima attività dell'evento = giorno selezionato) è considerato un fatto
  verificabile, non un indicatore di crescita.

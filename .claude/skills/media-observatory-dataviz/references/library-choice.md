# Scelta della libreria (decisione aperta)

Non scegliere la libreria in autonomia. Se il progetto non ne usa già una, presenta questo
confronto e chiedi. Verifica versioni e API correnti nella documentazione ufficiale prima di
scrivere codice: questo file non fissa versioni.

## Cosa serve a questo prodotto

Ordinati per importanza:
1. Controllo fine dei **valori mancanti** (linee interrotte, `null` ≠ 0) e delle **texture**
   (tratteggio per No data).
2. Formattazione date con fuso esplicito (Europe/Rome).
3. Small multiples con scala condivisa, heatmap, barre orizzontali, dot timeline.
4. Accessibilità: SVG o alternativa accessibile, tastiera, tabella alternativa.
5. Rendering lato server o statico possibile (sito pubblico, SEO, prestazioni).
6. Volumi modesti (decine di serie, centinaia di giorni, migliaia di punti al massimo nella
   dot timeline).

## Opzioni consigliate

| Opzione | Punti di forza | Limiti | Quando sceglierla |
|---|---|---|---|
| **Observable Plot** (+ D3 per i pezzi su misura) | Grammatica concisa, small multiples (facet) nativi, SVG, ottimo con dati mancanti, framework-agnostic | Interazioni avanzate da costruire a mano; meno componenti "pronti" | Scelta consigliata se il team vuole grafici editoriali precisi e un unico stile |
| **Apache ECharts** | Molto completo, tooltip/zoom/brush pronti, decal (texture) e ARIA integrati, canvas o SVG | Configurazione voluminosa, stile predefinito da ripulire molto | Se servono molte interazioni pronte e il team preferisce configurare invece di comporre |
| **visx** (React) | Primitive D3 come componenti React, controllo totale, SVG | Più codice da scrivere, serve React | Se il frontend è React e il team vuole componenti propri |
| **Vega-Lite** | Specifiche dichiarative JSON, facet e heatmap ottimi, buona base accademica | Personalizzazione fine e interazioni custom più laboriose | Se le specifiche dei grafici devono essere dati (es. generate o versionate) |

Sconsigliate per questo prodotto: librerie "dashboard" con stile fisso e poca gestione dei
valori mancanti, e qualunque libreria che trasformi `null` in zero senza opzione per
disattivarlo.

## Framework

La scelta del framework non dipende dai grafici, salvo:
- visx richiede React;
- per un sito pubblico prevalentemente di lettura, un framework con rendering statico o lato
  server riduce i tempi di caricamento; i grafici interattivi si possono idratare dopo.

## Dopo la scelta

Aggiorna D5 in open-decisions.md e aggiungi qui sotto una sezione "Pattern di codice" con:
- funzione unica di formattazione date (Europe/Rome);
- helper per serie con `null` sui giorni No data;
- definizione della texture "No data";
- token di colore (neutro, accento, categoriali in ordine fisso, sequenziale, stati) per tema
  chiaro e scuro;
- componente tooltip con formato "at least N".

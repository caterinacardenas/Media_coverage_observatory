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

## Pattern di codice (dopo la scelta di Observable Plot, 8 dicembre 2026)

- **File**: `observatory/static/charts.js` (grafici), `observatory/static/observatory.css` (token e
  stili), `observatory/static/vendor/` (d3 7.9.2 e Plot 0.6.19 UMD, con licenze), template in
  `observatory/templates/` (la vista per categorie usa ancora `templates/legacy/` e `chart.js`).
- **Dati**: ogni grafico è un `<figure data-viz>` con un `<script type="application/json">` e una
  tabella "View as table". Il JSON viene dal backend (`observatory/dashboard.py`): giorni con
  `status` (covered / partial / missing), `weekend` e `today` già calcolati in Europe/Rome.
- **Date**: i giorni civili `YYYY-MM-DD` si posizionano a mezzogiorno UTC e si formattano con
  `timeZone: "UTC"` (nessuno slittamento); gli istanti degli articoli si formattano con
  `timeZone: "Europe/Rome"`. Le mezzanotti di Roma per le griglie orarie arrivano dal backend
  (`reports.day_bounds`).
- **Serie**: `reports.daily_points` restituisce `None` solo per i giorni senza dati; un giorno
  parziale senza articoli vale 0. Nei grafici: `null` → banda tratteggiata, parziale → barra
  chiara con bordo tratteggiato.
- **Texture No data**: pattern SVG a 45° aggiunto a ogni grafico (`withHatch` in `charts.js`);
  in legenda la stessa texture (`hatch_swatch` in `macros.html`).
- **Colori**: solo variabili CSS (`--viz-mark`, `--viz-accent`, `--viz-context`, `--viz-hatch`,
  `--viz-weekend`, ...), passate a Plot come `var(--…)`, così il tema scuro funziona da solo.
  Valori validati con il validatore della skill dataviz (contrasto ≥ 3:1, separazione CVD).
- **CSP**: il sito vieta stili inline. Plot inserisce elementi `<style>`: `clean()` li rimuove e
  le stesse regole sono nella classe `.viz-plot` del CSS. Le barre HTML sono SVG con attributi,
  non `style="width: …"`.
- **Tooltip**: `Plot.tip` con `pointerX` (tutta la colonna è area di hover); testo "At least N
  articles", giorno in corso con ora dell'ultimo aggiornamento.

"use strict";
// Charts of the coverage and markets pages, drawn with Observable Plot.
// Level: company-days of the study. Measures: news compared with the company's usual level
// (standard deviations) and the gap between the shares' return and the market's (percentage points).
// Days are civil trading dates (no browser time-zone shift); a day without data stays empty
// (hatched), never zero; colors come from CSS variables so both themes apply.

(() => {
  const C = {
    mark: "var(--viz-mark)", accent: "var(--viz-accent)", context: "var(--viz-context)",
    ink: "var(--ink)", muted: "var(--muted)", grid: "var(--viz-grid)", track: "var(--viz-track)",
    surface: "var(--surface)", band: "var(--surface-sunken)",
  };
  const OFFSETS = [-2, -1, 0, 1, 2];
  const OFFSET_TEXT = { "-2": "2 days before", "-1": "1 day before", 0: "News day", 1: "1 day after", 2: "2 days after" };
  const QUESTIONS = { H1: "H1 · Same day", H2: "H2 · News first", H3: "H3 · Move first", H4: "H4 · Direction" };
  const civil = (day) => new Date(`${day}T12:00:00Z`);
  const dayShort = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric" });
  const dayLong = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric", year: "numeric" });
  const signed = (value, digits = 2) => (value > 0 ? "+" : value < 0 ? "−" : "") + Math.abs(value).toFixed(digits);
  const pp = (value) => `${signed(value)} pp`;
  const count = new Intl.NumberFormat("en-US");
  const SVG = "http://www.w3.org/2000/svg";
  let patterns = 0;

  // Plot adds <style> elements that the Content-Security-Policy blocks; the same rules live in CSS.
  function clean(node) {
    for (const style of node.querySelectorAll("style")) style.remove();
    node.classList.add("viz-plot");
    return node;
  }

  function hatch(build) {
    const id = `markets-hatch-${++patterns}`;
    const svg = clean(build(`url(#${id})`));
    const defs = document.createElementNS(SVG, "defs");
    defs.innerHTML = `<pattern id="${id}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">` +
      `<line x1="0" y1="0" x2="0" y2="5" stroke="var(--viz-hatch)" stroke-width="1.4"></line></pattern>`;
    (svg.tagName.toLowerCase() === "svg" ? svg : svg.querySelector("svg")).prepend(defs);
    return svg;
  }

  function legend(name, items) {
    const list = document.querySelector(`[data-legend="${name}"]`);
    if (!list) return;
    list.innerHTML = items.map(([shape, text]) => `<li>${shape}${text}</li>`).join("");
  }
  const KEY = {
    dot: (color, hollow = false) => `<svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="4.5" fill="${hollow ? "none" : color}" stroke="${color}" stroke-width="1.5"></circle></svg>`,
    diamond: (color) => `<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M7 1.5 12.5 7 7 12.5 1.5 7z" fill="none" stroke="${color}" stroke-width="1.5"></path></svg>`,
    line: (color, dashed = false) => `<svg class="mkey-line" viewBox="0 0 22 12" aria-hidden="true"><line x1="0" y1="6" x2="22" y2="6" stroke="${color}" stroke-width="2"${dashed ? ' stroke-dasharray="4 3"' : ""}></line></svg>`,
    bar: (color) => `<svg viewBox="0 0 14 14" aria-hidden="true"><rect x="2" y="2" width="10" height="10" rx="1.5" fill="${color}"></rect></svg>`,
    hatch: () => `<svg viewBox="0 0 14 14" aria-hidden="true"><defs><pattern id="key-hatch-m" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="4" stroke="var(--viz-hatch)" stroke-width="1.3"></line></pattern></defs><rect x="1" y="1" width="12" height="12" fill="url(#key-hatch-m)" stroke="var(--viz-axis)" stroke-width="0.5"></rect></svg>`,
  };

  const widthOf = (node) => Math.max(280, Math.floor(node.getBoundingClientRect().width));
  const narrow = (width) => width < 560;

  // ---------- Overview ----------

  // Days are grouped into five bands of news compared with the usual level. In each band the
  // black dot sits at the band's middle day (median news level) and at the band's median gap:
  // medians, like the rank correlation behind the answers, are not pulled by a few extreme days,
  // so the line uses the same days as the estimate, results announcements included.
  const BANDS = [
    { low: -Infinity, high: -1, label: "Below −1", short: "< −1" }, { low: -1, high: 0, label: "−1 to 0", short: "−1–0" },
    { low: 0, high: 1, label: "0 to 1", short: "0–1" }, { low: 1, high: 2, label: "1 to 2", short: "1–2" },
    { low: 2, high: Infinity, label: "Above 2: big news", short: "Big news" },
  ];

  function bandScatter(node, source, { size = true, href = null, selected = null, compact = null, height = null, tipName = true,
    xDomain = null, yDomain = null, yLabel = null, moveText = "Gap from the market" } = {}) {
    const width = widthOf(node);
    const short = compact === null ? narrow(width) : compact;
    const points = source.filter((row) => row.z !== null && row.gap !== null)
      .map((row) => ({ ...row, y: size ? Math.abs(row.gap) : row.gap }));
    const extent = d3.extent(points, (row) => row.z);
    const [left, right] = xDomain || [Math.min(-3, Math.floor(extent[0] ?? -3)), Math.max(5, Math.ceil(extent[1] ?? 5))];
    const middles = BANDS.map((band) => {
      const rows = points.filter((row) => row.z > band.low && row.z <= band.high);
      if (rows.length < 3) return null;
      return { z: d3.median(rows, (row) => row.z), y: d3.median(rows, (row) => row.y), n: rows.length, band };
    }).filter(Boolean);
    const shaded = BANDS.map((band, index) => ({ ...band, x1: Math.max(band.low, left), x2: Math.min(band.high, right), index }));
    const dayLink = href ? { href } : {};
    return clean(Plot.plot({
      width, height: height || (short ? 300 : 380), marginLeft: 46, marginBottom: 42, marginTop: 46,
      x: { label: short ? "More news than usual (sd) →" : "News compared with the company’s usual level (standard deviations) →", domain: [left, right], grid: false },
      y: { label: yLabel || (size ? "↑ Gap from the market, percentage points" : "↑ Better than the market · percentage points · worse ↓"), grid: true, zero: size, ...(yDomain ? { domain: yDomain } : {}) },
      marks: [
        Plot.rectX(shaded.filter((band) => band.index % 2 === 0), { x1: "x1", x2: "x2", fill: C.band, fillOpacity: 0.75 }),
        Plot.ruleX([-1, 0, 1, 2], { stroke: C.muted, strokeOpacity: 0.35, strokeDasharray: "3 3" }),
        Plot.text(shaded, { x: (band) => (band.x1 + band.x2) / 2, frameAnchor: "top", dy: -7, text: (band) => short ? band.short : band.label, fill: C.muted, fontSize: short ? 9 : 11 }),
        Plot.ruleY([0], { stroke: C.muted }),
        Plot.dot(points.filter((row) => !row.results), { x: "z", y: "y", r: short ? 2.3 : 2.8, fill: (row) => row.day === selected ? C.accent : C.context, fillOpacity: selected ? 0.8 : 0.5, ...dayLink }),
        Plot.dot(points.filter((row) => row.results), { x: "z", y: "y", r: short ? 3.4 : 4, symbol: "diamond", stroke: C.context, strokeWidth: 1.3, ...dayLink }),
        Plot.line(middles, { x: "z", y: "y", stroke: C.ink, strokeWidth: 2 }),
        Plot.dot(middles, { x: "z", y: "y", r: 4.5, fill: C.ink, stroke: C.surface, strokeWidth: 1.5 }),
        Plot.tip(points, Plot.pointer({
          x: "z", y: "y",
          title: (row) => `${tipName ? row.ticker + " · " : ""}News: ${dayLong.format(civil(row.day))}\n${row.articles === null ? "No article count" : count.format(row.articles) + " articles found"}\n` +
            `News vs usual: ${signed(row.z, 1)} sd\n${moveText}${row.moveDay && row.moveDay !== row.day ? " (" + dayLong.format(civil(row.moveDay)) + ")" : ""}: ${pp(row.gap)}${row.results ? "\nResults announcement period" : ""}`,
        })),
      ],
    }));
  }

  // One panel per question: the news of a day paired with the move of the same, next or previous
  // trading day, exactly as the estimates in the answers pair them.
  const PANELS = {
    H1: { lag: 0, size: true, move: "Move the same day" },
    H2: { lag: 1, size: true, move: "Move the next trading day" },
    H3: { lag: -1, size: true, move: "Move the previous trading day" },
    H4: { lag: 0, size: false, move: "Move the same day" },
  };

  function pairedPoints(points, lag, withoutResults) {
    const byTicker = d3.group(points, (row) => row.ticker);
    const rows = [];
    for (const days of byTicker.values()) {
      days.forEach((row, index) => {
        const other = days[index + lag];
        if (!other) return;
        const results = row.results || other.results;
        if (withoutResults && results) return;
        rows.push({ ...row, gap: other.gap, moveDay: other.day, results });
      });
    }
    return rows;
  }

  function scatterPanel(node, data, id, withoutResults) {
    const panel = PANELS[id];
    const width = widthOf(node);
    const all = data.points.filter((row) => row.z !== null);
    const extent = d3.extent(all, (row) => row.z);
    const xDomain = [Math.min(-3, Math.floor(extent[0] ?? -3)), Math.max(5, Math.ceil(extent[1] ?? 5))];
    const gaps = data.points.filter((row) => row.gap !== null).map((row) => row.gap);
    const reach = Math.ceil(d3.max(gaps, Math.abs) || 1);
    const rows = pairedPoints(data.points, panel.lag, withoutResults);
    return bandScatter(node, rows, {
      size: panel.size, compact: width < 600, height: width < 600 ? 280 : 320, xDomain,
      yDomain: panel.size ? [0, reach] : [-reach, reach],
      yLabel: panel.size ? "↑ Gap from the market, points" : "↑ Better than the market · points · worse ↓",
      moveText: panel.move,
    });
  }

  function scatterLegend(name = "scatter") {
    legend(name, [
      [KEY.dot("var(--viz-context)"), name === "scatter" ? "One company on one trading day" : "One trading day"],
      [KEY.diamond("var(--viz-context)"), "Results announcement or the day after"],
      [KEY.line("var(--ink)"), "Middle of each band: median news level and median gap"],
    ]);
  }

  function intervalMarks(rows, color, { dashed = false, shift = 0, symbol = "circle" } = {}) {
    const usable = rows.filter((row) => row.value !== null);
    return [
      Plot.ruleX(usable.filter((row) => row.low !== undefined), { x: (row) => row.x + shift, y1: "low", y2: "high", stroke: color, strokeWidth: 2.5, strokeOpacity: 0.55 }),
      Plot.line(usable, { x: (row) => row.x + shift, y: "value", stroke: color, strokeWidth: 1.5, strokeDasharray: dashed ? "4 3" : null }),
      Plot.dot(usable, { x: (row) => row.x + shift, y: "value", r: 4.5, symbol, fill: dashed ? C.surface : color, stroke: color, strokeWidth: 2 }),
    ];
  }

  const asRows = (series, scale = 1) => series.points.map((point, index) => ({
    x: OFFSETS[index], n: series.n ? series.n[index] : null,
    value: point ? point[0] * scale : null,
    low: point && point.length === 3 ? point[1] * scale : undefined,
    high: point && point.length === 3 ? point[2] * scale : undefined,
  }));

  function eventChart(node, data, view, withResults) {
    const width = widthOf(node);
    const source = withResults ? data.event_all : data.event;
    const xAxis = { label: null, domain: [-2.5, 2.5], ticks: OFFSETS, tickFormat: (value) => narrow(width) ? String(value === 0 ? "News day" : signed(value, 0)) : OFFSET_TEXT[value] };
    const base = { width, height: narrow(width) ? 300 : 360, marginLeft: 46, marginBottom: 34, x: xAxis };
    const newsDay = Plot.rectX([0], { x1: -0.42, x2: 0.42, fill: C.band, fillOpacity: 0.8 });
    const big = asRows(source.series[0]);
    const usual = asRows(source.series[1]);
    if (view === "each") {
      const events = source.events.flatMap((event, number) => event.gaps.map((gap, index) => gap === null ? null : ({
        x: OFFSETS[index] + (((number * 0.618) % 1) - 0.5) * 0.5, y: Math.abs(gap), gap, event, offset: OFFSETS[index],
      }))).filter(Boolean);
      legend("event", [
        [KEY.dot("var(--viz-mark)", true), `One big news day (${source.events.length} in all)`],
        [KEY.line("var(--viz-mark)"), "Their average"],
        [KEY.line("var(--viz-context)", true), "Average of usual news days"],
      ]);
      const counts = OFFSETS.map((offset, index) => ({ x: offset, n: source.events.filter((event) => event.gaps[index] !== null).length }));
      return clean(Plot.plot({
        ...base, marginBottom: 50,
        y: { label: "↑ Gap from the market, percentage points", grid: true },
        marks: [newsDay,
          Plot.dot(events, { x: "x", y: "y", r: 3.2, stroke: C.mark, strokeWidth: 1.2, symbol: (row) => row.event.results ? "diamond" : "circle" }),
          Plot.ruleY(big.filter((row) => row.value !== null), { x1: (row) => row.x - 0.32, x2: (row) => row.x + 0.32, y: "value", stroke: C.mark, strokeWidth: 3 }),
          Plot.ruleY(usual.filter((row) => row.value !== null), { x1: (row) => row.x - 0.32, x2: (row) => row.x + 0.32, y: "value", stroke: C.context, strokeWidth: 2, strokeDasharray: "4 3" }),
          Plot.ruleY([0], { stroke: C.muted }),
          Plot.text(counts, { x: "x", frameAnchor: "bottom", dy: 44, text: (row) => `${row.n} days`, fill: C.muted }),
          Plot.tip(events, Plot.pointer({ x: "x", y: "y",
            title: (row) => `${row.event.ticker} · big news on ${dayLong.format(civil(row.event.day))}\n${OFFSET_TEXT[row.offset]}: ${pp(row.gap)}` }))],
      }));
    }
    legend("event", [
      [KEY.dot("var(--viz-mark)"), `Around big news days (${source.events ? source.events.length : "—"})`],
      [KEY.dot("var(--viz-context)", true), `Around usual news days (${source.usual_days || "—"})`],
      [KEY.line("var(--muted)"), "Bars: 95% range of each average"],
    ]);
    return clean(Plot.plot({
      ...base,
      y: { label: "↑ Average gap from the market, percentage points", grid: true, zero: true },
      marks: [newsDay, ...intervalMarks(big, C.mark, { shift: -0.1 }), ...intervalMarks(usual, C.context, { shift: 0.1, dashed: true }),
        Plot.tip([...big.map((row) => ({ ...row, group: "Big news days" })), ...usual.map((row) => ({ ...row, group: "Usual news days" }))]
          .filter((row) => row.value !== null), Plot.pointer({ x: (row) => row.x + (row.group === "Big news days" ? -0.1 : 0.1), y: "value",
          title: (row) => `${row.group} · ${OFFSET_TEXT[row.x]}\nAverage gap: ${row.value.toFixed(2)} pp${row.low !== undefined ? `\n95% range: ${row.low.toFixed(2)} to ${row.high.toFixed(2)}` : ""}${row.n ? `\nBased on ${count.format(row.n)} company-days` : ""}` }))],
    }));
  }

  // Horizontal "forest" rows: estimate, 95% range, zero line and a band of negligible values.
  function forest(rows, { width, label, href = null, marginLeft }) {
    const values = rows.flatMap((row) => [row.low, row.high, row.value]).filter((value) => value !== null && value !== undefined);
    const reach = Math.max(0.3, ...values.map(Math.abs)) * 1.1;
    return clean(Plot.plot({
      width, height: 36 * rows.length + 46, marginLeft, marginRight: 16, marginBottom: 38,
      x: { domain: [-reach, reach], label, grid: true, ticks: width < 560 ? 5 : 9, tickFormat: (value) => d3.format("+.2~f")(value).replace("-", "−").replace("+0", value === 0 ? "0" : "+0") },
      y: { domain: rows.map((row) => row.label), label: null, tickSize: 0 },
      marks: [
        Plot.rectX([0], { x1: -0.1, x2: 0.1, fill: C.band, fillOpacity: 0.9 }),
        Plot.ruleX([0], { stroke: C.muted }),
        Plot.ruleY(rows.filter((row) => row.low !== undefined), { y: "label", x1: "low", x2: "high", stroke: (row) => row.crosses ? C.context : C.mark, strokeWidth: 3, strokeLinecap: "round" }),
        Plot.dot(rows.filter((row) => row.value !== null), { y: "label", x: "value", r: 6, fill: (row) => row.crosses ? C.context : C.mark, stroke: C.surface, strokeWidth: 1.5, href }),
        Plot.tip(rows.filter((row) => row.value !== null), Plot.pointerY({ y: "label", x: "value",
          title: (row) => `${row.label}\nEstimate: ${signed(row.value)}${row.low !== undefined ? `\n95% range: ${signed(row.low)} to ${signed(row.high)}` : ""}${row.n ? `\nPairs: ${count.format(row.n)}` : ""}` })),
      ],
    }));
  }

  const forestRow = (label, point, n = null) => ({
    label, n, value: point ? point[0] : null,
    low: point && point.length === 3 ? point[1] : undefined, high: point && point.length === 3 ? point[2] : undefined,
    crosses: !point || point.length < 3 || (point[1] <= 0 && point[2] >= 0),
  });

  function answersChart(node, data, withoutResults) {
    const width = widthOf(node);
    const rows = data.hypotheses.map((item) => forestRow(QUESTIONS[item.id] || item.id,
      withoutResults ? item.without_earnings : (item.estimate === null ? null : [item.estimate, ...(item.interval || [])]), item.n));
    return forest(rows, { width, marginLeft: 120, label: narrow(width) ? "Link, −1 to +1 →" : "← Negative link · estimate with 95% range · positive link →" });
  }

  function companiesChart(node, data) {
    const width = widthOf(node);
    const rows = data.companies.map((company) => ({
      ...forestRow(company.name, company.estimate === null ? null : [company.estimate, ...(company.interval || [])], company.n),
      ticker: company.ticker,
    }));
    const base = document.querySelector("[data-markets-base]");
    const prefix = base ? base.dataset.marketsBase : "/markets";
    return forest(rows, { width, marginLeft: narrow(width) ? 120 : 170, href: (row) => `${prefix}/${encodeURIComponent(row.ticker)}`,
      label: narrow(width) ? "Same-day link →" : "← Smaller moves with more news · same-day link · bigger moves →" });
  }

  // ---------- Company page ----------

  function dayTicks(days, width) {
    const room = Math.max(1, Math.floor(width / 64));
    const step = Math.max(1, Math.ceil(days.length / room));
    return days.filter((_, index) => (days.length - 1 - index) % step === 0).map((day) => day.day);
  }

  function timeline(kind, node, payload) {
    const width = widthOf(node);
    const days = payload.days;
    const domain = days.map((day) => day.day);
    const x = { type: "band", domain, padding: 0.18, ticks: dayTicks(days, width), tickFormat: (day) => dayShort.format(civil(day)), label: null };
    const margin = { width, marginLeft: 50, marginRight: 12 };
    const link = (day) => `?day=${day.day}#day-articles`;
    const selected = (day) => day.day === payload.selected;
    if (kind === "articles") {
      const known = days.filter((day) => day.articles !== null);
      const top = d3.max(known, (day) => day.articles) || 1;
      return hatch((pattern) => Plot.plot({
        ...margin, height: 190, marginBottom: 26, x, y: { label: null, grid: true, domain: [0, top * 1.18], tickFormat: (value) => count.format(value) },
        marks: [
          Plot.barY(days.filter((day) => day.articles === null), { x: "day", y: top * 1.18, fill: pattern }),
          Plot.barY(known, { x: "day", y: "articles", fill: (day) => selected(day) ? C.accent : C.mark, href: link, ariaLabel: (day) => `${dayLong.format(civil(day.day))}: ${count.format(day.articles)} articles` }),
          Plot.dot(known.filter((day) => day.peak), { x: "day", y: "articles", dy: -7, r: 3.2, fill: C.ink }),
          Plot.dot(days.filter((day) => day.announcement), { x: "day", y: top * 1.1, symbol: "diamond", r: 4.5, stroke: C.ink, strokeWidth: 1.5 }),
          Plot.ruleY([0], { stroke: C.muted }),
          Plot.tip(days, Plot.pointerX({ x: "day", y: (day) => day.articles ?? 0, title: (day) => `${dayLong.format(civil(day.day))}\n` +
            (day.articles === null ? "No data" : `${count.format(day.articles)} articles found`) + (day.peak ? "\nBig news day" : "") + (day.announcement ? "\nResults announcement" : "") + "\nSelect to read the headlines" })),
        ],
      }));
    }
    if (kind === "gaps") {
      const known = days.filter((day) => day.gap !== null);
      const reach = Math.max(2, d3.max(known, (day) => Math.abs(day.gap)) || 2);
      return hatch((pattern) => Plot.plot({
        ...margin, height: 150, marginBottom: 26, x, y: { label: null, grid: true, domain: [-reach, reach], tickFormat: (value) => signed(value, 0) },
        marks: [
          Plot.barY(days.filter((day) => day.gap === null), { x: "day", y1: -reach, y2: reach, fill: pattern }),
          Plot.barY(known, { x: "day", y: "gap", fill: (day) => selected(day) ? C.accent : C.context, href: link }),
          Plot.ruleY([0], { stroke: C.muted }),
          Plot.tip(known, Plot.pointerX({ x: "day", y: "gap", title: (day) => `${dayLong.format(civil(day.day))}\nGap from the market: ${pp(day.gap)}` })),
        ],
      }));
    }
    const lines = days.flatMap((day) => [
      { day: day.day, value: day.close, series: "Shares" }, { day: day.day, value: day.spy, series: "SPY" },
    ]);
    const known = lines.filter((row) => row.value !== null);
    return clean(Plot.plot({
      ...margin, height: 170, marginBottom: 30, x, y: { label: null, grid: true, domain: d3.extent([...known.map((row) => row.value), 100]) },
      marks: [
        Plot.ruleY([100], { stroke: C.muted, strokeDasharray: "2 3" }),
        Plot.ruleX(days.filter(selected), { x: "day", stroke: C.accent, strokeWidth: 2 }),
        Plot.lineY(lines.filter((row) => row.series === "SPY"), { x: "day", y: "value", stroke: C.context, strokeWidth: 1.8, strokeDasharray: "4 3" }),
        Plot.lineY(lines.filter((row) => row.series === "Shares"), { x: "day", y: "value", stroke: C.mark, strokeWidth: 2 }),
        Plot.tip(days, Plot.pointerX({ x: "day", y: (day) => day.close ?? day.spy ?? 100, title: (day) => `${dayLong.format(civil(day.day))}\n` +
          `Shares: ${day.close ?? "no data"}\nSPY: ${day.spy ?? "no data"}` })),
      ],
    }));
  }

  function companyScatter(node, payload) {
    return bandScatter(node, payload.days, { size: true, href: (day) => `?day=${day.day}#day-articles`, selected: payload.selected, tipName: false });
  }

  // Calendar heatmap: companies × trading days. Classes follow the study's own definitions
  // (usual = within 1 sd, big news day = above 2 sd), so the colors read as words, not as a ramp.
  function resolved(variable) {
    return getComputedStyle(document.documentElement).getPropertyValue(variable).trim();
  }

  const NEWS_CLASSES = [
    { label: "Less than usual", test: (z) => z < -1 },
    { label: "Usual", test: (z) => z <= 1 },
    { label: "More than usual", test: (z) => z <= 2 },
    { label: "Big news day", test: () => true },
  ];
  const MOVE_CLASSES = [
    { label: "2 points or more below the market", test: (g) => g < -2 },
    { label: "1 to 2 points below", test: (g) => g < -1 },
    { label: "Within 1 point of the market", test: (g) => g <= 1 },
    { label: "1 to 2 points above", test: (g) => g <= 2 },
    { label: "2 points or more above the market", test: () => true },
  ];

  function calendarColors(view) {
    const surface = resolved("--surface");
    const mark = resolved("--viz-mark");
    const accent = resolved("--viz-accent");
    const toward = (color, amount) => d3.interpolateRgb(surface, color)(amount);
    if (view === "moves") return [accent, toward(accent, 0.45), resolved("--viz-track"), toward(mark, 0.45), mark];
    return [resolved("--viz-track"), toward(mark, 0.25), toward(mark, 0.6), mark];
  }

  function calendar(node, data, view) {
    const width = widthOf(node);
    const moves = view === "moves";
    const classes = moves ? MOVE_CLASSES : NEWS_CLASSES;
    const colors = calendarColors(view);
    const names = Object.fromEntries(data.companies.map((company) => [company.ticker, company.name]));
    const rows = data.points.map((row) => {
      const value = moves ? row.gap : row.z;
      const index = value === null ? -1 : classes.findIndex((item) => item.test(value));
      return { ...row, name: names[row.ticker] || row.ticker, value, index };
    });
    const days = [...new Set(rows.map((row) => row.day))].sort();
    const order = data.companies.map((company) => company.name);
    const base = node.dataset.marketsBase || "/markets";
    const compact = narrow(width);
    legend("calendar", [
      ...classes.map((item, index) => [KEY.bar(colors[index]), item.label]),
      ...(moves ? [[KEY.dot("var(--ink)"), "Big news day"]] : []),
      [KEY.diamond("var(--ink)"), "Results announcement"], [KEY.hatch(), "No data"],
    ]);
    return hatch((pattern) => Plot.plot({
      width, height: 30 * order.length + 40, marginLeft: compact ? 52 : 150, marginRight: 8, marginBottom: 28,
      x: { type: "band", domain: days, padding: 0.08, ticks: dayTicks(days.map((day) => ({ day })), width), tickFormat: (day) => dayShort.format(civil(day)), label: null },
      y: { domain: order, label: null, tickSize: 0, padding: 0.1, tickFormat: compact ? (name) => (data.companies.find((company) => company.name === name) || {}).ticker || name : (name) => name },
      marks: [
        Plot.cell(rows.filter((row) => row.index < 0), { x: "day", y: "name", fill: pattern }),
        Plot.cell(rows.filter((row) => row.index >= 0), {
          x: "day", y: "name", fill: (row) => colors[row.index], inset: 0.5,
          href: (row) => `${base}/${encodeURIComponent(row.ticker)}?day=${row.day}#day-articles`,
        }),
        Plot.dot(rows.filter((row) => row.peak), { x: "day", y: "name", r: compact ? 1.6 : 2.4, fill: moves ? C.ink : C.surface }),
        Plot.dot(rows.filter((row) => row.announcement), { x: "day", y: "name", r: compact ? 3 : 4.5, symbol: "diamond", stroke: C.ink, strokeWidth: 1.3 }),
        Plot.tip(rows, Plot.pointer({ x: "day", y: "name", title: (row) => `${row.name} · ${dayLong.format(civil(row.day))}\n` +
          (row.articles === null ? "No article count" : `${count.format(row.articles)} articles found`) +
          (row.z === null ? "" : `\nNews vs usual: ${signed(row.z, 1)} sd`) + (row.gap === null ? "\nNo price data" : `\nGap from the market: ${pp(row.gap)}`) +
          (row.peak ? "\nBig news day" : "") + (row.announcement ? "\nResults announcement" : "") + "\nSelect to open the company on this day" })),
      ],
    }));
  }

  // ---------- Wiring ----------

  const state = { views: {}, options: {} };

  function draw() {
    const overview = document.getElementById("markets-data");
    if (overview) {
      const data = JSON.parse(overview.textContent);
      const charts = {
        calendar: (node) => calendar(node, data, state.views.calendar || "news"),
        "scatter-H1": (node) => scatterPanel(node, data, "H1", !!state.options.clean),
        "scatter-H2": (node) => scatterPanel(node, data, "H2", !!state.options.clean),
        "scatter-H3": (node) => scatterPanel(node, data, "H3", !!state.options.clean),
        "scatter-H4": (node) => scatterPanel(node, data, "H4", !!state.options.clean),
        event: (node) => eventChart(node, data, state.views.event || "average", !!state.options["event-results"]),
        answers: (node) => answersChart(node, data, !!state.options.clean),
        companies: (node) => companiesChart(node, data),
      };
      scatterLegend();
      for (const node of document.querySelectorAll("[data-chart]")) {
        const build = charts[node.dataset.chart];
        if (!build) continue;
        try {
          node.replaceChildren(build(node));
        } catch (error) {
          // A results file written before this chart existed: say so instead of drawing a broken chart.
          const note = document.createElement("p");
          note.className = "empty";
          note.textContent = "This chart will appear after the next results update.";
          node.replaceChildren(note);
          console.warn(error);
        }
      }
    }
    const company = document.getElementById("company-data");
    if (company) {
      const payload = JSON.parse(company.textContent);
      payload.selected = state.selected || payload.selected;
      for (const node of document.querySelectorAll("[data-chart]")) {
        const kind = node.dataset.chart;
        node.replaceChildren(kind === "company-scatter" ? companyScatter(node, payload) : timeline(kind, node, payload));
      }
      scatterLegend("company-scatter");
      legend("timeline", [
        [KEY.bar("var(--viz-mark)"), "Articles found"], [KEY.bar("var(--viz-accent)"), "Selected day"],
        [KEY.dot("var(--ink)"), "Big news day"], [KEY.diamond("var(--ink)"), "Results announcement"],
        [KEY.line("var(--viz-mark)"), "Shares"], [KEY.line("var(--viz-context)", true), "SPY (the market)"], [KEY.hatch(), "No data"],
      ]);
    }
  }

  // Parts of the page that belong to one view only (a table of averages, a note on the colors).
  function syncViews() {
    for (const node of document.querySelectorAll("[data-only-view]")) {
      const [chart, views] = node.dataset.onlyView.split(":");
      node.hidden = !views.split(",").includes(state.views[chart] || node.dataset.defaultView);
    }
  }

  // Selecting a day on the company page swaps the headlines without reloading the page.
  async function selectDay(url) {
    const target = new URL(url, window.location.href);
    const section = document.getElementById("day-articles");
    if (!section || target.pathname !== window.location.pathname) return false;
    const fragment = new URL(target);
    fragment.searchParams.set("fragment", "articles");
    try {
      const response = await fetch(fragment, { headers: { Accept: "text/html" } });
      if (!response.ok) return false;
      section.innerHTML = await response.text();
    } catch {
      return false;
    }
    state.selected = target.searchParams.get("day");
    history.replaceState(null, "", `${target.pathname}${target.search}#day-articles`);
    draw();
    section.scrollIntoView({ behavior: "smooth", block: "start" });
    return true;
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-switch] button");
    if (button) {
      const group = button.closest("[data-switch]");
      for (const other of group.querySelectorAll("button")) other.setAttribute("aria-pressed", String(other === button));
      state.views[group.dataset.switch] = button.dataset.view;
      syncViews();
      draw();
      return;
    }
    const link = event.target.closest("a");
    if (!link || !document.getElementById("company-data") || event.metaKey || event.ctrlKey || event.shiftKey) return;
    const href = link.getAttribute("href") || "";
    if (!href.startsWith("?day=")) return;
    event.preventDefault();
    selectDay(href).then((done) => { if (!done) window.location.href = href; });
  });

  document.addEventListener("change", (event) => {
    const option = event.target.closest("[data-option]");
    if (!option) return;
    state.options[option.dataset.option] = option.checked;
    for (const twin of document.querySelectorAll(`[data-option="${option.dataset.option}"]`)) twin.checked = option.checked;
    draw();
  });

  let resizing = null;
  let lastWidth = window.innerWidth;
  window.addEventListener("resize", () => {
    if (window.innerWidth === lastWidth) return;
    lastWidth = window.innerWidth;
    clearTimeout(resizing);
    resizing = setTimeout(draw, 150);
  });
  const start = () => { syncViews(); draw(); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();

"use strict";
// Charts of the main dashboard, drawn with Observable Plot.
// Rules (skill media-observatory-dataviz): days are civil dates in Rome time, never shifted by the
// browser's time zone; a day without data stays empty (hatched), never zero; group counts read
// as minimums ("at least"); colors come from CSS variables so light and dark themes both apply.

(() => {
  const SVG = "http://www.w3.org/2000/svg";
  const count = new Intl.NumberFormat("en-US");
  // Civil days ("2026-12-07") are placed at UTC noon and formatted in UTC: no browser shift.
  const civil = (day) => new Date(`${day}T12:00:00Z`);
  const dayShort = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric" });
  const dayLong = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric" });
  // Instants (article times) are formatted in Rome time.
  const romeDay = new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Rome", weekday: "short", month: "short", day: "numeric" });
  const romeClock = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Rome", hour: "2-digit", minute: "2-digit" });
  const romeFull = new Intl.DateTimeFormat("en-US", {
    timeZone: "Europe/Rome", weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false,
  });

  const COLORS = {
    mark: "var(--viz-mark)", accent: "var(--viz-accent)", context: "var(--viz-context)",
    grid: "var(--viz-grid)", axis: "var(--viz-axis)", weekend: "var(--viz-weekend)", surface: "var(--surface)",
  };
  let patternCount = 0;

  const plural = (value, word) => `${count.format(value)} ${word}${value === 1 ? "" : "s"}`;

  let updated = null;

  function dayName(day) {
    if (!day.today) return dayLong.format(civil(day.day));
    return `${dayLong.format(civil(day.day))} (today, partial${updated ? `, updated ${updated} Rome time` : ""})`;
  }

  // Plot adds <style> elements that the site's Content-Security-Policy blocks: the same rules
  // live in observatory.css (.viz-plot), so the elements are dropped before insertion.
  function clean(node) {
    for (const style of node.querySelectorAll("style")) style.remove();
    return node;
  }

  function addHatch(svg) {
    const id = `viz-hatch-${++patternCount}`;
    const defs = document.createElementNS(SVG, "defs");
    const pattern = document.createElementNS(SVG, "pattern");
    pattern.setAttribute("id", id);
    pattern.setAttribute("width", "5");
    pattern.setAttribute("height", "5");
    pattern.setAttribute("patternUnits", "userSpaceOnUse");
    pattern.setAttribute("patternTransform", "rotate(45)");
    const line = document.createElementNS(SVG, "line");
    line.setAttribute("x1", "0");
    line.setAttribute("y1", "0");
    line.setAttribute("x2", "0");
    line.setAttribute("y2", "5");
    line.setAttribute("stroke", "var(--viz-hatch)");
    line.setAttribute("stroke-width", "1.4");
    pattern.append(line);
    defs.append(pattern);
    svg.prepend(defs);
    return `url(#${id})`;
  }

  // Plot builds marks before we can add <defs>, so the hatch id is reserved first and the
  // pattern is attached to the finished SVG.
  function withHatch(build) {
    const id = `viz-hatch-${patternCount + 1}`;
    const svg = clean(build(`url(#${id})`));
    addHatch(svg);
    return svg;
  }

  function tickLabels(days, width) {
    const room = Math.max(1, Math.floor(width / 52));
    const step = Math.max(1, Math.ceil(days.length / room));
    const last = days.length - 1;
    return (value) => {
      const index = days.indexOf(value);
      return (last - index) % step === 0 ? dayShort.format(civil(value)) : "";
    };
  }

  function integerTicks(maximum) {
    return (value) => (Number.isInteger(value) ? count.format(value) : "");
  }

  // Daily columns shared by the small multiples, the topic chart and the context strip.
  function dailyColumns({ days, points, width, height, maximum, fill, hatch, selected = null, urls = null,
    tip, ariaLabel, xAxis = true, marginLeft = 40 }) {
    const keys = days.map((day) => day.day);
    const rows = days.map((day, index) => ({ ...day, value: points[index] }));
    const top = Math.max(1, maximum);
    // Weekend backgrounds fill the whole day slot, so Saturday and Sunday read as one period.
    const padding = 0.18;
    const step = (width - marginLeft - 6) / (keys.length + padding);
    const spread = -(step * padding) / 2 - 0.5;
    const marks = [
      Plot.barY(rows.filter((row) => row.weekend), {
        x: "day", y: top, fill: COLORS.weekend, insetLeft: spread, insetRight: spread,
      }),
      Plot.barY(rows.filter((row) => row.value === null), { x: "day", y: top, fill: hatch }),
      Plot.ruleY([0], { stroke: COLORS.axis }),
      // Complete days: solid. Partial days (today included): lighter fill with a dashed outline.
      Plot.barY(rows.filter((row) => row.value > 0 && row.status === "covered"), {
        x: "day", y: "value", fill: (row) => (row.day === selected ? COLORS.accent : fill),
      }),
      Plot.barY(rows.filter((row) => row.value > 0 && row.status !== "covered"), {
        x: "day", y: "value", fill: (row) => (row.day === selected ? COLORS.accent : fill), fillOpacity: 0.4,
        stroke: (row) => (row.day === selected ? COLORS.accent : fill), strokeDasharray: "3 2", strokeWidth: 1,
      }),
    ];
    if (selected) {
      const chosen = rows.find((row) => row.day === selected);
      if (chosen) {
        marks.push(Plot.text([chosen], {
          x: "day", y: (row) => row.value ?? 0, text: () => "Selected", dy: -8,
          fill: COLORS.accent, fontWeight: 650, fontSize: 10,
        }));
      }
    }
    if (urls) {
      // Full-height transparent targets: every day is clickable, also short or empty ones.
      marks.push(Plot.barY(rows.map((row, index) => ({ ...row, url: urls[index] })), {
        x: "day", y: top, fill: "transparent", href: "url",
        ariaLabel: (row) => `${tip(row)}. Show this day's events.`,
      }));
    }
    marks.push(Plot.tip(rows, Plot.pointerX({ x: "day", y: (row) => row.value ?? 0, title: tip, fontSize: 12 })));
    return Plot.plot({
      width, height, marginLeft, marginRight: 6, marginTop: selected ? 16 : 8, marginBottom: xAxis ? 24 : 6,
      className: "viz-plot",
      ariaLabel,
      x: { type: "band", domain: keys, padding, label: null, tickSize: 0, axis: xAxis ? "bottom" : null,
        tickFormat: tickLabels(keys, width - marginLeft) },
      y: { domain: [0, top], nice: true, ticks: 3, grid: true, label: null, tickFormat: integerTicks(top) },
      marks,
    });
  }

  function groupTip(row) {
    const name = dayName(row);
    if (row.value === null) return `${name}\nNo data collected`;
    if (row.value === 0) return `${name}\nNo articles collected${row.status === "covered" || row.today ? "" : " (partial day)"}`;
    return `${name}\nAt least ${plural(row.value, "article")}${row.status === "covered" || row.today ? "" : " (partial day)"}`;
  }

  function collectedTip(row) {
    const name = dayName(row);
    if (row.value === null) return `${name}\nNo data collected`;
    return `${name}\n${plural(row.value, "article")} collected in total${row.status === "covered" || row.today ? "" : " (partial day)"}`;
  }

  function maxOf(values) {
    return Math.max(0, ...values.filter((value) => value !== null));
  }

  function swatch(index) {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("class", "cat-swatch");
    svg.setAttribute("viewBox", "0 0 10 10");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const rect = document.createElementNS(SVG, "rect");
    rect.setAttribute("class", `cat-${index}`);
    rect.setAttribute("width", "10");
    rect.setAttribute("height", "10");
    rect.setAttribute("rx", "2");
    svg.append(rect);
    return svg;
  }

  function renderMultiples(canvas, data, width) {
    const columns = width >= 860 ? 3 : width >= 520 ? 2 : 1;
    const gap = 20;
    const panelWidth = Math.floor((width - gap * (columns - 1)) / columns);
    const maximum = maxOf(data.series.flatMap((series) => series.points));
    const grid = document.createElement("div");
    grid.className = "viz-grid";
    grid.dataset.columns = columns;
    grid.style.setProperty("--columns", columns);
    data.series.forEach((series, index) => {
      // Each topic keeps the color of its slot in the key above the chart; the short name stays
      // next to the color, so identity never rests on color alone.
      const color = `var(--viz-cat-${index})`;
      const panel = document.createElement("div");
      panel.className = "viz-panel";
      const heading = document.createElement("h3");
      const link = document.createElement("a");
      link.href = series.url;
      link.title = series.title || series.label;
      link.append(swatch(index), document.createTextNode(series.label));
      heading.append(link);
      panel.append(heading, withHatch((hatch) => dailyColumns({
        days: data.days, points: series.points, width: panelWidth, height: 128, maximum, fill: color, hatch,
        tip: (row) => `${series.label}\n${groupTip(row)}`, ariaLabel: `Articles per day: ${series.title || series.label}`,
      })));
      grid.append(panel);
    });
    const context = document.createElement("div");
    context.className = "viz-panel context";
    const heading = document.createElement("h3");
    heading.textContent = "All articles collected (own scale)";
    context.append(heading, withHatch((hatch) => dailyColumns({
      days: data.days, points: data.collected, width: panelWidth, height: 128, maximum: maxOf(data.collected),
      fill: COLORS.context, hatch, tip: collectedTip, ariaLabel: "All articles collected per day",
    })));
    grid.append(context);
    canvas.append(grid);
  }

  function renderColumns(canvas, data, width) {
    const maximum = maxOf(data.points);
    canvas.append(withHatch((hatch) => dailyColumns({
      days: data.days, points: data.points, width, height: 230, maximum, fill: COLORS.mark, hatch,
      selected: data.selected, urls: data.urls, tip: groupTip, ariaLabel: "Articles per day about this topic",
    })));
    const title = document.createElement("p");
    title.className = "viz-strip-title";
    title.textContent = "All articles collected per day (own scale), for reference";
    canvas.append(title, withHatch((hatch) => dailyColumns({
      days: data.days, points: data.collected, width, height: 78, maximum: maxOf(data.collected),
      fill: COLORS.context, hatch, tip: collectedTip, ariaLabel: "All articles collected per day",
    })));
  }

  function truncate(text, length) {
    return text.length > length ? `${text.slice(0, length - 1)}…` : text;
  }

  function renderDots(canvas, data, width) {
    if (!data.articles.length) return;
    const bounds = data.bounds.map((bound) => new Date(bound.start));
    const start = bounds[0];
    const end = bounds[bounds.length - 1];
    const dayCount = bounds.length - 1;
    const hours = dayCount <= 3 ? [6, 12, 18] : [];
    const ticks = [];
    for (let index = 0; index < dayCount; index++) {
      ticks.push(bounds[index]);
      for (const hour of hours) ticks.push(new Date(bounds[index].getTime() + hour * 3600e3));
    }
    const nameLength = width < 700 ? 18 : 26;
    const articles = data.articles.map((article) => ({ ...article, time: new Date(article.published_at) }));
    const plot = clean(Plot.plot({
      width, height: 46 + 30 * data.outlets.length, marginLeft: nameLength * 6.4 + 10, marginRight: 14, marginTop: 30,
      className: "viz-plot",
      ariaLabel: "Articles by outlet over time",
      x: { type: "utc", domain: [start, end], ticks, axis: "top", label: null, grid: true,
        tickFormat: (value) => (bounds.some((bound) => bound.getTime() === value.getTime())
          ? romeDay.format(value) : romeClock.format(value)) },
      y: { type: "band", domain: data.outlets, label: null, tickFormat: (name) => truncate(name, nameLength), tickSize: 0 },
      marks: [
        Plot.ruleX(bounds, { stroke: COLORS.axis, strokeWidth: 1 }),
        Plot.dot(articles, {
          x: "time", y: "publisher", r: 5, fill: COLORS.mark, stroke: COLORS.surface, strokeWidth: 1.5,
          href: "url", target: "_blank",
          ariaLabel: (article) => `${article.publisher}, ${romeFull.format(article.time)}: ${article.title}`,
        }),
        Plot.tip(articles, Plot.pointer({
          x: "time", y: "publisher", fontSize: 12,
          title: (article) => `${article.publisher} · ${romeFull.format(article.time)} Rome time\n${truncate(article.title, 90)}`,
        })),
      ],
    }));
    // Links to articles open a new tab without passing this page to the outlet.
    for (const link of plot.querySelectorAll("a")) link.setAttribute("rel", "noopener noreferrer");
    canvas.append(plot);
  }

  const renderers = { multiples: renderMultiples, columns: renderColumns, dots: renderDots };

  function render(figure) {
    const data = JSON.parse(figure.querySelector('script[type="application/json"]').textContent);
    const canvas = figure.querySelector(".viz-canvas");
    const width = Math.floor(canvas.getBoundingClientRect().width);
    if (!width || !renderers[data.kind]) return;
    if (figure.dataset.width === String(width)) return;
    updated = data.updated ?? null;
    figure.dataset.width = String(width);
    canvas.replaceChildren();
    renderers[data.kind](canvas, data, width);
  }

  function start() {
    if (typeof Plot === "undefined") return;
    for (const figure of document.querySelectorAll("figure[data-viz]")) {
      try {
        render(figure);
      } catch (error) {
        // The table under each chart keeps the data readable if drawing fails.
        console.error(error);
        continue;
      }
      let timer;
      new ResizeObserver(() => {
        clearTimeout(timer);
        timer = setTimeout(() => render(figure), 120);
      }).observe(figure.querySelector(".viz-canvas"));
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();

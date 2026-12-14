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

  // Daily columns shared by the topic chart and the context strips.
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

  // Topics over time: one smooth line per topic on a shared scale, no marker on each day. Identity =
  // color, named only in the key above the chart (the template draws it with the same colors).
  const SYMBOLS = [0, 1, 2, 3, 4]; // the five color slots

  // A topic keeps its color and marker for the whole browser session: when the period changes,
  // topics already seen get their slot back if it is free, new topics take the free slots.
  // Without sessionStorage the slots follow the rank, as the server drew them.
  const SLOTS_KEY = "observatory-topic-slots";

  function topicSlots(figure, series) {
    if (figure.dataset.slots) return JSON.parse(figure.dataset.slots);
    let slots = series.map((_, index) => index);
    try {
      const stored = JSON.parse(sessionStorage.getItem(SLOTS_KEY) || "[]");
      const remembered = new Map(stored);
      const taken = new Set();
      slots = series.map((item) => {
        const slot = remembered.get(item.id);
        if (Number.isInteger(slot) && slot >= 0 && slot < SYMBOLS.length && !taken.has(slot)) {
          taken.add(slot);
          return slot;
        }
        return null;
      });
      slots = slots.map((slot) => {
        if (slot !== null) return slot;
        let free = 0;
        while (taken.has(free)) free++;
        taken.add(free);
        return free;
      });
      const shown = new Set(series.map((item) => item.id));
      const kept = stored.filter(([id]) => !shown.has(id));
      sessionStorage.setItem(SLOTS_KEY, JSON.stringify([...series.map((item, index) => [item.id, slots[index]]), ...kept].slice(0, 60)));
    } catch (error) {
      slots = series.map((_, index) => index);
    }
    figure.dataset.slots = JSON.stringify(slots);
    recolor(figure, series, slots);
    return slots;
  }

  // The key and the topic table are drawn by the server in rank order: give each name its slot's symbol.
  function recolor(figure, series, slots) {
    const bank = document.querySelector(".symbol-bank");
    if (!bank) return;
    series.forEach((item, index) => {
      const slot = slots[index];
      const entry = figure.querySelector(`.series-key [data-series-id="${item.id}"]`);
      const line = bank.querySelector(`.series-symbol.with-line.sym-${slot}`);
      if (entry && line) {
        entry.dataset.series = String(slot);
        entry.querySelector(".series-symbol")?.replaceWith(line.cloneNode(true));
      }
      const mark = bank.querySelector(`.series-symbol:not(.with-line).sym-${slot}`);
      for (const symbol of document.querySelectorAll(`[data-topic="${item.id}"] .series-symbol`)) {
        if (mark) symbol.replaceWith(mark.cloneNode(true));
      }
    });
  }

  function linesTip(data, day, index, focus) {
    const lines = data.series.map((series) => {
      const value = series.points[index];
      const amount = value === null ? "no data" : value === 0 ? "no articles" : `at least ${plural(value, "article")}`;
      return `${series.slot === focus ? "▸" : " "} ${series.label}: ${amount}`;
    });
    const partial = day.status !== "covered" && !day.today && day.status !== "missing" ? " (partial day)" : "";
    return `${dayName(day)}${partial}\n${lines.join("\n")}`;
  }

  function renderLines(canvas, data, width) {
    const figure = canvas.closest("figure");
    const keys = data.days.map((day) => day.day);
    const marginLeft = 40;
    // The rounded top of the axis, so weekend and no-data bands reach the top of the plot.
    const top = d3.nice(0, Math.max(1, maxOf(data.series.flatMap((series) => series.points))), 4)[1];
    const padding = 0.18;
    const step = (width - marginLeft - 6) / (keys.length + padding);
    const spread = -(step * padding) / 2 - 0.5;
    const solidPoint = (day) => day.status === "covered";
    // withHatch (below) attaches the pattern with this id to the finished SVG.
    const hatch = `url(#viz-hatch-${patternCount + 1})`;
    const marks = [
      Plot.barY(data.days.filter((day) => day.weekend), {
        x: "day", y: top, fill: COLORS.weekend, insetLeft: spread, insetRight: spread,
      }),
      Plot.barY(data.days.filter((day) => day.status === "missing"), {
        x: "day", y: top, fill: hatch, insetLeft: spread, insetRight: spread,
      }),
      Plot.ruleY([0], { stroke: COLORS.axis }),
    ];
    const points = [];
    const slots = topicSlots(figure, data.series);
    data.series.forEach((series, position) => {
      const slot = slots[position];
      series.slot = slot;
      const color = `var(--viz-cat-${slot})`;
      const rows = data.days.map((day, index) => ({ ...day, value: series.points[index], slot, index }));
      // Solid segments join two complete days; a segment touching a partial day (today included)
      // is dashed. A day without data is NaN, so the line breaks there instead of crossing it.
      const partialAt = (index) => rows[index] && rows[index].value !== null && !solidPoint(rows[index]);
      const solid = rows.map((row) => ({ ...row, y: row.value !== null && solidPoint(row) ? row.value : NaN }));
      const dashed = rows.map((row, index) => ({
        ...row,
        y: row.value !== null && (partialAt(index) || partialAt(index - 1) || partialAt(index + 1)) ? row.value : NaN,
      }));
      const className = `vs${slot}`;
      // No marker on every day: smooth lines only. "monotone-x" passes through every daily value
      // and never overshoots it, so it adds no peak or dip that is not in the data.
      const line = { x: "day", y: "y", stroke: color, strokeWidth: 2.25, strokeLinecap: "round", strokeLinejoin: "round", curve: "monotone-x", className };
      marks.push(
        Plot.lineY(dashed, { ...line, strokeDasharray: "4 4" }),
        Plot.lineY(solid, line),
      );
      points.push(...rows.filter((row) => row.value !== null));
    });
    let focus = null;
    // A single point appears only where the pointer is, in the topic's color.
    marks.push(Plot.dot(points, Plot.pointer({
      x: "day", y: "value", r: 4.5, fill: (row) => `var(--viz-cat-${row.slot})`, stroke: COLORS.surface, strokeWidth: 2,
    })));
    marks.push(Plot.tip(points, Plot.pointer({
      x: "day", y: "value", fontSize: 12, lineWidth: 48, title: (row) => linesTip(data, data.days[row.index], row.index, row.slot),
    })));
    const plot = withHatch(() => Plot.plot({
      width, height: width < 520 ? 230 : 290, marginLeft, marginRight: 6, marginTop: 10, marginBottom: 24,
      className: "viz-plot",
      ariaLabel: "Articles per day for each topic, one line per topic",
      x: { type: "band", domain: keys, padding, label: null, tickSize: 0, tickFormat: tickLabels(keys, width - marginLeft) },
      y: { domain: [0, top], nice: true, ticks: 4, grid: true, label: null, tickFormat: integerTicks(top) },
      marks,
    }));
    plot.classList.add("viz-lines");
    // Pointing at a point (or at a name in the key) brings its topic forward and dims the others.
    plot.addEventListener("input", () => {
      focus = plot.value ? plot.value.slot : null;
      setFocus(figure, focus);
    });
    canvas.append(plot);
    const title = document.createElement("p");
    title.className = "viz-strip-title";
    title.textContent = "All articles collected per day (own scale), for reference";
    canvas.append(title, withHatch((hatch) => dailyColumns({
      days: data.days, points: data.collected, width, height: 78, maximum: maxOf(data.collected),
      fill: COLORS.context, hatch, tip: collectedTip, ariaLabel: "All articles collected per day",
    })));
    bindKey(figure);
  }

  function setFocus(figure, slot) {
    if (!figure) return;
    if (slot === null || slot === undefined) delete figure.dataset.focus;
    else figure.dataset.focus = String(slot);
  }

  function bindKey(figure) {
    if (!figure || figure.dataset.keyBound) return;
    figure.dataset.keyBound = "1";
    for (const item of figure.querySelectorAll("[data-series]")) {
      const slot = Number(item.dataset.series);
      item.addEventListener("mouseenter", () => setFocus(figure, slot));
      item.addEventListener("mouseleave", () => setFocus(figure, null));
      item.addEventListener("focusin", () => setFocus(figure, slot));
      item.addEventListener("focusout", () => setFocus(figure, null));
    }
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

  const renderers = { lines: renderLines, columns: renderColumns, dots: renderDots };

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

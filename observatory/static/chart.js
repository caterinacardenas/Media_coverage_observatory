"use strict";

const dayLabel = new Intl.DateTimeFormat("en", {
  month: "short", day: "numeric", timeZone: "UTC",
});
const datedLabel = new Intl.DateTimeFormat("en", {
  month: "short", day: "numeric", year: "numeric", timeZone: "UTC",
});
const coverageLabels = { covered: "Observed", partial: "Partial day", missing: "No data" };
const eventPalette = [
  "#116a75", "#ae553c", "#7453a4", "#538238", "#315eac",
  "#a43b71", "#9d741b", "#287a51", "#ae3847", "#456f99",
  "#8b6038", "#3c837e", "#6a456b", "#a45b25", "#3d5166",
];

function formatDay(day, formatter = dayLabel) {
  // Il grafico riceve giorni civili, non istanti. Il fuso del browser non li sposta.
  return formatter.format(new Date(day + "T12:00:00Z"));
}

function colorsByEvent(days) {
  const appearances = new Map();
  for (const {events} of days) {
    for (const {id} of events) {
      if (!appearances.has(id)) appearances.set(id, []);
      appearances.get(id).push(events);
    }
  }
  const colors = new Map();
  for (const [id, eventDays] of appearances) {
    // Keep an event's color across the chart and prefer distinct colors within each stack.
    const neighboringColors = new Set(eventDays.flatMap((events) => events.map((event) => colors.get(event.id))));
    const offset = colors.size % eventPalette.length;
    const candidates = eventPalette.slice(offset).concat(eventPalette.slice(0, offset));
    const color = candidates.find((candidate) => !neighboringColors.has(candidate));
    colors.set(id, color ?? `hsl(${(id * 137.508) % 360} 56% 42%)`);
  }
  return colors;
}

function tickStep(maximum) {
  const roughStep = Math.max(1, maximum / 4);
  const base = 10 ** Math.floor(Math.log10(roughStep));
  return [1, 2, 5, 10].map((step) => step * base).find((step) => step >= roughStep);
}

class CoverageChart {
  constructor(root) {
    this.root = root;
    this.canvas = root.querySelector("canvas");
    this.context = this.canvas.getContext("2d");
    this.tooltip = root.querySelector(".chart-tooltip");
    this.data = JSON.parse(root.querySelector("script").textContent);
    this.dailyEvents = this.data.kind === "daily-events";
    this.bars = this.dailyEvents || this.data.kind === "bar";
    const style = getComputedStyle(root);
    this.colors = (this.data.series ?? []).map((_, index) => style.getPropertyValue("--series-" + index).trim());
    if (this.dailyEvents) {
      this.eventColors = colorsByEvent(this.data.days);
      this.dayPanel = root.querySelector(".chart-day");
      this.activeDay = this.data.days.findIndex((day) => day.day === this.data.selected_day);
    }
    this.maximum = 0;
    for (let index = 0; index < this.data.days.length; index++) {
      const values = this.dayEntries(index).map((entry) => entry.articles ?? 0);
      const height = this.bars ? values.reduce((total, value) => total + value, 0) : Math.max(...values);
      this.maximum = Math.max(this.maximum, height);
    }
    this.selected = null;
    this.selectedSeries = null;
  }

  start() {
    if (!this.context) return;
    this.root.classList.add("chart-ready");
    this.root.querySelector(".chart-data").open = false;
    new ResizeObserver(() => this.resize()).observe(this.canvas);
    this.canvas.addEventListener("pointermove", (event) => this.onPointerMove(event));
    this.canvas.addEventListener("pointerleave", () => this.select(null));
    this.canvas.addEventListener("blur", () => this.select(null));
    this.canvas.addEventListener("keydown", (event) => this.onKey(event));
    if (this.dailyEvents) {
      this.canvas.addEventListener("click", (event) => {
        const x = event.clientX - this.canvas.getBoundingClientRect().left;
        const index = this.barDayAt(x);
        if (index >= 0 && index < this.data.days.length) this.activateDay(index);
      });
      this.showDay();
    }
    this.resize();
  }

  resize() {
    const bounds = this.canvas.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    const ratio = Math.max(1, window.devicePixelRatio || 1);
    this.width = bounds.width;
    this.height = bounds.height;
    this.canvas.width = Math.round(this.width * ratio);
    this.canvas.height = Math.round(this.height * ratio);
    this.context.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.step = tickStep(this.maximum);
    this.topValue = Math.max(4, Math.ceil(this.maximum / this.step) * this.step);
    this.left = this.topValue >= 1000 ? 44 : 32;
    this.right = this.width - 20;
    this.top = 16;
    this.bottom = this.height - 30;
    this.plotWidth = this.right - this.left;
    this.draw();
    if (this.selected !== null) this.showTooltip();
  }

  x(index) {
    if (this.bars) return this.left + this.plotWidth * (index + 0.5) / this.data.days.length;
    const last = this.data.days.length - 1;
    return this.left + this.plotWidth * (last ? index / last : 0.5);
  }

  y(value) {
    return this.bottom - (this.bottom - this.top) * value / this.topValue;
  }

  barDayAt(x) {
    return Math.floor((x - this.left) / this.plotWidth * this.data.days.length);
  }

  dayEntries(index) {
    if (this.dailyEvents) return this.data.days[index].events;
    return this.data.series.map((series) => ({
      label: series.label, tags: series.tags, articles: series.points[index],
    }));
  }

  onPointerMove(event) {
    const bounds = this.canvas.getBoundingClientRect();
    const x = event.clientX - bounds.left;
    const fraction = (x - this.left) / this.plotWidth;
    const count = this.data.days.length;
    if (!this.bars) {
      this.select(Math.round(fraction * (count - 1)));
      return;
    }

    const dayIndex = this.barDayAt(x);
    if (dayIndex < 0 || dayIndex >= count || Math.abs(x - this.x(dayIndex)) > this.barWidth() / 2) {
      this.select(null);
      return;
    }
    const y = event.clientY - bounds.top;
    const segment = this.barSegments(dayIndex).find(({top, bottom}) => y >= top && y < bottom);
    if (segment) this.select(dayIndex, segment.seriesIndex);
    else this.select(null);
  }

  draw() {
    const context = this.context;
    context.clearRect(0, 0, this.width, this.height);
    this.drawAxes();
    if (!this.dailyEvents && this.selected !== null) {
      context.strokeStyle = "#9c9abc";
      this.line(this.x(this.selected), this.top, this.x(this.selected), this.bottom);
    }
    if (this.bars) this.drawBars();
    else this.data.series.forEach((series, index) => this.drawSeries(series, this.colors[index]));
  }

  line(fromX, fromY, toX, toY) {
    this.context.beginPath();
    this.context.moveTo(fromX, fromY);
    this.context.lineTo(toX, toY);
    this.context.stroke();
  }

  drawAxes() {
    const context = this.context;
    const days = this.data.days;
    const interval = this.plotWidth / (this.bars ? days.length : Math.max(1, days.length - 1));
    days.forEach((day, index) => {
      if (day.status === "missing" || (this.dailyEvents && (day.status === "partial" || index === this.activeDay))) {
        context.fillStyle = this.dailyEvents && index === this.activeDay ? "#e1ecec" : "#f0eff7";
        const start = Math.max(this.left, this.x(index) - interval / 2);
        const end = Math.min(this.right, this.x(index) + interval / 2);
        context.fillRect(start, this.top, end - start, this.bottom - this.top);
      }
    });
    context.font = '11px Inter, "Segoe UI", system-ui, sans-serif';
    context.textBaseline = "middle";
    context.textAlign = "right";
    context.fillStyle = "#565f74";
    context.strokeStyle = "#e1e5ee";
    context.lineWidth = 1;
    for (let value = 0; value <= this.topValue; value += this.step) {
      const row = this.y(value);
      this.line(this.left, row, this.right, row);
      context.fillText(value.toLocaleString("en"), this.left - 7, row);
    }
    context.textAlign = "center";
    const marks = Math.max(2, Math.floor(this.plotWidth / 65));
    const stride = Math.max(1, Math.ceil((days.length - 1) / Math.max(1, marks - 1)));
    days.forEach((day, index) => {
      const last = days.length - 1;
      const drawTick = index === last || (index % stride === 0 && last - index >= stride / 2);
      if (drawTick) {
        context.fillText(formatDay(day.day), this.x(index), this.bottom + 16);
      }
    });
  }

  drawSeries(series, color) {
    const context = this.context;
    context.strokeStyle = color;
    context.lineWidth = 2;
    context.lineJoin = "round";
    context.beginPath();
    let inSegment = false;
    series.points.forEach((value, index) => {
      // Uno zero osservato è un punto. Un null interrompe la linea.
      if (value === null) {
        inSegment = false;
        return;
      }
      if (inSegment) context.lineTo(this.x(index), this.y(value));
      else context.moveTo(this.x(index), this.y(value));
      inSegment = true;
    });
    context.stroke();
    series.points.forEach((value, index) => {
      if (value === null) return;
      const partial = this.data.days[index].status !== "covered";
      const isolated = series.points[index - 1] == null && series.points[index + 1] == null;
      if (series.points.length > 32 && !partial && !isolated && index !== this.selected) return;
      context.beginPath();
      context.arc(this.x(index), this.y(value), index === this.selected ? 4.1 : 3, 0, 2 * Math.PI);
      context.fillStyle = partial ? "#fff" : color;
      context.fill();
      if (partial) context.stroke();
    });
  }

  barWidth() {
    return Math.min(64, this.plotWidth / this.data.days.length * 0.66);
  }

  barSegments(dayIndex) {
    let total = 0;
    const segments = [];
    this.dayEntries(dayIndex).forEach(({id, articles}, seriesIndex) => {
      if (articles === null || articles === 0) return;
      const bottom = this.y(total);
      total += articles;
      const color = this.dailyEvents ? this.eventColors.get(id) : this.colors[seriesIndex];
      segments.push({seriesIndex, color, top: this.y(total), bottom});
    });
    return segments;
  }

  drawBars() {
    const context = this.context;
    const width = this.barWidth();
    this.data.days.forEach((day, dayIndex) => {
      const x = this.x(dayIndex) - width / 2;
      context.globalAlpha = this.dailyEvents || day.status === "covered" ? 1 : 0.55;
      const segments = this.barSegments(dayIndex);
      for (const {color, top, bottom} of segments) {
        context.fillStyle = color;
        context.fillRect(x, top, width, bottom - top);
      }
      if (!segments.length && day.status === "covered") {
        context.fillStyle = this.dailyEvents ? "#9c9abc" : this.colors[0];
        context.fillRect(x, this.bottom - 1, width, 1);
      }
    });
    context.globalAlpha = 1;
  }

  select(index, seriesIndex = null) {
    if (index !== null) index = Math.max(0, Math.min(this.data.days.length - 1, index));
    if (this.selected === index && this.selectedSeries === seriesIndex) return;
    this.selected = index;
    this.selectedSeries = seriesIndex;
    if (!this.dailyEvents) this.draw();
    if (index === null) this.tooltip.hidden = true;
    else this.showTooltip();
  }

  activateDay(index) {
    this.select(null);
    this.activeDay = Math.max(0, Math.min(this.data.days.length - 1, index));
    this.draw();
    this.showDay();
  }

  showDay() {
    const day = this.data.days[this.activeDay];
    if (!day) return;
    this.dayPanel.querySelector("h2").textContent = "Top events on " + formatDay(day.day, datedLabel);
    const status = this.dayPanel.querySelector(".availability");
    status.className = "availability " + day.status;
    status.textContent = coverageLabels[day.status];
    const rows = day.events.map((event) => {
      const row = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.setAttribute("aria-hidden", "true");
      swatch.style.backgroundColor = this.eventColors.get(event.id);
      const link = document.createElement("a");
      link.href = event.url;
      link.textContent = event.label;
      const count = document.createElement("small");
      count.textContent = event.articles.toLocaleString("en") + (event.articles === 1 ? " article" : " articles");
      link.append(count);
      row.append(swatch, link);
      return row;
    });
    this.dayPanel.querySelector(".chart-legend").replaceChildren(...rows);
    const empty = this.dayPanel.querySelector(".chart-day-empty");
    empty.hidden = rows.length > 0;
    empty.textContent = day.status === "missing" ? "No article counts are available." : "No matching events.";
    this.dayPanel.hidden = false;
  }

  showTooltip() {
    const day = this.data.days[this.selected];
    const title = document.createElement("strong");
    title.textContent = formatDay(day.day) + " · " + coverageLabels[day.status];
    this.tooltip.replaceChildren(title);
    this.dayEntries(this.selected).forEach(({label, tags, articles}, seriesIndex) => {
      if (this.selectedSeries !== null && seriesIndex !== this.selectedSeries) return;
      if (articles === null) return;
      const row = document.createElement("p");
      row.textContent = label + " · " + articles.toLocaleString("en");
      if (tags?.length) {
        const tagline = document.createElement("small");
        tagline.className = "tooltip-tags";
        tagline.textContent = tags.join(" · ");
        row.append(tagline);
      }
      this.tooltip.append(row);
    });
    this.tooltip.hidden = false;
    let left = this.x(this.selected) + 12;
    if (left + this.tooltip.offsetWidth > this.width) {
      left = Math.max(0, this.x(this.selected) - this.tooltip.offsetWidth - 12);
    }
    this.tooltip.style.left = left + "px";
  }

  onKey(event) {
    let next;
    const current = this.dailyEvents ? this.activeDay : this.selected;
    if (event.key === "ArrowLeft") next = current === null ? 0 : current - 1;
    else if (event.key === "ArrowRight") next = current === null ? 0 : current + 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = this.data.days.length - 1;
    else if (event.key === "Escape") next = null;
    else return;
    event.preventDefault();
    if (this.dailyEvents && next !== null) this.activateDay(next);
    else this.select(next);
  }
}

for (const element of document.querySelectorAll("[data-chart]")) {
  new CoverageChart(element).start();
}

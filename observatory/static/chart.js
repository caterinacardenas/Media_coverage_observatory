"use strict";

const dayLabel = new Intl.DateTimeFormat("en", {
  month: "short", day: "numeric", timeZone: "UTC",
});

function formatDay(day) {
  // Il grafico riceve giorni civili, non istanti. Il fuso del browser non li sposta.
  return dayLabel.format(new Date(day + "T12:00:00Z"));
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
    this.bars = this.data.kind === "bar";
    const style = getComputedStyle(root);
    this.colors = this.data.series.map((_, index) => style.getPropertyValue("--series-" + index).trim());
    this.maximum = 0;
    for (let index = 0; index < this.data.days.length; index++) {
      const values = this.data.series.map((series) => series.points[index] ?? 0);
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

  onPointerMove(event) {
    const bounds = this.canvas.getBoundingClientRect();
    const x = event.clientX - bounds.left;
    const fraction = (x - this.left) / this.plotWidth;
    const count = this.data.days.length;
    if (!this.bars) {
      this.select(Math.round(fraction * (count - 1)));
      return;
    }

    const dayIndex = Math.floor(fraction * count);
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
    if (this.selected !== null) {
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
    context.fillStyle = "#f0eff7";
    days.forEach((day, index) => {
      if (day.status === "missing") {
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
    this.data.series.forEach((series, seriesIndex) => {
      const value = series.points[dayIndex];
      if (value === null || value === 0) return;
      const bottom = this.y(total);
      total += value;
      segments.push({seriesIndex, top: this.y(total), bottom});
    });
    return segments;
  }

  drawBars() {
    const context = this.context;
    const width = this.barWidth();
    this.data.days.forEach((day, dayIndex) => {
      const x = this.x(dayIndex) - width / 2;
      context.globalAlpha = day.status === "covered" ? 1 : 0.55;
      const segments = this.barSegments(dayIndex);
      for (const {seriesIndex, top, bottom} of segments) {
        context.fillStyle = this.colors[seriesIndex];
        context.fillRect(x, top, width, bottom - top);
      }
      if (!segments.length && day.status === "covered") {
        context.fillStyle = this.colors[0];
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
    this.draw();
    if (index === null) this.tooltip.hidden = true;
    else this.showTooltip();
  }

  showTooltip() {
    const day = this.data.days[this.selected];
    const status = { covered: "Observed", partial: "Partial day", missing: "No data" }[day.status];
    const title = document.createElement("strong");
    title.textContent = formatDay(day.day) + " · " + status;
    this.tooltip.replaceChildren(title);
    this.data.series.forEach((series, seriesIndex) => {
      if (this.selectedSeries !== null && seriesIndex !== this.selectedSeries) return;
      const value = series.points[this.selected];
      if (value === null) return;
      const row = document.createElement("p");
      row.textContent = series.label + " · " + value.toLocaleString("en");
      if (series.tags?.length) {
        const tags = document.createElement("small");
        tags.className = "tooltip-tags";
        tags.textContent = series.tags.join(" · ");
        row.append(tags);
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
    const current = this.selected ?? 0;
    if (event.key === "ArrowLeft") next = this.selected === null ? 0 : current - 1;
    else if (event.key === "ArrowRight") next = this.selected === null ? 0 : current + 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = this.data.days.length - 1;
    else if (event.key === "Escape") next = null;
    else return;
    event.preventDefault();
    this.select(next);
  }
}

for (const element of document.querySelectorAll("[data-chart]")) {
  new CoverageChart(element).start();
}

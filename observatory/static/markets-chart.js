"use strict";

{
  const dates = new Intl.DateTimeFormat("en", {month: "short", day: "numeric", timeZone: "Europe/Rome"});

  function labelText(label) {
    return label.day ? dates.format(new Date(label.day + "T12:00:00Z")) : label.text;
  }

  class MarketsChart {
    constructor(root) {
      this.root = root;
      this.canvas = root.querySelector("canvas");
      this.context = this.canvas.getContext("2d");
      this.tooltip = root.querySelector(".chart-tooltip");
      this.data = JSON.parse(root.querySelector("script").textContent);
      const styles = getComputedStyle(root);
      this.colors = this.data.series.map(series => styles.getPropertyValue("--series-" + series.color).trim());
      const points = this.data.series.flatMap(series => series.points.flatMap(point => point || []));
      this.minimum = Math.min(this.data.reference, ...points);
      this.maximum = Math.max(this.data.reference, ...points);
      const roughStep = (this.maximum - this.minimum || 1) / 4;
      const base = 10 ** Math.floor(Math.log10(roughStep));
      this.step = [1, 2, 5, 10].map(factor => factor * base).find(step => step >= roughStep);
      this.minimum = Math.floor(this.minimum / this.step) * this.step;
      this.maximum = Math.max(this.minimum + this.step, Math.ceil(this.maximum / this.step) * this.step);
      this.selected = null;
    }

    start() {
      if (!this.context || !this.data.labels.length) return;
      this.root.classList.add("chart-ready");
      this.root.querySelector(".chart-data").open = false;
      this.draw();
      new ResizeObserver(() => this.draw()).observe(this.canvas);
      this.canvas.addEventListener("pointermove", event => {
        const offset = event.clientX - this.canvas.getBoundingClientRect().left;
        this.select(Math.round((offset - this.left) / this.stepX - 0.5));
      });
      this.canvas.addEventListener("pointerleave", () => this.select(null));
      this.canvas.addEventListener("blur", () => this.select(null));
      this.canvas.addEventListener("keydown", event => this.onKey(event));
    }

    x(index) {
      return this.left + this.stepX * (index + 0.5);
    }

    y(value) {
      return this.bottom - (this.bottom - this.top) * (value - this.minimum) / (this.maximum - this.minimum);
    }

    draw() {
      const {width, height} = this.canvas.getBoundingClientRect();
      if (!width || !height) return;
      const scale = window.devicePixelRatio || 1;
      this.canvas.width = Math.round(width * scale);
      this.canvas.height = Math.round(height * scale);
      this.context.setTransform(scale, 0, 0, scale, 0, 0);
      this.left = 47;
      this.right = width - 9;
      this.top = 15;
      this.bottom = height - 33;
      this.stepX = (this.right - this.left) / this.data.labels.length;
      this.drawAxes();
      this.data.series.forEach((series, index) => this.drawSeries(series, this.colors[index]));
      if (this.selected !== null) {
        this.context.strokeStyle = "#52676b";
        this.context.lineWidth = 1;
        this.line(this.x(this.selected), this.top, this.x(this.selected), this.bottom);
      }
    }

    line(x1, y1, x2, y2) {
      const c = this.context;
      c.beginPath();
      c.moveTo(x1, y1);
      c.lineTo(x2, y2);
      c.stroke();
    }

    drawAxes() {
      const c = this.context;
      if (this.data.missing_shading) {
        c.fillStyle = "#e9eeeb";
        this.data.labels.forEach((label, index) => {
          if (this.data.series.every(series => series.points[index] === null)) {
            c.fillRect(this.x(index) - this.stepX / 2, this.top, this.stepX, this.bottom - this.top);
          }
        });
      }
      c.font = '11px "Segoe UI", system-ui, sans-serif';
      c.textBaseline = "middle";
      c.textAlign = "right";
      c.fillStyle = "#506067";
      c.lineWidth = 1;
      const decimals = this.step < 1 ? Math.ceil(-Math.log10(this.step)) : 0;
      const suffix = this.data.unit === "%" ? "%" : "";
      for (let value = this.minimum; value <= this.maximum + this.step / 20; value += this.step) {
        const y = this.y(value);
        c.strokeStyle = Math.abs(value - this.data.reference) < this.step / 20 ? "#9aa9a5" : "#e4e9e7";
        this.line(this.left, y, this.right, y);
        c.fillText((Math.abs(value) < this.step / 100 ? 0 : value).toFixed(decimals) + suffix, this.left - 7, y);
      }
      c.textAlign = "center";
      const stride = this.data.labels.length <= 5 ? 1 : Math.max(1, Math.ceil(51 / this.stepX));
      this.data.labels.forEach((label, index) => {
        const last = this.data.labels.length - 1;
        if (index === last || (index % stride === 0 && last - index >= stride * 0.75)) {
          c.fillText(labelText(label), this.x(index), this.bottom + 18);
        }
        if (label.earnings || label.peak) {
          c.strokeStyle = label.earnings ? "#ae553c" : "#116a75";
          c.lineWidth = 2;
          const x = this.x(index);
          this.line(x, this.bottom - 5, x, this.bottom + 4);
        }
      });
    }

    drawSeries(series, color) {
      const c = this.context;
      c.strokeStyle = color;
      c.fillStyle = color;
      c.lineWidth = 2;
      if (series.bars) {
        const width = Math.min(20, this.stepX * 0.68);
        const baseline = this.y(0);
        series.points.forEach((point, index) => {
          if (!point) return;
          const height = Math.max(1, baseline - this.y(point[0]));
          c.fillRect(this.x(index) - width / 2, baseline - height, width, height);
        });
        return;
      }

      c.beginPath();
      let previousValue = false;
      c.setLineDash(series.dashed ? [5, 4] : []);
      series.points.forEach((point, index) => {
        if (point && previousValue) c.lineTo(this.x(index), this.y(point[0]));
        else if (point) c.moveTo(this.x(index), this.y(point[0]));
        previousValue = point !== null;
      });
      c.stroke();
      c.setLineDash([]);
      series.points.forEach((point, index) => {
        if (!point) return;
        const x = this.x(index);
        if (point.length === 3) {
          c.globalAlpha = 0.45;
          c.lineWidth = 1;
          this.line(x, this.y(point[1]), x, this.y(point[2]));
          for (const bound of point.slice(1)) this.line(x - 3, this.y(bound), x + 3, this.y(bound));
          c.globalAlpha = 1;
        }
        if (point.length === 3 || index === this.selected) {
          c.beginPath();
          c.arc(x, this.y(point[0]), 3, 0, 2 * Math.PI);
          c.fill();
        }
      });
    }

    onKey(event) {
      const current = this.selected ?? 0;
      const moves = {ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: this.data.labels.length - 1};
      if (event.key === "Escape") this.select(null);
      else if (Object.hasOwn(moves, event.key)) {
        event.preventDefault();
        this.select(this.selected === null && event.key.startsWith("Arrow") ? 0 : moves[event.key]);
      }
    }

    select(index) {
      if (index !== null) index = Math.max(0, Math.min(this.data.labels.length - 1, index));
      if (this.selected === index) return;
      this.selected = index;
      this.draw();
      this.tooltip.hidden = index === null;
      if (index === null) return;
      const label = this.data.labels[index];
      const title = document.createElement("strong");
      title.textContent = labelText(label);
      this.tooltip.replaceChildren(title);
      for (const series of this.data.series) {
        const value = series.points[index];
        const interval = value?.length === 3 ? ` (${value[1]} to ${value[2]})` : "";
        const row = document.createElement("p");
        row.textContent = value ? `${series.label}: ${value[0]}${this.data.unit}${interval}` : `${series.label}: Missing`;
        this.tooltip.append(row);
      }
      const flags = [label.earnings && "Quarterly results", label.peak && "Big news day",
                     label.early_close && "Early close at 13:00 New York", label.truncated && "First page capped"].filter(Boolean);
      if (flags.length) {
        const row = document.createElement("p");
        row.textContent = flags.join(" · ");
        this.tooltip.append(row);
      }
      const preferred = this.x(index) + 10;
      this.tooltip.style.left = `${Math.max(0, Math.min(preferred, this.right - this.tooltip.offsetWidth))}px`;
    }
  }

  for (const root of document.querySelectorAll("[data-markets-chart]")) new MarketsChart(root).start();
}

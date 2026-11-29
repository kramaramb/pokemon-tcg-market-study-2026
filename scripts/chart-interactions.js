(() => {
  "use strict";

  const inputs = JSON.parse(document.getElementById("dashboard-chart-data").textContent);
  const template = document.getElementById("chart-controls-template");
  const fullDate = new Intl.DateTimeFormat("en-US", {year:"numeric", month:"short", day:"numeric", timeZone:"UTC"});
  const monthYear = new Intl.DateTimeFormat("en-US", {month:"short", year:"2-digit", timeZone:"UTC"});
  const monthDay = new Intl.DateTimeFormat("en-US", {month:"short", day:"numeric", timeZone:"UTC"});
  const currency = new Intl.NumberFormat("en-US", {style:"currency", currency:"USD", maximumFractionDigits:0});
  const count = new Intl.NumberFormat("en-US", {maximumFractionDigits:0});
  const decimal = new Intl.NumberFormat("en-US", {minimumFractionDigits:1, maximumFractionDigits:1});
  const signed = new Intl.NumberFormat("en-US", {maximumFractionDigits:1, minimumFractionDigits:1,
    style:"percent", signDisplay:"exceptZero"});
  const share = new Intl.NumberFormat("en-US", {maximumFractionDigits:2, minimumFractionDigits:1, style:"percent"});
  const font = '"Segoe UI", system-ui, sans-serif';
  const axisNumber = new Intl.NumberFormat("en-US", {maximumFractionDigits:2});
  const muted = "#b7c4d0";
  const grid = "#344658";
  let activeChart = null;

  const bound = (value, low, high) => Math.max(low, Math.min(high, value));
  const point = value => Number.isFinite(value);
  const isoDate = date => new Date(date + "T00:00:00Z");

  function ticks(values) {
    if (!values.length) return {low:0, high:100, step:25};
    const lo = Math.min(...values);
    const hi = Math.max(...values);
    const pad = (hi - lo) * 0.085 || Math.max(0.5, Math.abs(lo) * 0.05);
    const raw = (hi - lo + 2 * pad) / 5;
    const scale = 10 ** Math.floor(Math.log10(raw));
    const step = ([1, 2, 2.5, 5, 10].find(n => n >= raw / scale) ?? 10) * scale;
    const low = Math.max(0, Math.floor((lo - pad) / step) * step);
    const high = Math.ceil((hi + pad) / step) * step;
    return {low, high, step};
  }

  function readout(series, index) {
    const value = series.values[index];
    const direct = series.direct?.[index];
    if (!point(value)) return {value:"No data for this week", note:""};
    if (series.kind === "percent") return {value:share.format(value / 100), note:""};
    const indexed = decimal.format(value) + " index · " + signed.format((value - 100) / 100);
    if (series.kind === "spendIndex") {
      const dollars = series.imputed[index] ? "October CPI held. Observed CPI is unavailable for this week." : "June 2026 dollars";
      return {
        value:currency.format(series.actual[index]) + " per week · " + indexed,
        note:direct ? dollars + " · TCGplayer sales × " + series.priceBasis[index] : dollars,
      };
    }
    if (series.kind === "unitsIndex") {
      return {value:count.format(series.actual[index]) + " units · " + indexed,
        note:direct ? "TCGplayer 1-year sales history" : ""};
    }
    const snapshot = series.snapshotDates?.[index];
    return {value:indexed, note:snapshot ? "Snapshot " + fullDate.format(isoDate(snapshot)) : ""};
  }

  function canvasContext(canvas, width, height, scale) {
    const pWidth = Math.round(width * scale), pHeight = Math.round(height * scale);
    if (canvas.width !== pWidth) canvas.width = pWidth;
    if (canvas.height !== pHeight) canvas.height = pHeight;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, width, height);
    return ctx;
  }

  function text(ctx, value, x, y, options = {}) {
    ctx.font = (options.weight || 400) + " " + (options.size || 13) + "px " + font;
    ctx.fillStyle = options.color || muted;
    ctx.textAlign = options.align || "left";
    ctx.textBaseline = "middle";
    ctx.fillText(value, x, y);
  }

  function segment(ctx, x1, y1, x2, y2) {
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }

  class WeeklyChart {
    constructor(host) {
      const key = host.dataset.chart;
      this.spec = inputs[key];
      this.dates = this.spec.dates.map(isoDate);
      this.last = this.dates.length - 1;
      this.start = 0;
      this.end = this.last;
      this.activePreset = "all";
      this.snapshot = null;
      this.touch = null;
      this.frame = null;
      this.layout = null;
      this.baseDirty = true;
      this.series = this.spec.views ? this.spec.views.all : this.spec.series;
      this.renderedIndex = null;
      this.renderedSeries = null;
      this.testStart = this.spec.dates.findIndex(d => d >= inputs.testFrom && d <= inputs.testTo);
      this.testEnd = this.spec.dates.findLastIndex(d => d >= inputs.testFrom && d <= inputs.testTo);

      host.append(template.content.cloneNode(true));
      this.viewport = host.querySelector(".chart-viewport");
      this.base = host.querySelector(".chart-base");
      this.overlay = host.querySelector(".chart-overlay");
      this.tooltip = host.querySelector(".chart-tooltip");
      this.tooltipDate = host.querySelector(".chart-tooltip-date");
      this.tooltipRows = host.querySelector(".chart-tooltip-rows");
      this.live = host.querySelector(".chart-status");
      this.lowHandle = host.querySelector(".chart-range-start");
      this.highHandle = host.querySelector(".chart-range-end");
      this.rangeText = host.querySelector(".chart-range-text");
      this.selection = host.querySelector(".chart-range-selection");
      this.presets = [...host.querySelectorAll("[data-preset]")];

      const heading = document.getElementById(host.getAttribute("aria-labelledby")).textContent;
      this.tooltip.id = key + "-snapshot";
      this.viewport.setAttribute("aria-label", heading + ". Use left and right arrows to inspect a week.");
      this.viewport.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight Home End Escape");
      this.lowHandle.setAttribute("aria-label", heading + " start week");
      this.highHandle.setAttribute("aria-label", heading + " end week");
      for (const handle of [this.lowHandle, this.highHandle]) handle.max = this.last;

      const extent = host.querySelector(".chart-range-extent").children;
      extent[0].textContent = fullDate.format(this.dates[0]);
      extent[1].textContent = fullDate.format(this.dates[this.last]);
      this.presetRanges = this.makePresetRanges();
      for (const button of this.presets) {
        const name = button.dataset.preset;
        const range = this.presetRanges.get(name);
        button.disabled = !range;
        if (!range) {
          button.title = "This chart has no weeks in " + button.textContent;
        } else {
          button.addEventListener("click", () => this.chooseRange(range[0], range[1], name));
        }
      }
      host.querySelector(".chart-reset").addEventListener("click", () => this.chooseRange(0, this.last, "all"));
      this.lowHandle.addEventListener("input", () => this.setRange(+this.lowHandle.value, this.end, "custom"));
      this.highHandle.addEventListener("input", () => this.setRange(this.start, +this.highHandle.value, "custom"));
      if (this.spec.views) {
        const scope = document.getElementById("scope");
        scope.addEventListener("change", () => {
          this.series = this.spec.views[scope.value];
          this.schedule(true);
        });
      }

      this.attachPointerEvents();
      this.viewport.addEventListener("keydown", e => this.onKey(e));
      this.viewport.addEventListener("blur", () => {
        if (this.snapshot?.mode === "keyboard") this.clearSnapshot();
      });
      new ResizeObserver(() => this.schedule(true)).observe(this.viewport);
      window.addEventListener("scroll", () => {
        if (this.snapshot) this.schedule();
      }, {passive:true});
      window.visualViewport?.addEventListener("resize", () => this.schedule());
      this.setRange(0, this.last, "all");
    }

    makePresetRanges() {
      const ranges = new Map([["all", [0, this.last]]]);
      const periods = [
        ["2024", "2024-01-01", "2024-12-31"], ["2025", "2025-01-01", "2025-12-31"],
        ["2026", "2026-01-01", "2026-12-31"], ["test", inputs.testFrom, inputs.testTo],
      ];
      for (const [name, start, end] of periods) {
        const first = this.spec.dates.findIndex(d => d >= start && d <= end);
        const last = this.spec.dates.findLastIndex(d => d >= start && d <= end);
        if (first >= 0 && last > first) ranges.set(name, [first, last]);
      }
      return ranges;
    }

    chooseRange(start, end, preset) {
      this.clearSnapshot();
      this.setRange(start, end, preset);
    }

    setRange(start, end, preset) {
      const movedStart = start !== this.start;
      const movedEnd = end !== this.end;
      if (preset === "custom" && movedStart && !movedEnd) start = Math.min(start, end - 1);
      else if (preset === "custom" && movedEnd && !movedStart) end = Math.max(end, start + 1);
      this.start = bound(start, 0, this.last - 1);
      this.end = bound(end, this.start + 1, this.last);
      this.activePreset = preset;

      for (const [handle, index] of [[this.lowHandle, this.start], [this.highHandle, this.end]]) {
        handle.value = index;
        handle.setAttribute("aria-valuetext", fullDate.format(this.dates[index]));
      }
      this.rangeText.textContent = fullDate.format(this.dates[this.start]) + " – " + fullDate.format(this.dates[this.end]);
      this.selection.style.left = (100 * this.start / this.last) + "%";
      this.selection.style.width = (100 * (this.end - this.start) / this.last) + "%";
      for (const button of this.presets) button.setAttribute("aria-pressed", String(button.dataset.preset === this.activePreset));
      if (this.snapshot) this.snapshot.index = bound(this.snapshot.index, this.start, this.end);
      this.schedule(true);
    }

    attachPointerEvents() {
      const view = this.viewport;
      view.addEventListener("pointerdown", e => {
        if (e.pointerType !== "touch") {
          this.snap(e.clientX, e.clientY, "hover");
          return;
        }
        if (this.touch) return;
        this.touch = {id:e.pointerId, x:e.clientX, y:e.clientY, direction:"pending"};
        this.snap(e.clientX, e.clientY, "touch");
      });
      view.addEventListener("pointermove", e => {
        if (e.pointerType !== "touch") {
          this.snap(e.clientX, e.clientY, "hover");
          return;
        }
        const touch = this.touch;
        if (!touch || touch.id !== e.pointerId || touch.direction === "vertical") return;
        if (touch.direction === "pending") {
          const dx = Math.abs(e.clientX - touch.x), dy = Math.abs(e.clientY - touch.y);
          if (dy >= 7 && dy > dx * 1.2) {
            touch.direction = "vertical";
            this.clearSnapshot();
            return;
          }
          if (dx < 7 || dx < dy * 1.15) return;
          touch.direction = "horizontal";
          view.setPointerCapture(e.pointerId);
        }
        if (e.cancelable) e.preventDefault();
        this.snap(e.clientX, e.clientY, "touch");
      });
      view.addEventListener("pointerleave", e => {
        if (e.pointerType !== "touch" && this.snapshot?.mode === "hover") this.clearSnapshot();
      });
      view.addEventListener("pointerup", e => {
        if (this.touch?.id !== e.pointerId) return;
        if (this.touch.direction !== "vertical") this.snap(e.clientX, e.clientY, "touch");
        this.touch = null;
      });
      view.addEventListener("pointercancel", e => {
        if (this.touch?.id !== e.pointerId) return;
        this.touch = null;
        this.clearSnapshot();
      });
      view.addEventListener("lostpointercapture", e => {
        if (this.touch?.id !== e.pointerId) return;
        this.touch = null;
        this.clearSnapshot();
      });
    }

    snap(clientX, clientY, mode) {
      if (!this.layout) return;
      const rect = this.base.getBoundingClientRect();
      const {left, right} = this.layout;
      const along = bound((clientX - rect.left - left) / (right - left), 0, 1);
      const index = this.start + Math.round(along * (this.end - this.start));
      this.inspect(index, mode, clientY);
    }

    inspect(index, mode, clientY) {
      if (activeChart && activeChart !== this) activeChart.clearSnapshot();
      activeChart = this;
      this.snapshot = {index, mode, clientY};
      this.schedule();
    }

    clearSnapshot() {
      if (!this.snapshot) return;
      this.snapshot = null;
      if (activeChart === this) activeChart = null;
      this.schedule();
    }

    onKey(e) {
      if (e.key === "Escape") {
        this.clearSnapshot();
        return;
      }
      const previous = this.snapshot?.index ?? this.end;
      const available = {ArrowLeft:previous - 1, ArrowRight:previous + 1, Home:this.start, End:this.end};
      if (!Object.hasOwn(available, e.key)) return;
      e.preventDefault();
      this.inspect(bound(available[e.key], this.start, this.end), "keyboard", null);
    }

    schedule(redraw = false) {
      this.baseDirty ||= redraw;
      if (this.frame !== null) return;
      this.frame = requestAnimationFrame(() => this.draw());
    }

    draw() {
      this.frame = null;
      const width = this.base.clientWidth, height = this.base.clientHeight;
      if (width < 100 || height < 80) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (this.baseDirty || this.layout?.width !== width || this.layout?.height !== height || this.layout?.dpr !== dpr) {
        this.drawBase(width, height, dpr);
        this.baseDirty = false;
      }
      this.drawSnapshot();
    }

    drawBase(width, height, dpr) {
      const ctx = canvasContext(this.base, width, height, dpr);
      const labelSize = width < 540 ? 13 : 15;
      ctx.font = "700 " + labelSize + "px " + font;
      const gutter = Math.max(...this.series.map(s => ctx.measureText(s.label).width)) + 21;
      const left = this.spec.unit === "percent" ? 49 : 45;
      const right = width - gutter, top = 18, bottom = height - 32;
      const visible = this.series.flatMap(s => s.values.slice(this.start, this.end + 1)).filter(point);
      const domain = ticks(visible);
      const x = i => left + (right - left) * (i - this.start) / (this.end - this.start);
      const y = v => bottom - (bottom - top) * (v - domain.low) / (domain.high - domain.low);
      this.layout = {width, height, dpr, left, right, top, bottom, x, y};

      if (this.testStart !== -1 && this.end >= this.testStart && this.start <= this.testEnd) {
        const half = (right - left) / (2 * (this.end - this.start));
        const from = Math.max(left, x(this.testStart) - half);
        const to = Math.min(right, x(this.testEnd) + half);
        ctx.fillStyle = "#223547";
        ctx.fillRect(from, top, to - from, bottom - top);
      }
      ctx.lineWidth = 1;
      for (let v = domain.low; v <= domain.high + 1e-9; v += domain.step) {
        ctx.strokeStyle = this.spec.unit === "index" && Math.abs(v - 100) < 1e-7 ? "#708698" : grid;
        segment(ctx, left, y(v), right, y(v));
        const label = axisNumber.format(v);
        text(ctx, label + (this.spec.unit === "percent" ? "%" : ""), left - 7, y(v), {align:"right"});
      }
      this.drawDates(ctx, labelSize);

      ctx.save();
      ctx.beginPath();
      ctx.rect(left - 3, top - 3, right - left + 6, bottom - top + 6);
      ctx.clip();
      for (const series of this.series) this.drawSeries(ctx, series);
      ctx.restore();
      this.drawEnds(ctx, labelSize);
    }

    drawDates(ctx, fontSize) {
      const {x, right, bottom} = this.layout;
      const multipleYears = this.spec.dates[this.start].slice(0,4) !== this.spec.dates[this.end].slice(0,4);
      const format = multipleYears ? monthYear : monthDay;
      const num = Math.max(2, Math.min(7, this.end - this.start + 1, Math.floor((right - x(this.start)) / 90) + 1));
      const gaps = Array.from({length:num}, (_,i) => this.start + Math.round(i * (this.end - this.start) / (num - 1)));
      gaps.forEach((i, j) => {
        const align = j === 0 ? "left" : j === num - 1 ? "right" : "center";
        text(ctx, format.format(this.dates[i]), x(i), bottom + 17, {align, size:Math.min(13,fontSize)});
      });
    }

    drawSeries(ctx, series) {
      const {x, y} = this.layout;
      const pattern = imputed => imputed ? [6, 5] : (series.dash || []);
      const direct = series.direct;
      let open = false, tailIsImputed = false;
      ctx.strokeStyle = series.color;
      ctx.fillStyle = series.color;
      ctx.lineWidth = 2.6;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      for (let i = this.start; i <= this.end; i++) {
        const val = series.values[i];
        const prev = i > this.start && direct?.[i] === direct?.[i - 1] ? series.values[i - 1] : null;
        if (!point(val) || !point(prev)) {
          if (open) ctx.stroke();
          open = false;
          if (point(val) && (i === this.end || direct?.[i] !== direct?.[i + 1] || !point(series.values[i + 1]))) {
            ctx.beginPath();
            ctx.arc(x(i), y(val), 3, 0, 2 * Math.PI);
            ctx.fill();
          }
          continue;
        }
        const imputed = Boolean(series.imputed?.[i]);
        if (!open || imputed !== tailIsImputed) {
          if (open) ctx.stroke();
          ctx.setLineDash(pattern(imputed));
          ctx.beginPath();
          ctx.moveTo(x(i - 1), y(prev));
          open = true;
          tailIsImputed = imputed;
        }
        ctx.lineTo(x(i), y(val));
      }
      if (open) ctx.stroke();
      ctx.setLineDash([]);
    }

    drawEnds(ctx, fontSize) {
      const {x, y, right, top, bottom} = this.layout;
      const ends = [];
      for (const series of this.series) {
        let i = this.end;
        while (i >= this.start && !point(series.values[i])) i--;
        if (i >= this.start) ends.push({series, x:x(i), y:y(series.values[i])});
      }
      if (!ends.length) return;
      ends.sort((a,b) => a.y - b.y);
      const sep = fontSize + 7;
      const first = top + fontSize / 2, last = bottom - fontSize / 2;
      let previous = first - sep;
      const labels = ends.map(end => {
        previous = Math.max(previous + sep, end.y, first);
        return previous;
      });
      if (labels.at(-1) > last) {
        labels[labels.length - 1] = last;
        for (let i = labels.length - 2; i >= 0; i--) labels[i] = Math.min(labels[i], labels[i + 1] - sep);
      }
      ends.forEach((end, i) => {
        ctx.lineWidth = 1.15;
        ctx.strokeStyle = end.series.color;
        segment(ctx, end.x, end.y, right + 6, labels[i]);
        text(ctx, end.series.label, right + 10, labels[i], {size:fontSize, color:end.series.color, weight:700});
      });
    }

    drawSnapshot() {
      const {width, height, dpr, x, y, top, bottom} = this.layout;
      const ctx = canvasContext(this.overlay, width, height, dpr);
      if (!this.snapshot) {
        this.tooltip.hidden = true;
        return;
      }

      const {index, mode, clientY} = this.snapshot;
      const rect = this.base.getBoundingClientRect();
      const visible = window.visualViewport;
      const lowX = (visible?.offsetLeft ?? 0) + 8;
      const lowY = (visible?.offsetTop ?? 0) + 8;
      const maxX = lowX + (visible?.width ?? window.innerWidth) - 16;
      const maxY = lowY + (visible?.height ?? window.innerHeight) - 16;
      if (rect.bottom < lowY || rect.top > maxY) {
        this.tooltip.hidden = true;
        return;
      }

      const focusX = x(index);
      ctx.strokeStyle = "#e0edf6";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      segment(ctx, focusX, top, focusX, bottom);
      ctx.setLineDash([]);
      for (const series of this.series) {
        if (!point(series.values[index])) continue;
        ctx.beginPath();
        ctx.arc(focusX, y(series.values[index]), 4.8, 0, 2 * Math.PI);
        ctx.fillStyle = series.color;
        ctx.fill();
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = "#101720";
        ctx.stroke();
      }

      if (this.renderedIndex !== index || this.renderedSeries !== this.series) {
        this.renderTooltip(index);
        this.renderedIndex = index;
        this.renderedSeries = this.series;
      }
      if (mode === "keyboard" && this.live.textContent !== this.tooltip.textContent) {
        this.live.textContent = this.tooltip.textContent;
      }
      this.tooltip.hidden = false;
      const tWidth = this.tooltip.offsetWidth, tHeight = this.tooltip.offsetHeight;
      const mobile = (visible?.width ?? window.innerWidth) <= 600;
      const anchorX = rect.left + focusX;
      const desiredX = mobile ? (lowX + maxX - tWidth) / 2 :
        anchorX + tWidth + 13 <= maxX ? anchorX + 13 : anchorX - tWidth - 13;
      const anchorY = clientY ?? rect.top + top;
      const desiredY = mobile ? (anchorY - tHeight - 18 >= lowY ? anchorY - tHeight - 18 : anchorY + 20) :
        Math.max(rect.top + 8, Math.min(anchorY - 16, rect.bottom - tHeight - 8));
      this.tooltip.style.left = bound(desiredX, lowX, Math.max(lowX, maxX - tWidth)) + "px";
      this.tooltip.style.top = bound(desiredY, lowY, Math.max(lowY, maxY - tHeight)) + "px";
    }

    renderTooltip(index) {
      this.tooltipDate.textContent = this.spec.dateLabel + " " + fullDate.format(this.dates[index]);
      this.tooltipRows.replaceChildren(...this.series.map(series => {
        const {value, note} = readout(series, index);
        const row = document.createElement("div");
        const name = document.createElement("dt");
        const display = document.createElement("dd");
        name.style.color = series.color;
        name.textContent = series.label;
        display.textContent = value;
        if (note) {
          const status = document.createElement("small");
          status.textContent = note;
          display.append(status);
        }
        row.append(name, display);
        return row;
      }));
    }
  }

  document.querySelectorAll(".interactive-chart").forEach(host => new WeeklyChart(host));
})();

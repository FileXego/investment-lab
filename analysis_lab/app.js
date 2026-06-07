/* ============================================================
   STATE & CONSTANTS
   ============================================================ */

const state = {
  rows: [],
  fileName: "",
};

/* ============================================================
   DOM REFERENCES
   ============================================================ */

const refs = {
  fileInput: document.getElementById("fileInput"),
  fileBox: document.querySelector(".file-box"),
  fileLabel: document.getElementById("fileLabel"),
  loadSample: document.getElementById("loadSample"),
  rerun: document.getElementById("rerun"),
  shortWindow: document.getElementById("shortWindow"),
  longWindow: document.getElementById("longWindow"),
  rsiWindow: document.getElementById("rsiWindow"),
  assetTitle: document.getElementById("assetTitle"),
  assetMeta: document.getElementById("assetMeta"),
  sourceQuality: document.getElementById("sourceQuality"),
  metricsGrid: document.getElementById("metricsGrid"),
  trendBadge: document.getElementById("trendBadge"),
  volumeBadge: document.getElementById("volumeBadge"),
  riskTags: document.getElementById("riskTags"),
  questions: document.getElementById("questions"),
  summary: document.getElementById("summary"),
};

/* ============================================================
   EVENT HANDLERS
   ============================================================ */

refs.fileInput.addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const text = await file.text();
  loadCsv(text, file.name);
});

refs.fileBox.addEventListener("dragover", (event) => {
  event.preventDefault();
  refs.fileBox.classList.add("dragging");
});

refs.fileBox.addEventListener("dragleave", () => refs.fileBox.classList.remove("dragging"));

refs.fileBox.addEventListener("drop", async (event) => {
  event.preventDefault();
  refs.fileBox.classList.remove("dragging");
  const file = event.dataTransfer.files[0];
  if (!file) return;
  const text = await file.text();
  loadCsv(text, file.name);
});

refs.loadSample.addEventListener("click", async () => {
  try {
    refs.loadSample.disabled = true;
    refs.loadSample.textContent = "加载中...";
    const resp = await fetch("./sample.csv");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const text = await resp.text();
    loadCsv(text, "sample_asset.csv");
  } catch (error) {
    refs.summary.innerHTML = `<p class="error">无法加载示例数据：${escapeHtml(error.message)}</p>`;
  } finally {
    refs.loadSample.disabled = false;
    refs.loadSample.textContent = "加载示例数据";
  }
});

refs.rerun.addEventListener("click", () => analyzeAndRender());

window.addEventListener("resize", debounce(() => {
  resizeAllCanvases();
  if (state.rows.length) analyzeAndRender();
}, 200));

/* ============================================================
   CSV PARSING
   ============================================================ */

function loadCsv(text, fileName) {
  try {
    state.rows = parseCsv(text);
    state.fileName = fileName;
    refs.fileLabel.textContent = fileName;
    analyzeAndRender();
  } catch (error) {
    refs.summary.innerHTML = `<p class="error">CSV 解析失败：${escapeHtml(error.message)}</p>`;
  }
}

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/).filter(Boolean);
  if (lines.length < 5) throw new Error("数据行太少，至少需要 5 行。");
  const headers = splitCsvLine(lines[0]).map(normalizeHeader);
  const map = buildHeaderMap(headers);
  const rows = lines.slice(1).map((line) => {
    const cells = splitCsvLine(line);
    const row = {
      date: cells[map.date],
      open: toNumber(cells[map.open]),
      high: toNumber(cells[map.high]),
      low: toNumber(cells[map.low]),
      close: toNumber(cells[map.close]),
      volume: map.volume == null ? 0 : toNumber(cells[map.volume]),
    };
    if (!Number.isFinite(row.close)) throw new Error(`收盘价无效：${line}`);
    return row;
  });
  return rows.filter((row) => row.date && Number.isFinite(row.close));
}

function splitCsvLine(line) {
  const out = [];
  let current = "";
  let quoted = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (quoted && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else {
        quoted = !quoted;
      }
    } else if (ch === "," && !quoted) {
      out.push(current.trim());
      current = "";
    } else {
      current += ch;
    }
  }
  out.push(current.trim());
  return out;
}

function normalizeHeader(header) {
  return header.replace(/^\uFEFF/, "").trim().toLowerCase().replace(/\s+/g, "");
}

function buildHeaderMap(headers) {
  const aliases = {
    date: ["date", "日期", "交易日期", "time", "datetime"],
    open: ["open", "开盘", "开盘价"],
    high: ["high", "最高", "最高价"],
    low: ["low", "最低", "最低价"],
    close: ["close", "收盘", "收盘价", "price"],
    volume: ["volume", "vol", "成交量", "数量"],
  };
  const map = {};
  for (const [key, names] of Object.entries(aliases)) {
    const idx = headers.findIndex((header) => names.includes(header));
    if (idx >= 0) map[key] = idx;
  }
  for (const key of ["date", "open", "high", "low", "close"]) {
    if (map[key] == null) throw new Error(`缺少字段：${key}`);
  }
  return map;
}

function toNumber(value) {
  if (value == null) return NaN;
  return Number(String(value).replace(/,/g, ""));
}

/* ============================================================
   ANALYSIS ENGINE (CALCULATIONS)
   ============================================================ */

function analyzeAndRender() {
  if (!state.rows.length) return;
  resizeAllCanvases();
  const shortWindow = clamp(Number(refs.shortWindow.value), 3, 120);
  const longWindow = clamp(Number(refs.longWindow.value), 5, 250);
  const rsiWindow = clamp(Number(refs.rsiWindow.value), 5, 60);
  const rows = state.rows;
  const closes = rows.map((row) => row.close);
  const volumes = rows.map((row) => row.volume || 0);
  const returns = pctReturns(closes);
  const shortMa = sma(closes, shortWindow);
  const longMa = sma(closes, longWindow);
  const rsiValues = rsi(closes, rsiWindow);
  const drawdown = drawdowns(closes);
  const stats = buildStats(rows, returns, shortMa, longMa, rsiValues, drawdown, volumes);

  renderHeader(rows, stats);
  renderMetrics(stats);
  renderBadges(stats);
  renderCharts(rows, shortMa, longMa, drawdown, volumes);
  renderReview(stats);
}

function buildStats(rows, returns, shortMa, longMa, rsiValues, drawdown, volumes) {
  const first = rows[0].close;
  const last = rows[rows.length - 1].close;
  const totalReturn = last / first - 1;
  const vol = stddev(returns) * Math.sqrt(252);
  const maxDd = Math.min(...drawdown);
  const latestShort = lastFinite(shortMa);
  const latestLong = lastFinite(longMa);
  const latestRsi = lastFinite(rsiValues);
  const avgVolume = mean(volumes.slice(Math.max(0, volumes.length - 20)));
  const latestVolume = volumes[volumes.length - 1] || 0;
  const volumeRatio = avgVolume ? latestVolume / avgVolume : 0;
  const trend = latestShort == null || latestLong == null ? "insufficient" : latestShort > latestLong ? "up" : latestShort < latestLong ? "down" : "flat";
  return {
    first,
    last,
    totalReturn,
    vol,
    maxDd,
    latestShort,
    latestLong,
    latestRsi,
    avgVolume,
    latestVolume,
    volumeRatio,
    trend,
    startDate: rows[0].date,
    endDate: rows[rows.length - 1].date,
    count: rows.length,
  };
}

function pctReturns(values) {
  const out = [];
  for (let i = 1; i < values.length; i += 1) {
    out.push(values[i] / values[i - 1] - 1);
  }
  return out;
}

function sma(values, window) {
  const out = Array(values.length).fill(null);
  let sum = 0;
  for (let i = 0; i < values.length; i += 1) {
    sum += values[i];
    if (i >= window) sum -= values[i - window];
    if (i >= window - 1) out[i] = sum / window;
  }
  return out;
}

function rsi(values, window) {
  const out = Array(values.length).fill(null);
  let gains = 0;
  let losses = 0;
  for (let i = 1; i < values.length; i += 1) {
    const change = values[i] - values[i - 1];
    const gain = Math.max(change, 0);
    const loss = Math.max(-change, 0);
    if (i <= window) {
      gains += gain;
      losses += loss;
      if (i === window) out[i] = calcRsi(gains / window, losses / window);
    } else {
      gains = (gains * (window - 1) + gain) / window;
      losses = (losses * (window - 1) + loss) / window;
      out[i] = calcRsi(gains, losses);
    }
  }
  return out;
}

function calcRsi(avgGain, avgLoss) {
  if (avgLoss === 0) return 100;
  const rs = avgGain / avgLoss;
  return 100 - 100 / (1 + rs);
}

function drawdowns(values) {
  let peak = values[0];
  return values.map((value) => {
    peak = Math.max(peak, value);
    return value / peak - 1;
  });
}

/* ============================================================
   CHART RENDERING (CANVAS DRAWING)
   ============================================================ */

function resizeCanvas(canvas) {
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0) return;
  const dpr = window.devicePixelRatio || 1;
  const displayWidth = rect.width;
  const displayHeight = rect.height;
  canvas.width = Math.round(displayWidth * dpr);
  canvas.height = Math.round(displayHeight * dpr);
  canvas._displayWidth = displayWidth;
  canvas._displayHeight = displayHeight;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function resizeAllCanvases() {
  const canvases = document.querySelectorAll("canvas");
  canvases.forEach((canvas) => resizeCanvas(canvas));
}

function renderCharts(rows, shortMa, longMa, drawdown, volumes) {
  const closes = rows.map((row) => row.close);

  drawLineChart(document.getElementById("priceChart"), [
    { values: closes, color: "#172033", label: "收盘" },
    { values: shortMa, color: "#2563eb", label: "短均线" },
    { values: longMa, color: "#b7791f", label: "长均线" },
  ]);

  drawLineChart(document.getElementById("drawdownChart"), [
    { values: drawdown, color: "#b42318", label: "回撤" },
  ], { percent: true, fillBelow: true });

  drawBarChart(document.getElementById("volumeChart"), volumes);
}

function drawLineChart(canvas, series, options = {}) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const width = canvas._displayWidth || canvas.width;
  const height = canvas._displayHeight || canvas.height;
  const pad = { left: 48, right: 18, top: 24, bottom: 34 };
  ctx.clearRect(0, 0, width, height);
  const all = series.flatMap((line) => line.values.filter(Number.isFinite));
  if (!all.length) return;
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min || 1;

  drawAxes(ctx, width, height, pad);

  for (const line of series) {
    ctx.beginPath();
    ctx.strokeStyle = line.color;
    ctx.lineWidth = 2;
    let started = false;
    line.values.forEach((value, idx) => {
      if (!Number.isFinite(value)) return;
      const x = pad.left + idx * ((width - pad.left - pad.right) / Math.max(1, line.values.length - 1));
      const y = pad.top + (max - value) * ((height - pad.top - pad.bottom) / span);
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    });
    ctx.stroke();
  }

  drawLegend(ctx, series.map((line) => [line.label, line.color]), pad.left, 16);
  drawScale(ctx, min, max, width, height, pad, options.percent);
}

function drawBarChart(canvas, values) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const width = canvas._displayWidth || canvas.width;
  const height = canvas._displayHeight || canvas.height;
  const pad = { left: 48, right: 18, top: 24, bottom: 34 };
  ctx.clearRect(0, 0, width, height);
  if (!values.length) return;
  const max = Math.max(...values, 1);
  drawAxes(ctx, width, height, pad);

  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const barW = Math.max(1, plotW / values.length - 1);
  const many = values.length > 200;

  values.forEach((value, idx) => {
    const h = (value / max) * plotH;
    const x = pad.left + idx * (plotW / values.length);
    const y = pad.top + plotH - h;

    if (many) {
      ctx.fillStyle = "#2563eb";
    } else {
      const localMean = mean(values.slice(Math.max(0, idx - 20), idx + 1));
      ctx.fillStyle = value > localMean * 1.8 ? "#b7791f" : "#a9b3c7";
    }
    ctx.fillRect(x, y, barW, h);
  });

  drawScale(ctx, 0, max, width, height, pad, false);
}

function drawAxes(ctx, width, height, pad) {
  ctx.strokeStyle = "#d8dde8";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(pad.left, pad.top);
  ctx.lineTo(pad.left, height - pad.bottom);
  ctx.lineTo(width - pad.right, height - pad.bottom);
  ctx.stroke();
  ctx.fillStyle = "#f7f8fb";
  ctx.fillRect(pad.left, pad.top, width - pad.left - pad.right, height - pad.top - pad.bottom);
}

function drawLegend(ctx, items, x, y) {
  ctx.font = "12px Microsoft YaHei, Arial";
  items.forEach(([label, color], idx) => {
    const offset = idx * 82;
    ctx.fillStyle = color;
    ctx.fillRect(x + offset, y - 8, 14, 3);
    ctx.fillStyle = "#667085";
    ctx.fillText(label, x + offset + 20, y - 3);
  });
}

function drawScale(ctx, min, max, width, height, pad, percent) {
  ctx.fillStyle = "#667085";
  ctx.font = "11px Microsoft YaHei, Arial";
  ctx.textAlign = "right";
  ctx.fillText(percent ? formatPct(max) : compactNumber(max), pad.left - 6, pad.top + 4);
  ctx.fillText(percent ? formatPct(min) : compactNumber(min), pad.left - 6, height - pad.bottom);
  ctx.textAlign = "left";
}

/* ============================================================
   REPORT RENDERING
   ============================================================ */

function renderHeader(rows, stats) {
  refs.assetTitle.textContent = state.fileName.replace(/\.csv$/i, "") || "行情分析";
  refs.assetMeta.textContent = `${stats.startDate} 至 ${stats.endDate} · ${stats.count} 条记录 · 最新收盘 ${formatNumber(stats.last)}`;
  refs.sourceQuality.textContent = "本地 CSV · 来源需人工核验";
}

function renderMetrics(stats) {
  const cards = [
    ["总收益", formatPct(stats.totalReturn), stats.totalReturn >= 0 ? "good" : "bad"],
    ["最大回撤", formatPct(stats.maxDd), stats.maxDd < -0.2 ? "bad" : stats.maxDd < -0.1 ? "warn" : "good"],
    ["年化波动", formatPct(stats.vol), stats.vol > 0.35 ? "bad" : stats.vol > 0.2 ? "warn" : "good"],
    ["RSI", stats.latestRsi == null ? "-" : stats.latestRsi.toFixed(1), stats.latestRsi > 70 ? "warn" : stats.latestRsi < 30 ? "warn" : "neutral"],
  ];
  refs.metricsGrid.innerHTML = cards.map(([label, value, tone]) => `
    <article class="metric-card">
      <span>${label}</span>
      <strong class="${tone}">${value}</strong>
    </article>
  `).join("");
}

function renderBadges(stats) {
  const trendText = stats.trend === "up" ? "短均线在长均线上方" : stats.trend === "down" ? "短均线在长均线下方" : "均线不足";
  refs.trendBadge.textContent = trendText;
  refs.trendBadge.className = `badge ${stats.trend === "up" ? "good" : stats.trend === "down" ? "warn" : "neutral"}`;
  refs.volumeBadge.textContent = stats.volumeRatio > 1.8 ? "放量" : stats.volumeRatio < 0.6 ? "缩量" : "正常";
  refs.volumeBadge.className = `badge ${stats.volumeRatio > 1.8 ? "warn" : "muted"}`;
}

function renderReview(stats) {
  const tags = [];
  if (stats.maxDd < -0.2) tags.push(["bad", "深度回撤"]);
  else if (stats.maxDd < -0.1) tags.push(["warn", "回撤需关注"]);
  if (stats.vol > 0.35) tags.push(["bad", "高波动"]);
  else if (stats.vol > 0.2) tags.push(["warn", "中等波动"]);
  if (stats.latestRsi > 70) tags.push(["warn", "RSI 偏热"]);
  if (stats.latestRsi < 30) tags.push(["warn", "RSI 偏冷"]);
  if (stats.volumeRatio > 1.8) tags.push(["warn", "成交量异常"]);
  if (!tags.length) tags.push(["good", "未见突出技术风险"]);
  refs.riskTags.innerHTML = tags.map(([tone, label]) => `<span class="tag ${tone}">${label}</span>`).join("");

  const questions = [
    "这份行情数据来自哪里？是否为官方、券商或可靠数据商？",
    "当前走势是趋势变化，还是短期反弹/回落？你的证据是哪一个指标？",
    "最大回撤是否超过你的承受范围？如果继续扩大，你的规则是什么？",
    "成交量异常是公告、业绩、政策还是情绪造成？有没有原始信息支持？",
    "如果你判断错了，哪个事实会最先证明你错？",
  ];
  refs.questions.innerHTML = questions.map((q) => `<li>${q}</li>`).join("");

  const trend = stats.trend === "up" ? "短期均线强于长期均线，说明近期价格相对偏强。" : stats.trend === "down" ? "短期均线弱于长期均线，说明近期价格相对偏弱。" : "均线样本不足，不能判断趋势。";
  const rsiText = stats.latestRsi > 70 ? "RSI 偏热，不等于一定下跌，但不适合只看涨。" : stats.latestRsi < 30 ? "RSI 偏冷，不等于一定反弹，需要看成交量和基本面。" : "RSI 处在中性区间，方向判断不能只靠它。";
  const ddText = `最大回撤为 ${formatPct(stats.maxDd)}，这是比总收益更重要的风险指标。`;
  const volText = `年化波动约 ${formatPct(stats.vol)}，波动越高，仓位越需要保守。`;
  refs.summary.innerHTML = `<p>${trend}</p><p>${rsiText}</p><p>${ddText}</p><p>${volText}</p>`;
}

/* ============================================================
   UTILITY FUNCTIONS
   ============================================================ */

function mean(values) {
  const valid = values.filter(Number.isFinite);
  if (!valid.length) return 0;
  return valid.reduce((a, b) => a + b, 0) / valid.length;
}

function stddev(values) {
  const valid = values.filter(Number.isFinite);
  if (valid.length < 2) return 0;
  const avg = mean(valid);
  const variance = valid.reduce((sum, value) => sum + (value - avg) ** 2, 0) / (valid.length - 1);
  return Math.sqrt(variance);
}

function lastFinite(values) {
  for (let i = values.length - 1; i >= 0; i -= 1) {
    if (Number.isFinite(values[i])) return values[i];
  }
  return null;
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value || min));
}

function formatPct(value) {
  if (!Number.isFinite(value)) return "-";
  return `${(value * 100).toFixed(2)}%`;
}

function formatNumber(value) {
  if (!Number.isFinite(value)) return "-";
  return value.toFixed(2);
}

function compactNumber(value) {
  if (!Number.isFinite(value)) return "-";
  if (Math.abs(value) >= 1e8) return `${(value / 1e8).toFixed(1)}亿`;
  if (Math.abs(value) >= 1e4) return `${(value / 1e4).toFixed(1)}万`;
  return value.toFixed(2);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/* ============================================================
   INITIALIZATION
   ============================================================ */

resizeAllCanvases();

(async () => {
  try {
    const resp = await fetch("./sample.csv");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const text = await resp.text();
    loadCsv(text, "sample_asset.csv");
  } catch (e) {
    // Sample data unavailable — user can upload their own CSV
  }
})();

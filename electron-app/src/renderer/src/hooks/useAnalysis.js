/**
 * useAnalysis — Computes technical indicators and statistics from raw OHLCV rows.
 * Works entirely in JS (no Python dependency) for core charting.
 * Supports both English (date/open/high/low/close/volume) and Chinese (日期/开盘/最高/最低/收盘/成交量) headers.
 */

import { useMemo } from 'react'

/* ── Helper: normalize row keys ────────────────────────────────────────── */

function normalizeRow(row) {
  const keyMap = {
    date: ['date', '日期', 'time', 'timestamp'],
    open: ['open', '开盘', 'o'],
    high: ['high', '最高', 'h'],
    low: ['low', '最低', 'l'],
    close: ['close', '收盘', 'c', 'price'],
    volume: ['volume', '成交量', 'v', 'vol'],
  }

  const result = {}
  for (const [target, candidates] of Object.entries(keyMap)) {
    for (const key of Object.keys(row)) {
      if (candidates.includes(key.toLowerCase().trim())) {
        result[target] = row[key]
        break
      }
    }
  }
  // Ensure numeric
  for (const k of ['open', 'high', 'low', 'close', 'volume']) {
    if (result[k] != null) result[k] = Number(result[k]) || 0
  }
  // Ensure date is string
  if (result.date != null) result.date = String(result.date)
  return result
}

/* ── SMA ───────────────────────────────────────────────────────────────── */

function sma(values, window) {
  const out = new Array(values.length).fill(null)
  let sum = 0
  for (let i = 0; i < values.length; i++) {
    sum += values[i]
    if (i >= window) sum -= values[i - window]
    if (i >= window - 1) out[i] = sum / window
  }
  return out
}

/* ── RSI ───────────────────────────────────────────────────────────────── */

function rsi(values, window = 14) {
  const out = new Array(values.length).fill(null)
  if (values.length <= window) return out

  let gains = 0, losses = 0
  for (let i = 1; i <= window; i++) {
    const change = values[i] - values[i - 1]
    if (change > 0) gains += change
    else losses += -change
  }

  let avgGain = gains / window
  let avgLoss = losses / window
  out[window] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss)

  for (let i = window + 1; i < values.length; i++) {
    const change = values[i] - values[i - 1]
    const gain = change > 0 ? change : 0
    const loss = change < 0 ? -change : 0
    avgGain = (avgGain * (window - 1) + gain) / window
    avgLoss = (avgLoss * (window - 1) + loss) / window
    out[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss)
  }

  return out
}

/* ── Drawdown ──────────────────────────────────────────────────────────── */

function drawdown(values) {
  const out = new Array(values.length).fill(0)
  let peak = values[0]
  for (let i = 0; i < values.length; i++) {
    if (values[i] > peak) peak = values[i]
    out[i] = values[i] / peak - 1
  }
  return out
}

/* ── Bollinger Bands ──────────────────────────────────────────────────── */

function bollinger(values, window = 20, stdDev = 2) {
  const middle = sma(values, window)
  const upper = new Array(values.length).fill(null)
  const lower = new Array(values.length).fill(null)

  for (let i = 0; i < values.length; i++) {
    if (middle[i] == null) continue
    const start = i - window + 1
    const segment = values.slice(start, i + 1)
    const mean = middle[i]
    const variance = segment.reduce((s, v) => s + (v - mean) ** 2, 0) / segment.length
    const sd = Math.sqrt(variance)
    upper[i] = mean + stdDev * sd
    lower[i] = mean - stdDev * sd
  }

  return { middle, upper, lower }
}

/* ── Returns & Stats ───────────────────────────────────────────────────── */

function computeReturns(closes) {
  const rets = []
  for (let i = 1; i < closes.length; i++) {
    rets.push(closes[i] / closes[i - 1] - 1)
  }
  return rets
}

function computeStats(closes, rets, dd) {
  const totalReturn = closes.length > 0 ? closes[closes.length - 1] / closes[0] - 1 : 0
  const maxDrawdown = dd.length > 0 ? Math.min(...dd) : 0

  let annualVol = 0
  if (rets.length > 1) {
    const mean = rets.reduce((s, r) => s + r, 0) / rets.length
    const variance = rets.reduce((s, r) => s + (r - mean) ** 2, 0) / (rets.length - 1)
    annualVol = Math.sqrt(variance) * Math.sqrt(252)
  }

  let sharpe = 0
  if (rets.length > 1 && annualVol > 0) {
    const mean = rets.reduce((s, r) => s + r, 0) / rets.length
    const dailyRf = 0.02 / 252
    sharpe = (mean - dailyRf) / Math.sqrt(rets.reduce((s, r) => s + (r - mean) ** 2, 0) / (rets.length - 1)) * Math.sqrt(252)
  }

  return { totalReturn, maxDrawdown, annualVolatility: annualVol, sharpeRatio: sharpe }
}

/* ── Main Hook ─────────────────────────────────────────────────────────── */

export default function useAnalysis(rows, params = {}) {
  const { smaWindows = [20, 60], rsiWindow = 14, bbWindow = 20 } = params

  return useMemo(() => {
    if (!rows || rows.length < 5) {
      return {
        closes: [],
        dates: [],
        sma20: [],
        sma60: [],
        rsi14: [],
        drawdown: [],
        bb: { middle: [], upper: [], lower: [] },
        returns: [],
        stats: { totalReturn: 0, maxDrawdown: 0, annualVolatility: 0, sharpeRatio: 0 },
      }
    }

    const normalized = rows.map(normalizeRow).filter(r => r.close > 0)
    if (normalized.length < 5) {
      return {
        closes: [],
        dates: [],
        sma20: [],
        sma60: [],
        rsi14: [],
        drawdown: [],
        bb: { middle: [], upper: [], lower: [] },
        returns: [],
        stats: { totalReturn: 0, maxDrawdown: 0, annualVolatility: 0, sharpeRatio: 0 },
      }
    }

    const closes = normalized.map(r => r.close)
    const dates = normalized.map(r => r.date)
    const sma20 = sma(closes, smaWindows[0])
    const sma60 = sma(closes, smaWindows[1])
    const rsi14 = rsi(closes, rsiWindow)
    const dd = drawdown(closes)
    const bb = bollinger(closes, bbWindow)
    const rets = computeReturns(closes)
    const stats = computeStats(closes, rets, dd)

    return {
      closes,
      dates,
      rows: normalized,
      sma20,
      sma60,
      rsi14,
      drawdown: dd,
      bb,
      returns: rets,
      stats,
    }
  }, [rows, smaWindows, rsiWindow, bbWindow])
}

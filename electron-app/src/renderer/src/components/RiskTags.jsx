import React from 'react'

export default function RiskTags({ rsi, analysis }) {
  const tags = []

  const { stats } = analysis || {}

  /* ── RSI signals ─────────────────────────────────────────────────────── */

  if (rsi != null) {
    if (rsi > 70) tags.push({ label: 'RSI偏热', type: 'warn' })
    else if (rsi < 30) tags.push({ label: 'RSI偏冷', type: 'good' })
    else if (rsi > 60) tags.push({ label: 'RSI偏强', type: 'accent' })
  }

  /* ── Drawdown warning ───────────────────────────────────────────────── */

  if (stats && stats.maxDrawdown < -0.2) {
    tags.push({ label: '深度回撤', type: 'warn' })
  }

  /* ── Volatility warning ──────────────────────────────────────────────── */

  if (stats && stats.annualVolatility > 0.35) {
    tags.push({ label: '高波动', type: 'warn' })
  }

  /* ── SMA cross signal ───────────────────────────────────────────────── */

  if (analysis) {
    const lastSMA20 = analysis.sma20[analysis.sma20.length - 1]
    const lastSMA60 = analysis.sma60[analysis.sma60.length - 1]
    if (lastSMA20 != null && lastSMA60 != null) {
      if (lastSMA20 > lastSMA60) tags.push({ label: 'MA金叉', type: 'good' })
      else if (lastSMA20 < lastSMA60) tags.push({ label: 'MA死叉', type: 'warn' })
    }
  }

  /* ── Volume anomaly ──────────────────────────────────────────────────── */

  if (analysis && analysis.rows && analysis.rows.length >= 20) {
    const recentVols = analysis.rows.slice(-20).map(r => r.volume || 0)
    const avg20 = recentVols.reduce((s, v) => s + v, 0) / 20
    const lastVol = recentVols[recentVols.length - 1]
    if (avg20 > 0 && lastVol / avg20 > 2) {
      tags.push({ label: '成交量异常', type: 'accent' })
    }
  }

  if (tags.length === 0) {
    tags.push({ label: 'Normal', type: 'neutral' })
  }

  const typeClass = {
    warn: 'badge-warn',
    good: 'badge-good',
    neutral: 'badge-neutral',
    accent: 'badge-accent',
  }

  return (
    <div className="flex gap-sm items-center" style={{ flexWrap: 'wrap' }}>
      {tags.map((t, i) => (
        <span key={i} className={`badge ${typeClass[t.type]}`}>
          {t.label}
        </span>
      ))}
    </div>
  )
}

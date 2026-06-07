import React from 'react'

function formatPercent(val) {
  if (val == null || isNaN(val)) return '--'
  return (val * 100).toFixed(2) + '%'
}

function formatNum(val, decimals = 2) {
  if (val == null || isNaN(val)) return '--'
  return val.toFixed(decimals)
}

export default function MetricsGrid({ stats, rsi, closes }) {
  if (!stats) return null

  const { totalReturn, maxDrawdown, annualVolatility, sharpeRatio } = stats

  const lastClose = closes && closes.length > 0 ? closes[closes.length - 1] : null

  const metrics = [
    {
      label: 'Total Return',
      value: formatPercent(totalReturn),
      warn: false,
      colorClass: totalReturn >= 0 ? 'metric-positive' : 'metric-negative',
    },
    {
      label: 'Max Drawdown',
      value: formatPercent(maxDrawdown),
      warn: maxDrawdown < -0.2,
      colorClass: maxDrawdown < -0.2 ? 'metric-negative' : '',
    },
    {
      label: 'Ann. Volatility',
      value: formatPercent(annualVolatility),
      warn: annualVolatility > 0.35,
      colorClass: annualVolatility > 0.35 ? 'metric-negative' : '',
    },
    {
      label: 'Sharpe Ratio',
      value: formatNum(sharpeRatio, 2),
      warn: sharpeRatio < 0,
      colorClass: sharpeRatio >= 1 ? 'metric-positive' : sharpeRatio < 0 ? 'metric-negative' : '',
    },
    {
      label: 'RSI (14)',
      value: rsi != null ? formatNum(rsi, 1) : '--',
      warn: rsi > 70 || rsi < 30,
      colorClass: rsi > 70 ? 'metric-negative' : rsi < 30 ? 'metric-positive' : '',
    },
  ]

  return (
    <div className="flex gap-md" style={{ flexWrap: 'wrap' }}>
      {metrics.map((m, i) => (
        <div key={m.label} className="card flex-1" style={{ minWidth: '140px' }}>
          <div className="metric-label">{m.label}</div>
          <div className={`metric-value ${m.colorClass}`}>
            {m.value}
            {m.warn && (
              <span style={{ fontSize: 10, marginLeft: 6, fontWeight: 400 }}>
                ⚠
              </span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

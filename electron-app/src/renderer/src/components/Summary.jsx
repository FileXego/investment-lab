import React from 'react'

export default function Summary({ analysis, assetName }) {
  const { stats, sma20, sma60, rsi14, closes } = analysis || {}

  if (!stats) {
    return (
      <div className="card">
        <h3>Summary</h3>
        <p className="summary-text">数据不足，无法生成分析摘要。</p>
      </div>
    )
  }

  const { totalReturn, maxDrawdown, annualVolatility, sharpeRatio } = stats

  const lastSMA20 = sma20 && sma20.length > 0 ? sma20[sma20.length - 1] : null
  const lastSMA60 = sma60 && sma60.length > 0 ? sma60[sma60.length - 1] : null
  const lastRSI = rsi14 && rsi14.length > 0 ? rsi14[rsi14.length - 1] : null
  const lastClose = closes && closes.length > 0 ? closes[closes.length - 1] : null

  /* ── Build summary sentences ─────────────────────────────────────────── */

  const trendSentence = () => {
    if (lastSMA20 == null || lastSMA60 == null) return '均线数据不足。'
    if (lastSMA20 > lastSMA60) return '短期均线（SMA20）位于长期均线（SMA60）之上，呈现<strong>上升趋势</strong>。'
    if (lastSMA20 < lastSMA60) return '短期均线（SMA20）位于长期均线（SMA60）之下，呈现<strong>下降趋势</strong>。'
    return '短期与长期均线接近，趋势<strong>不明朗</strong>。'
  }

  const rsiSentence = () => {
    if (lastRSI == null) return ''
    if (lastRSI > 70) return `<span class="negative">RSI为 ${lastRSI.toFixed(1)}，处于超买区间。</span>`
    if (lastRSI < 30) return `<span class="positive">RSI为 ${lastRSI.toFixed(1)}，处于超卖区间。</span>`
    return `RSI为 ${lastRSI.toFixed(1)}，处于中性区间。`
  }

  const drawdownSentence = () => {
    if (maxDrawdown === 0) return '未出现明显回撤。'
    const ddPct = (maxDrawdown * 100).toFixed(2)
    if (maxDrawdown < -0.2) return `<span class="negative">最大回撤为 ${ddPct}%，深度较大，需关注风险。</span>`
    return `最大回撤为 ${ddPct}%。`
  }

  const volatilitySentence = () => {
    const volPct = (annualVolatility * 100).toFixed(2)
    if (annualVolatility > 0.35) return `<span class="negative">年化波动率 ${volPct}%，波动较高。</span>`
    return `年化波动率 ${volPct}%。`
  }

  const sharpeSentence = () => {
    if (sharpeRatio >= 1) return `<span class="positive">夏普比率 ${sharpeRatio.toFixed(2)}，风险调整后收益良好。</span>`
    if (sharpeRatio >= 0) return `夏普比率 ${sharpeRatio.toFixed(2)}。`
    return `<span class="negative">夏普比率 ${sharpeRatio.toFixed(2)}，风险调整后收益为负。</span>`
  }

  return (
    <div className="card">
      <div className="card-header">
        <h3>分析摘要</h3>
      </div>
      <p
        className="summary-text"
        dangerouslySetInnerHTML={{
          __html: [
            trendSentence(),
            rsiSentence(),
            drawdownSentence(),
            volatilitySentence(),
            sharpeSentence(),
          ].filter(Boolean).join(' '),
        }}
      />
    </div>
  )
}

import React from 'react'

export default function Questions({ analysis, assetName }) {
  const { stats, sma20, sma60, rsi14, closes, rows } = analysis || {}

  const lastSMA20 = sma20 && sma20.length > 0 ? sma20[sma20.length - 1] : null
  const lastSMA60 = sma60 && sma60.length > 0 ? sma60[sma60.length - 1] : null
  const lastRSI = rsi14 && rsi14.length > 0 ? rsi14[rsi14.length - 1] : null
  const lastClose = closes && closes.length > 0 ? closes[closes.length - 1] : null

  const questions = [
    {
      q: '数据来源是什么？覆盖了多少个交易日？',
      hint: rows ? `${rows.length} 条数据记录` : '未加载',
    },
    {
      q: '当前趋势如何（上升/下降/盘整）？MA指标如何交叉？',
      hint: lastSMA20 && lastSMA60
        ? `SMA20: ${lastSMA20.toFixed(2)}, SMA60: ${lastSMA60.toFixed(2)} — ${lastSMA20 > lastSMA60 ? 'SMA20 > SMA60 (金叉/上升)' : 'SMA20 < SMA60 (死叉/下降)'}`
        : '待计算',
    },
    {
      q: '最大回撤是多少？发生在什么时间段？',
      hint: stats ? `最大回撤: ${(stats.maxDrawdown * 100).toFixed(2)}%` : '待计算',
    },
    {
      q: '成交量是否有异常放大的日期？是否有重大事项？',
      hint: rows ? '请检查成交量柱状图中高于均量2倍以上的日期' : '待计算',
    },
    {
      q: '是否与其他数据源交叉验证？分析结论是否经过核验？',
      hint: '建议使用 Python bridge 生成完整报告进行交叉验证',
    },
  ]

  return (
    <ol className="questions-list">
      {questions.map((item, i) => (
        <li key={i}>
          <span style={{ fontWeight: 500, color: 'var(--ink-primary)' }}>{item.q}</span>
          <br />
          <span className="text-sm text-muted">💡 {item.hint}</span>
        </li>
      ))}
    </ol>
  )
}

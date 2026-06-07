import React, { useState, useEffect, useCallback } from 'react'

const SIGNAL_LABELS = {
  strong_bullish: { label: '强烈看涨', color: 'var(--deep-green)', bg: '#e8f5e8' },
  bullish: { label: '看涨', color: 'var(--sage)', bg: '#eef7ef' },
  neutral: { label: '中性', color: 'var(--amber)', bg: '#fdf6e8' },
  bearish: { label: '看跌', color: 'var(--red-muted)', bg: '#fceeee' },
  strong_bearish: { label: '强烈看跌', color: 'var(--red-muted)', bg: '#f8e0e0' },
}

const FACTOR_NAMES = {
  trend: '趋势',
  momentum: '动量',
  volatility: '波动',
  volume: '成交量',
  support_resistance: '支撑阻力',
  cross_asset: '跨资产',
  geopolitics: '国际政治',
  event_bias: '事件偏向',
  reliability: '来源可信度',
  risk_intensity: '风险强度',
  relevance: '资产相关性',
  sentiment: '事件情绪',
  asset_relevance: '资产相关性',
  realized_impact: '实际影响',
  abnormality: '异常收益',
  persistence: '持续性',
  technical_alignment: '技术一致性',
}

const FORMULA_NAMES = {
  'Macro policy transmission': '宏观政策传导',
  'Company disclosure reaction': '公司披露反应',
  'Regulatory risk repricing': '监管风险重估',
  'Sector-cycle transmission': '行业周期传导',
  'Global macro risk channel': '全球宏观风险通道',
  'Geopolitical risk channel': '国际政治风险通道',
  'General event cycle': '通用事件周期',
}

function signalMeta(signal) {
  return SIGNAL_LABELS[signal] || SIGNAL_LABELS.neutral
}

function pct(value, digits = 1) {
  if (value == null || !Number.isFinite(Number(value))) return 'n/a'
  return `${(Number(value) * 100).toFixed(digits)}%`
}

function score(value, digits = 2) {
  if (value == null || !Number.isFinite(Number(value))) return 'n/a'
  const n = Number(value)
  return `${n > 0 ? '+' : ''}${n.toFixed(digits)}`
}

function price(value) {
  if (value == null || !Number.isFinite(Number(value))) return 'n/a'
  return Number(value).toFixed(2)
}

function factorScore(value) {
  if (value == null || !Number.isFinite(Number(value))) return 'n/a'
  return `${Number(value).toFixed(1)}`
}

function translatedFormulaName(name) {
  return FORMULA_NAMES[name] || name || '事件周期公式'
}

function ReturnForecast({ forecast }) {
  const rows = Array.isArray(forecast?.forecasts) ? forecast.forecasts : []
  if (!rows.length) return null

  return (
    <div className="return-forecast-grid">
      {rows.map((row) => (
        <div className="return-forecast-card" key={row.horizon_days}>
          <span className="return-forecast-label">T+{row.horizon_days} 估计</span>
          <strong className={Number(row.expected_return) >= 0 ? 'text-good' : 'text-bad'}>
            {pct(row.expected_return, 2)}
          </strong>
          <span className="return-forecast-price">目标价 {price(row.expected_price)}</span>
          <span className="return-forecast-range">
            区间 {pct(row.range_low_return, 1)} 至 {pct(row.range_high_return, 1)}
          </span>
        </div>
      ))}
      <p className="return-forecast-note">
        幅度来自方向得分、近期波动率和历史前向波动；用于训练，不是承诺收益。
      </p>
    </div>
  )
}

function CycleTests({ tests, runtimeMs }) {
  if (!tests?.summary) return null
  const summary = tests.summary
  const cycles = Array.isArray(tests.cycles) ? tests.cycles.slice(0, 6) : []
  const accuracy = summary.accuracy == null ? '样本不足' : pct(summary.accuracy, 1)

  return (
    <div className="cycle-section">
      <div className="cycle-header">
        <h4>事件周期检验</h4>
        <span className="text-xs text-muted">事后验证，不代表因果</span>
      </div>

      <div className="cycle-summary-grid">
        <div>
          <span className="cycle-label">重大事件</span>
          <strong>{summary.major_event_count || 0}</strong>
        </div>
        <div>
          <span className="cycle-label">已验证</span>
          <strong>{summary.tested_count || 0}</strong>
        </div>
        <div>
          <span className="cycle-label">方向准确率</span>
          <strong>{accuracy}</strong>
        </div>
        <div>
          <span className="cycle-label">计算耗时</span>
          <strong>{runtimeMs ?? 'n/a'} ms</strong>
        </div>
      </div>

      {tests.general_formula && (
        <div className="cycle-formula">
          <span>通用公式</span>
          <p>{tests.general_formula}</p>
        </div>
      )}

      {cycles.length > 0 && (
        <div className="cycle-list">
          {cycles.map((cycle) => {
            const meta = signalMeta(cycle.prediction?.signal)
            const correct = cycle.test?.correct
            const factorEntries = Object.entries(cycle.factor_scores || {})
              .sort((a, b) => Math.abs(Number(b[1])) - Math.abs(Number(a[1])))
              .slice(0, 4)
            return (
              <div className="cycle-row" key={cycle.event_id}>
                <div className="cycle-row-main">
                  <span className="cycle-date mono">{cycle.event_date || cycle.market_date}</span>
                  <span className="cycle-title">{cycle.title || '未命名事件'}</span>
                  <span
                    className="cycle-signal"
                    style={{ color: meta.color, background: meta.bg }}
                  >
                    {meta.label} {score(cycle.prediction?.direction_score)}
                  </span>
                </div>
                <div className="cycle-row-sub">
                  <span>{translatedFormulaName(cycle.formula_name)}</span>
                  <span>T+{cycle.test_horizon_days || '-'} 验证</span>
                  <span>预测 {pct(cycle.prediction?.expected_return, 2)}</span>
                  <span>实际 {pct(cycle.realized?.return, 2)}</span>
                  <span>影响 {factorScore(cycle.influence_score)}</span>
                  <span className={correct === true ? 'text-good' : correct === false ? 'text-bad' : 'text-muted'}>
                    {correct === true ? '方向正确' : correct === false ? '方向相反' : '未形成检验'}
                  </span>
                </div>
                {factorEntries.length > 0 && (
                  <div className="cycle-chip-row">
                    {factorEntries.map(([key, value]) => (
                      <span key={key} className="cycle-chip">
                        {FACTOR_NAMES[key] || key}: {factorScore(value)}
                      </span>
                    ))}
                  </div>
                )}
                {cycle.formula && <div className="cycle-code mono">{cycle.formula}</div>}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function PredictionCard({ assetId, benchmarkId }) {
  const [prediction, setPrediction] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [showFactors, setShowFactors] = useState(false)

  const fetchPrediction = useCallback(async () => {
    const api = window.investmentAPI
    if (!api || !assetId) return
    setLoading(true)
    try {
      const result = await api.runPrediction(assetId, benchmarkId || null)
      setPrediction(result)
      setError(null)
    } catch (err) {
      setError(err.message || 'Prediction failed')
    } finally {
      setLoading(false)
    }
  }, [assetId, benchmarkId])

  useEffect(() => { fetchPrediction() }, [fetchPrediction])

  if (loading && !prediction) {
    return (
      <div className="card fade-in">
        <div className="card-header"><h3>预测引擎</h3></div>
        <p className="text-sm text-muted">计算中...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="card fade-in">
        <div className="card-header"><h3>预测引擎</h3></div>
        <p className="text-sm" style={{ color: 'var(--red-muted)' }}>{error}</p>
      </div>
    )
  }

  if (!prediction || prediction.error) {
    return (
      <div className="card fade-in">
        <div className="card-header"><h3>预测引擎</h3></div>
        <p className="text-sm text-muted">{prediction?.error || '数据不足'}</p>
      </div>
    )
  }

  const p = prediction.prediction
  const sig = signalMeta(p.signal)
  const dirPct = ((p.direction_score + 1) / 2 * 100).toFixed(0)

  return (
    <div className="card fade-in stagger-2">
      <div className="card-header">
        <h3>预测引擎</h3>
        <button className="btn btn-sm btn-outline" onClick={() => setShowFactors(!showFactors)}>
          {showFactors ? '收起因子' : '展开因子'}
        </button>
      </div>

      <div
        className="prediction-banner"
        style={{ background: sig.bg, borderLeft: `4px solid ${sig.color}` }}
      >
        <div className="prediction-banner-head">
          <div>
            <span className="prediction-label" style={{ color: sig.color }}>{sig.label}</span>
            <span className="prediction-sub">
              方向得分 {score(p.direction_score)} · 置信度 {pct(p.confidence, 0)}
            </span>
          </div>
        </div>
        <div className="prediction-bar">
          <div
            className="prediction-bar-dot"
            style={{ left: `${dirPct}%`, background: sig.color }}
          />
          <div
            className="prediction-bar-fill"
            style={{ width: `${dirPct}%`, background: sig.color }}
          />
        </div>
        <div className="prediction-scale">
          <span>看跌</span><span>中性</span><span>看涨</span>
        </div>
      </div>

      <ReturnForecast forecast={prediction.return_forecast} />

      {showFactors && (
        <div className="fade-in">
          <h4 className="prediction-section-title">因子明细（动态权重）</h4>
          <table className="factor-table">
            <thead>
              <tr>
                <th>因子</th><th>得分</th><th>方向</th><th>精度</th><th>权重</th><th>贡献</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(prediction.factors || {}).map(([key, f]) => {
                const isPositive = f.score > 0
                const wPct = ((f.weight || 0) * 100).toFixed(0)
                const basePct = ((f.baseline_weight || 0) * 100).toFixed(0)
                const changed = wPct !== basePct
                return (
                  <tr key={key}>
                    <td style={{ fontWeight: 500 }}>{FACTOR_NAMES[key] || key}</td>
                    <td className={isPositive ? 'text-good' : f.score < 0 ? 'text-bad' : ''}>
                      {score(f.score)}
                    </td>
                    <td>
                      <span className={`tag ${isPositive ? 'good' : f.score < 0 ? 'bad' : 'muted'}`}>
                        {f.label}
                      </span>
                    </td>
                    <td>{pct(f.accuracy, 0)}</td>
                    <td title={`基线=${basePct}%`}>
                      {wPct}%{changed ? <span style={{ fontSize: 10, color: 'var(--amber)' }}> 调整</span> : ''}
                    </td>
                    <td className={f.contribution > 0 ? 'text-good' : f.contribution < 0 ? 'text-bad' : ''}>
                      {score(f.contribution, 3)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <p className="text-xs text-muted" style={{ marginTop: 8 }}>
            * 权重基于近 20 日方向检验动态调整。它用于训练判断，不是投资建议。
          </p>
        </div>
      )}

      <CycleTests tests={prediction.event_cycle_tests} runtimeMs={prediction.runtime_ms} />

      <div className="prediction-footer">
        <span className="text-xs text-muted">
          数据点: {prediction.data_points} · 基准日: {prediction.date}
        </span>
        <button className="btn btn-sm btn-outline" onClick={fetchPrediction} disabled={loading}>
          {loading ? '刷新中...' : '刷新预测'}
        </button>
      </div>
    </div>
  )
}

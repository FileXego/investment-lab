import React from 'react'

function pct(value) {
  if (value == null || !Number.isFinite(Number(value))) return 'n/a'
  return `${(Number(value) * 100).toFixed(2)}%`
}

function safeDate(value) {
  return typeof value === 'string' ? value : ''
}

function riskLabel(level) {
  if (level === 'high') return '高风险'
  if (level === 'medium') return '中风险'
  return '低风险'
}

function categoryLabel(category) {
  const labels = {
    macro_policy: '宏观/政策',
    regulation: '监管',
    company_disclosure: '公司公告',
    sector_cycle: '行业周期',
    global_macro: '全球宏观',
    unverified: '待核验',
    cold_training: '冷门训练',
    education: '学习材料',
  }
  return labels[category] || '事件'
}

export default function EventTimeline({ events = [], selectedEvent, onSelect }) {
  const visible = [...events]
    .sort((a, b) => safeDate(b.eventDate).localeCompare(safeDate(a.eventDate)))
    .slice(0, 24)

  return (
    <div className="card event-panel">
      <div className="card-header">
        <h3>事件标注与事后观察</h3>
        <span className="event-count">{events.length} 条</span>
      </div>

      {visible.length === 0 ? (
        <div className="event-empty">
          暂无可标注事件。先运行 automation/run_events.ps1，或使用菜单里的 Collect Events。
        </div>
      ) : (
        <div className="event-layout">
          <div className="event-list">
            {visible.map((event) => {
              const active = selectedEvent?.id === event.id
              const labels = event.labels || []
              const unreliable = labels.includes('unreliable')
              return (
                <button
                  key={event.id}
                  className={`event-item ${active ? 'active' : ''}`}
                  onClick={() => onSelect?.(event)}
                >
                  <span className="event-date mono">{event.eventDate || '未知日期'}</span>
                  <span className={`event-risk ${event.riskLevel || 'low'}`}>
                    {unreliable ? '待核验' : riskLabel(event.riskLevel)}
                  </span>
                  <span className="event-title">{event.title || '未命名事件'}</span>
                  <span className="event-meta">
                    {categoryLabel(event.category)} · 可信度 {event.reliabilityScore || 1}/5
                  </span>
                </button>
              )
            })}
          </div>

          <EventDetail event={selectedEvent || visible[0]} />
        </div>
      )}
    </div>
  )
}

function EventDetail({ event }) {
  if (!event) return null
  const sourceText = [event.sourceName, event.authority].filter(Boolean).join(' / ')
  const labels = event.labels || []
  const trainingOnly = labels.includes('training_only')

  return (
    <div className="event-detail">
      <div className="event-detail-head">
        <span className={`event-risk ${event.riskLevel || 'low'}`}>
          {labels.includes('unreliable') ? '待核验' : riskLabel(event.riskLevel)}
        </span>
        <span className="event-category">{categoryLabel(event.category)}</span>
        {trainingOnly && <span className="event-category">训练项</span>}
      </div>

      <h4>{event.title || '未命名事件'}</h4>
      {event.summary && <p className="event-summary">{event.summary}</p>}

      <div className="event-source">
        <span>{sourceText || '本地记录'}</span>
        {event.sourceUrl && (
          <a
            href={event.sourceUrl}
            rel="noreferrer"
            onClick={(e) => {
              e.preventDefault()
              window.open(event.sourceUrl, '_blank', 'noopener,noreferrer')
            }}
          >
            查看来源
          </a>
        )}
      </div>

      {event.expectedChannels?.length > 0 && (
        <div className="event-chip-row">
          {event.expectedChannels.map((channel) => (
            <span key={channel} className="event-chip">{channel}</span>
          ))}
        </div>
      )}

      {event.impacts?.length > 0 && (
        <div className="event-impact-grid">
          {event.impacts.map((impact) => (
            <div key={impact.windowDays} className="event-impact">
              <span className="event-impact-label">T+{impact.windowDays}</span>
              <span className="event-impact-value mono">{pct(impact.assetReturn)}</span>
              {impact.abnormalReturn != null && (
                <span className="event-impact-sub mono">相对 {pct(impact.abnormalReturn)}</span>
              )}
            </div>
          ))}
        </div>
      )}

      {event.questions?.length > 0 && (
        <div className="event-questions">
          <strong>拷问</strong>
          {event.questions.slice(0, 3).map((q, idx) => (
            <p key={idx}>{q}</p>
          ))}
        </div>
      )}
    </div>
  )
}

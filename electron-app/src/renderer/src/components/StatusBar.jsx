import React, { useState, useEffect, useCallback } from 'react'

export default function StatusBar() {
  const [status, setStatus] = useState({ loading: true })

  const fetchStatus = useCallback(async () => {
    try {
      const api = window.investmentAPI
      if (!api) return

      let collection = null
      let stats = null
      let attempts = 0

      // Retry up to 3 times (DB may not be ready on first render)
      while (attempts < 3) {
        try {
          ;[collection, stats] = await Promise.all([
            api.dbCollectionStatus(),
            api.dbStats(),
          ])
          break
        } catch {
          attempts++
          if (attempts < 3) await new Promise((r) => setTimeout(r, 500))
        }
      }

      if (collection || stats) {
        setStatus({
          loading: false,
          lastRun: collection?.runAt || null,
          assetCount: stats?.assetCount || 0,
          priceCount: stats?.priceCount || 0,
          issues: collection?.issues || [],
        })
      } else {
        setStatus({ loading: false, noData: true })
      }
    } catch {
      setStatus({ loading: false, error: true })
    }
  }, [])

  useEffect(() => {
    fetchStatus()
    const interval = setInterval(fetchStatus, 60000) // refresh every 60s
    return () => clearInterval(interval)
  }, [fetchStatus])

  if (status.loading) {
    return (
      <footer className="status-bar">
        <span className="status-dot muted" />
        <span className="text-sm text-muted">加载数据状态...</span>
      </footer>
    )
  }

  if (status.error) {
    return (
      <footer className="status-bar status-warn">
        <span className="status-dot warn" />
        <span className="text-sm">数据库连接失败 — 请先运行数据采集</span>
      </footer>
    )
  }

  if (status.noData) {
    return (
      <footer className="status-bar">
        <span className="status-dot muted" />
        <span className="text-sm text-muted">尚无数据 — 运行采集后显示状态</span>
      </footer>
    )
  }

  const hasIssues = status.issues && status.issues.length > 0
  const lastRunDisplay = status.lastRun
    ? new Date(status.lastRun).toLocaleString('zh-CN')
    : '尚未采集'

  return (
    <footer className={`status-bar ${hasIssues ? 'status-warn' : ''}`}>
      <span className={`status-dot ${hasIssues ? 'warn' : 'good'}`} />
      <span className="text-sm">
        数据更新: {lastRunDisplay}
        {' · '}
        {status.assetCount} 标的 / {status.priceCount?.toLocaleString()} 条行情
      </span>
      {hasIssues && (
        <span className="text-sm status-issues" title={status.issues.join('\n')}>
          ⚠ {status.issues.length} 个采集问题
        </span>
      )}
      <span className="status-spacer" />
      <span className="text-xs text-muted">Investment Lab v{window.investmentAPI ? '1.0' : 'dev'}</span>
    </footer>
  )
}

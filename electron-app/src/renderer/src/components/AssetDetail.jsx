import React, { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useApp, getMarket, marketLabels, marketEmoji } from '../context/AppContext'
import useAnalysis from '../hooks/useAnalysis'
import MetricsGrid from './MetricsGrid'
import PriceChart from './PriceChart'
import VolumeChart from './VolumeChart'
import DrawdownChart from './DrawdownChart'
import RiskTags from './RiskTags'
import Summary from './Summary'
import Questions from './Questions'
import PredictionCard from './PredictionCard'
import EventTimeline from './EventTimeline'

export default function AssetDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { assetList, loading } = useApp()
  const [events, setEvents] = useState([])
  const [selectedEvent, setSelectedEvent] = useState(null)

  /* ── Lookup asset from context ──────────────────────────────────────── */

  const asset = useMemo(() => {
    const decodedId = decodeURIComponent(id)
    return assetList.find(a => (a.id || a.name) === decodedId)
  }, [assetList, id])

  const analysis = useAnalysis(asset?.rows || [])

  const assetId = asset?.id || asset?.name || id
  const market = useMemo(() => getMarket(assetId), [assetId])
  const lastRSI = analysis.rsi14.length > 0 ? analysis.rsi14[analysis.rsi14.length - 1] : null
  const eventStartDate = analysis.dates?.[0] || ''
  const eventEndDate = analysis.dates?.[analysis.dates.length - 1] || ''

  useEffect(() => {
    const api = window.investmentAPI
    if (!api?.listEvents || !assetId || !eventStartDate || !eventEndDate) {
      setEvents([])
      setSelectedEvent(null)
      return undefined
    }

    let cancelled = false

    const loadEvents = async () => {
      try {
        const data = await api.listEvents(assetId, eventStartDate, eventEndDate)
        if (cancelled) return
        const nextEvents = Array.isArray(data) ? data : []
        setEvents(nextEvents)
        setSelectedEvent(nextEvents[nextEvents.length - 1] || null)
      } catch (err) {
        console.error('Failed to load events:', err)
        if (!cancelled) {
          setEvents([])
          setSelectedEvent(null)
        }
      }
    }

    loadEvents()
    const unsubscribe = api.onRefreshEvents ? api.onRefreshEvents(loadEvents) : null
    return () => {
      cancelled = true
      if (typeof unsubscribe === 'function') unsubscribe()
    }
  }, [assetId, eventStartDate, eventEndDate])

  /* ── Not found state ────────────────────────────────────────────────── */

  if (!asset && !loading) {
    return (
      <div className="empty-state fade-in">
        <div className="icon">🔍</div>
        <h3>未找到资产</h3>
        <p>无法找到ID为 {id} 的资产数据。</p>
        <button className="btn btn-outline mt-md" onClick={() => navigate('/')}>
          ← 返回首页
        </button>
      </div>
    )
  }

  /* ── Loading state ──────────────────────────────────────────────────── */

  if (!asset) {
    return (
      <div className="empty-state fade-in">
        <span className="spinner" />
        <p>加载中...</p>
      </div>
    )
  }

  /* ── Render ─────────────────────────────────────────────────────────── */

  return (
    <div className="detail-page">
      {/* Header bar */}
      <div className="detail-header fade-in">
        <button className="btn btn-outline btn-sm" onClick={() => navigate('/')}>
          ← 返回首页
        </button>
        <div className="detail-header-info">
          <h1>{asset.name || assetId}</h1>
          <span className="market-badge">{marketEmoji[market]} {marketLabels[market]}</span>
          {lastRSI !== null && <RiskTags rsi={lastRSI} analysis={analysis} />}
        </div>
      </div>

      {/* Metrics row */}
      {analysis.stats && analysis.rows && analysis.rows.length >= 5 && (
        <div className="fade-in stagger-1">
          <MetricsGrid stats={analysis.stats} rsi={lastRSI} closes={analysis.closes} />
        </div>
      )}

      {/* Price chart */}
      {analysis.rows && analysis.rows.length > 0 && (
        <div className="fade-in stagger-2">
          <PriceChart
            rows={analysis.rows}
            sma20={analysis.sma20}
            sma60={analysis.sma60}
            bb={analysis.bb}
            dates={analysis.dates}
            events={events}
            onEventSelect={setSelectedEvent}
          />
        </div>
      )}

      {analysis.rows && analysis.rows.length > 0 && (
        <div className="fade-in stagger-3">
          <EventTimeline
            events={events}
            selectedEvent={selectedEvent}
            onSelect={setSelectedEvent}
          />
        </div>
      )}

      {/* Volume + Drawdown side by side */}
      {analysis.rows && analysis.rows.length > 0 && (
        <div className="flex gap-lg detail-charts-row fade-in stagger-3">
          <div className="flex-1" style={{ minWidth: 0 }}>
            <VolumeChart rows={analysis.rows} dates={analysis.dates} />
          </div>
          <div className="flex-1" style={{ minWidth: 0 }}>
            <DrawdownChart drawdown={analysis.drawdown} dates={analysis.dates} />
          </div>
        </div>
      )}

      {/* Text analysis */}
      {analysis.stats && analysis.rows && analysis.rows.length >= 5 && (
        <>
          <div className="fade-in stagger-4">
            <Summary analysis={analysis} assetName={asset.name} />
          </div>
          <div className="card fade-in stagger-4">
            <div className="card-header">
              <h3>事实核查清单</h3>
            </div>
            <Questions analysis={analysis} assetName={asset.name} />
          </div>
        </>
      )}

      {/* Prediction engine */}
      <PredictionCard assetId={asset.id || asset.name} benchmarkId="sp500_spy" />

      {/* Data quality footer */}
      {asset.rows && asset.rows.length > 0 && (
        <div className="detail-footer fade-in stagger-4">
          <div className="card">
            <div className="card-header">
              <h3>数据质量</h3>
            </div>
            <div className="detail-footer-grid">
              <div>
                <span className="footer-label">数据行数</span>
                <span className="footer-value">{asset.rows.length}</span>
              </div>
              <div>
                <span className="footer-label">日期范围</span>
                <span className="footer-value">
                  {asset.rows[0]?.date || '未知'}
                  {' ~ '}
                  {asset.rows[asset.rows.length - 1]?.date || '未知'}
                </span>
              </div>
              <div>
                <span className="footer-label">数据源</span>
                <span className="footer-value">Python Bridge / DB</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

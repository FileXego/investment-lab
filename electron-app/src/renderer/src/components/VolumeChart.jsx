import React, { useEffect, useRef } from 'react'
import { createChart } from 'lightweight-charts'

export default function VolumeChart({ rows, dates }) {
  const containerRef = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    if (!containerRef.current || !rows || rows.length === 0) return

    const container = containerRef.current
    const chart = createChart(container, {
      width: container.clientWidth,
      height: 260,
      layout: {
        background: { color: '#1c1410' },
        textColor: 'rgba(250, 247, 242, 0.7)',
      },
      grid: {
        vertLines: { color: '#2a2018' },
        horzLines: { color: '#2a2018' },
      },
      crosshair: {
        mode: 1,
        vertLine: { color: 'rgba(196, 149, 46, 0.4)', width: 1, style: 2 },
        horzLine: { color: 'rgba(196, 149, 46, 0.4)', width: 1, style: 2 },
      },
      timeScale: {
        borderColor: '#2a2018',
        timeVisible: false,
      },
      rightPriceScale: {
        borderColor: '#2a2018',
      },
    })

    chartRef.current = chart

    /* ── Color bars based on close vs open ──────────────────────────── */

    const volumeData = rows.map((r, i) => {
      const isUp = r.close >= r.open
      return {
        time: dates[i] || r.date || String(i),
        value: r.volume || 0,
        color: isUp ? 'rgba(90, 125, 90, 0.7)' : 'rgba(139, 85, 85, 0.7)',
      }
    })

    const volumeSeries = chart.addHistogramSeries({
      color: '#5a7d5a',
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    })

    volumeSeries.setData(volumeData)

    /* ── Override individual bar colors ─────────────────────────────── */

    volumeSeries.applyOptions({
      color: '#5a7d5a',
    })

    // Set per-bar coloring via setData with individual options
    volumeSeries.setData(
      volumeData.map(d => ({
        time: d.time,
        value: d.value,
        color: d.color,
      }))
    )

    /* ── Responsive ──────────────────────────────────────────────────── */

    const handleResize = () => {
      if (containerRef.current && chartRef.current) {
        chartRef.current.applyOptions({ width: containerRef.current.clientWidth })
      }
    }
    const observer = new ResizeObserver(handleResize)
    observer.observe(container)

    return () => {
      observer.disconnect()
      chart.remove()
      chartRef.current = null
    }
  }, [rows, dates])

  const totalVol = rows ? rows.reduce((s, r) => s + (r.volume || 0), 0) : 0
  const avgVol = rows && rows.length > 0 ? totalVol / rows.length : 0

  return (
    <div className="card" style={{ padding: '12px', height: '100%' }}>
      <div className="card-header">
        <h3>Volume</h3>
        <span className="text-sm text-muted">
          Avg: {avgVol > 1e6 ? (avgVol / 1e6).toFixed(1) + 'M' : avgVol > 1e3 ? (avgVol / 1e3).toFixed(1) + 'K' : Math.round(avgVol)}
        </span>
      </div>
      <div
        ref={containerRef}
        className="chart-container"
        style={{ height: '260px', width: '100%' }}
      />
    </div>
  )
}

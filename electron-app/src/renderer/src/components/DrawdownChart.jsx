import React, { useEffect, useRef } from 'react'
import { createChart } from 'lightweight-charts'

export default function DrawdownChart({ drawdown, dates }) {
  const containerRef = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    if (!containerRef.current || !drawdown || drawdown.length === 0) return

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
        vertLine: { color: 'rgba(139, 85, 85, 0.4)', width: 1, style: 2 },
        horzLine: { color: 'rgba(139, 85, 85, 0.4)', width: 1, style: 2 },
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

    const areaData = drawdown.map((v, i) => ({
      time: dates[i] || String(i),
      value: v,
    }))

    const areaSeries = chart.addAreaSeries({
      topColor: 'rgba(139, 85, 85, 0.35)',
      bottomColor: 'rgba(139, 85, 85, 0.02)',
      lineColor: '#8b5555',
      lineWidth: 1.5,
      priceLineVisible: false,
      lastValueVisible: true,
    })

    areaSeries.setData(areaData)

    /* ── Zero line marker ────────────────────────────────────────────── */

    const markerData = [{ time: areaData[0]?.time, value: 0 }, { time: areaData[areaData.length - 1]?.time, value: 0 }]
    const zeroLine = chart.addLineSeries({
      color: 'rgba(250, 247, 242, 0.25)',
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    })
    zeroLine.setData(markerData)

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
  }, [drawdown, dates])

  const maxDD = drawdown && drawdown.length > 0
    ? (Math.min(...drawdown) * 100).toFixed(2)
    : '--'

  return (
    <div className="card" style={{ padding: '12px', height: '100%' }}>
      <div className="card-header">
        <h3>Drawdown</h3>
        <span className="text-sm" style={{ color: 'var(--red-muted)' }}>
          Max: {maxDD}%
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

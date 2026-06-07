import React, { useEffect, useRef } from 'react'
import { createChart } from 'lightweight-charts'

const MAX_EVENT_MARKERS = 36

function markerColor(event) {
  if (event.riskLevel === 'high') return '#c98888'
  if (event.labels?.includes('unreliable')) return '#d08a4f'
  if (event.category === 'macro_policy') return '#c4952e'
  if (event.category === 'company_disclosure') return '#7b8c7b'
  return '#d7c7ad'
}

function markerShape(event) {
  if (event.riskLevel === 'high' || event.labels?.includes('unreliable')) return 'arrowDown'
  if (event.category === 'company_disclosure') return 'square'
  return 'circle'
}

function eventPriority(event) {
  let score = Number(event.reliabilityScore || 1)
  if (event.riskLevel === 'high') score += 20
  if (event.labels?.includes('unreliable')) score += 15
  if (event.riskLevel === 'medium') score += 8
  if (event.category === 'company_disclosure') score += 10
  if (event.category === 'macro_policy') score += 6
  if ((event.impacts || []).length > 0) score += 5
  return score
}

function markerText(event, count) {
  if (count > 1) return String(count)
  if (event.riskLevel === 'high' || event.labels?.includes('unreliable')) return '!'
  return undefined
}

function makeCandleData(rows, dates) {
  return rows.map((row, index) => ({
    time: row.date || dates?.[index] || String(index),
    open: row.open,
    high: row.high,
    low: row.low,
    close: row.close,
  }))
}

function mapEventsToMarkerGroups(events, candleData) {
  const candleTimes = candleData.map((point) => String(point.time))
  const markerTimeFor = (eventDate) => candleTimes.find((time) => time >= String(eventDate))

  const grouped = (events || [])
    .filter((event) => event?.eventDate)
    .filter((event) => !(event.labels || []).includes('training_only'))
    .map((event) => ({ ...event, markerTime: markerTimeFor(event.eventDate) }))
    .filter((event) => event.markerTime)
    .reduce((acc, event) => {
      const key = String(event.markerTime)
      if (!acc[key]) acc[key] = []
      acc[key].push(event)
      return acc
    }, {})

  return Object.entries(grouped)
    .map(([markerTime, group]) => {
      const sorted = [...group].sort((a, b) => eventPriority(b) - eventPriority(a))
      return { markerTime, events: sorted, lead: sorted[0] }
    })
    .sort((a, b) => a.markerTime.localeCompare(b.markerTime))
    .slice(-MAX_EVENT_MARKERS)
}

export default function PriceChart({ rows, sma20, sma60, bb, dates, events = [], onEventSelect }) {
  const containerRef = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    if (!containerRef.current || !rows || rows.length === 0) return undefined

    const container = containerRef.current
    const width = container.clientWidth
    const height = container.clientHeight || 480

    const chart = createChart(container, {
      width,
      height,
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
        timeVisible: true,
        secondsVisible: false,
      },
      rightPriceScale: {
        borderColor: '#2a2018',
      },
    })
    chartRef.current = chart

    const candleData = makeCandleData(rows, dates)
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: '#5a7d5a',
      downColor: '#8b5555',
      borderUpColor: '#5a7d5a',
      borderDownColor: '#8b5555',
      wickUpColor: '#5a7d5a',
      wickDownColor: '#8b5555',
    })
    candlestickSeries.setData(candleData)

    const eventGroups = mapEventsToMarkerGroups(events, candleData)
    if (eventGroups.length > 0) {
      candlestickSeries.setMarkers(eventGroups.map((group) => ({
        time: group.markerTime,
        position: group.lead.riskLevel === 'high' || group.lead.labels?.includes('unreliable') ? 'aboveBar' : 'belowBar',
        color: markerColor(group.lead),
        shape: markerShape(group.lead),
        text: markerText(group.lead, group.events.length),
      })))

      const eventsByTime = eventGroups.reduce((acc, group) => {
        acc[String(group.markerTime)] = group.events
        return acc
      }, {})
      chart.subscribeClick((param) => {
        const key = param?.time ? String(param.time) : ''
        const hit = eventsByTime[key]?.[0]
        if (hit && onEventSelect) onEventSelect(hit)
      })
    }

    if (sma20) {
      const sma20Data = sma20
        .map((value, index) => value != null ? { time: candleData[index]?.time, value } : null)
        .filter(Boolean)
      if (sma20Data.length > 0) {
        const series = chart.addLineSeries({
          color: '#c4952e',
          lineWidth: 1.5,
          priceLineVisible: false,
          lastValueVisible: false,
        })
        series.setData(sma20Data)
      }
    }

    if (sma60) {
      const sma60Data = sma60
        .map((value, index) => value != null ? { time: candleData[index]?.time, value } : null)
        .filter(Boolean)
      if (sma60Data.length > 0) {
        const series = chart.addLineSeries({
          color: '#8b6914',
          lineWidth: 1.5,
          priceLineVisible: false,
          lastValueVisible: false,
        })
        series.setData(sma60Data)
      }
    }

    if (bb && bb.upper && bb.lower) {
      const upperData = bb.upper
        .map((value, index) => value != null ? { time: candleData[index]?.time, value } : null)
        .filter(Boolean)
      const lowerData = bb.lower
        .map((value, index) => value != null ? { time: candleData[index]?.time, value } : null)
        .filter(Boolean)

      if (upperData.length > 0) {
        const series = chart.addLineSeries({
          color: 'rgba(139, 105, 20, 0.35)',
          lineWidth: 1,
          priceLineVisible: false,
          lastValueVisible: false,
        })
        series.setData(upperData)
      }
      if (lowerData.length > 0) {
        const series = chart.addLineSeries({
          color: 'rgba(139, 105, 20, 0.35)',
          lineWidth: 1,
          priceLineVisible: false,
          lastValueVisible: false,
        })
        series.setData(lowerData)
      }
    }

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
  }, [rows, sma20, sma60, bb, dates, events, onEventSelect])

  return (
    <div className="card" style={{ padding: '12px' }}>
      <div className="card-header">
        <h3>Price Chart</h3>
        <div className="flex gap-sm items-center" style={{ fontSize: 11 }}>
          <span style={{ color: '#c4952e' }}>- SMA20</span>
          <span style={{ color: '#8b6914' }}>- SMA60</span>
        </div>
      </div>
      <div
        ref={containerRef}
        className="chart-container"
        style={{ height: '480px', width: '100%' }}
      />
    </div>
  )
}

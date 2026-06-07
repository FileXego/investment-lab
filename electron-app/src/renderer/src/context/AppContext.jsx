import React, { createContext, useContext, useState, useEffect, useCallback } from 'react'

const AppContext = createContext(null)

function parseCSV(csvText) {
  // Normalize line endings (CRLF → LF)
  const normalized = csvText.replace(/\r\n?/g, '\n').trim()
  const lines = normalized.split('\n')
  if (lines.length < 2) return []

  // RFC-4180: split respecting quoted fields
  const splitCSVLine = (line) => {
    const out = []; let cur = ''; let quoted = false
    for (let i = 0; i < line.length; i++) {
      const ch = line[i]
      if (ch === '"') {
        if (quoted && line[i + 1] === '"') { cur += '"'; i++ }
        else { quoted = !quoted }
      } else if (ch === ',' && !quoted) { out.push(cur.trim()); cur = '' }
      else { cur += ch }
    }
    out.push(cur.trim()); return out
  }

  const headers = splitCSVLine(lines[0]).map(h => h.trim().toLowerCase())
  return lines.slice(1).map(line => {
    const cells = splitCSVLine(line)
    const row = {}
    headers.forEach((h, i) => {
      const v = (cells[i] || '').trim()
      row[h] = (v === '' || !isFinite(+v)) ? v : +v
    })
    return row
  })
}

/**
 * Parse a text string into rows based on file extension.
 * Supports: .csv (comma), .tsv/.txt (tab), .json (array-of-arrays or array-of-objects).
 */
export function parseFile(text, ext) {
  const extLc = ext.toLowerCase()
  if (extLc === '.json') {
    const data = JSON.parse(text)
    if (!Array.isArray(data)) throw new Error('JSON must be an array (of arrays or objects)')
    if (data.length === 0) return []
    if (Array.isArray(data[0])) {
      // Array-of-arrays: first row is headers
      const headers = data[0].map(h => String(h).trim().toLowerCase())
      return data.slice(1).map(row => {
        const obj = {}
        headers.forEach((h, i) => {
          const v = (row[i] !== undefined ? String(row[i]) : '').trim()
          obj[h] = isNaN(+v) || v === '' ? v : +v
        })
        return obj
      })
    }
    // Array-of-objects: collect all keys from every object
    const allKeys = [...new Set(data.flatMap(obj => Object.keys(obj)))]
    return data.map(row => {
      const obj = {}
      allKeys.forEach(k => {
        const v = (row[k] !== undefined ? String(row[k]) : '').trim()
        obj[k.toLowerCase()] = (v === '' || !isFinite(+v)) ? v : +v
      })
      return obj
    })
  }

  if (extLc === '.tsv' || extLc === '.txt') {
    // Tab-separated (or pipe-separated fallback)
    const normalized = text.replace(/\r\n?/g, '\n').trim()
    const lines = normalized.split('\n')
    if (lines.length < 2) return []
    // Detect separator: prefer tab, fall back to pipe
    const sep = lines[0].includes('\t') ? '\t' : (lines[0].includes('|') ? '|' : '\t')
    const headers = lines[0].split(sep).map(h => h.trim().toLowerCase())
    return lines.slice(1).map(line => {
      const cells = line.split(sep)
      const row = {}
      headers.forEach((h, i) => {
        const v = (cells[i] || '').trim()
        row[h] = (v === '' || !isFinite(+v)) ? v : +v
      })
      return row
    })
  }

  // Default: CSV
  return parseCSV(text)
}

/** Strip BOM from text if present */
function stripBOM(text) {
  if (text.charCodeAt(0) === 0xFEFF) return text.slice(1)
  return text
}

export function getMarket(assetId) {
  if (!assetId) return 'other'
  if (assetId.startsWith('us_') || assetId.startsWith('nasdaq_') || assetId.startsWith('sp500_')) return 'us'
  if (assetId.startsWith('hk_')) return 'hk'
  if (assetId.startsWith('cn_')) return 'cn'
  if (assetId.startsWith('gold_')) return 'commodity'
  return 'other'
}

export const marketLabels = { us: '美股', hk: '港股', cn: 'A股', commodity: '黄金商品', other: '其他' }
export const marketEmoji = { us: '🇺🇸', hk: '🇭🇰', cn: '🇨🇳', commodity: '🥇', other: '📊' }

export function AppProvider({ children }) {
  const [assetList, setAssetList] = useState([])
  const [loading, setLoading] = useState(false)
  const [intelReport, setIntelReport] = useState('')
  const [error, setError] = useState('')

  const loadMarketData = useCallback(async () => {
    const api = window.investmentAPI
    if (!api) return
    setLoading(true)
    setError('')
    try {
      const data = await api.listMarketData()
      setAssetList(Array.isArray(data) ? data : [])
    } catch (err) {
      console.error('Failed to load market data:', err)
      setError('无法加载市场数据。请先采集数据。')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadIntelReport = useCallback(async () => {
    try {
      const report = await window.investmentAPI.getIntelReport()
      if (report) setIntelReport(report)
    } catch (err) {
      console.error('Failed to load intel report:', err)
    }
  }, [])

  const handleCollectData = useCallback(async () => {
    const api = window.investmentAPI
    if (!api) { setError('API not available — running outside Electron'); return }
    setLoading(true)
    setError('')
    try {
      await window.investmentAPI.runPython('market_data/collect_market_data.py', [])
      await loadMarketData()
    } catch (err) {
      setError('数据采集失败: ' + (err.message || err))
    } finally {
      setLoading(false)
    }
  }, [loadMarketData])

  const handleGenerateIntel = useCallback(async () => {
    const api = window.investmentAPI
    if (!api) { setError('API not available — running outside Electron'); return }
    setLoading(true)
    setError('')
    try {
      await window.investmentAPI.runPython('automation/investment_intel.py', [])
      await loadIntelReport()
    } catch (err) {
      setError('报告生成失败: ' + (err.message || err))
    } finally {
      setLoading(false)
    }
  }, [loadIntelReport])

  const handleLoadSample = useCallback(async () => {
    const api = window.investmentAPI
    if (!api) { setError('API not available'); return }
    setLoading(true)
    try {
      const text = await api.loadSampleCsv()
      if (!text) throw new Error('Sample data not available')
      const rows = parseFile(stripBOM(text), '.csv')
      if (rows.length > 0) {
        const newAsset = { id: `sample_${Date.now()}`, name: 'Sample Stock', rows }
        setAssetList(prev => {
          const exists = prev.some(a => a.name === 'Sample Stock')
          if (exists) return prev.map(a => a.name === 'Sample Stock' ? { ...a, rows } : a)
          return [...prev, newAsset]
        })
      }
    } catch (err) {
      setError('加载示例数据失败')
    } finally {
      setLoading(false)
    }
  }, [])

  const handleOpenCsv = useCallback(async () => {
    try {
      const filePath = await window.investmentAPI.openFileDialog()
      if (!filePath) return
      setLoading(true)
      setError('')
      const ext = '.' + filePath.split('.').pop().toLowerCase()

      if (ext === '.xlsx') {
        // Use Python bridge for Excel files
        const data = await window.investmentAPI.convertXlsx(filePath)
        if (data && data.data) {
          const newAsset = { id: `file_${Date.now()}`, name: data.name || 'Excel Data', rows: data.data }
          setAssetList(prev => [...prev, newAsset])
        }
      } else if (ext === '.csv') {
        // CSV files use the Python bridge for indicator computation
        const result = await window.investmentAPI.runPython('python-bridge/bridge.py', ['compute', filePath])
        if (!result.stdout || !result.stdout.trim()) throw new Error('Bridge returned empty response')
        const data = JSON.parse(result.stdout.trim())
        if (data.data) {
          const newAsset = { id: `csv_${Date.now()}`, name: data.name || 'CSV Data', rows: data.data }
          setAssetList(prev => [...prev, newAsset])
        }
      } else {
        // JSON / TSV / TXT: read directly and parse
        const textData = await window.investmentAPI.readTextFile(filePath)
        const cleaned = stripBOM(textData)
        const rows = parseFile(cleaned, ext)
        if (rows.length > 0) {
          const name = filePath.split(/[\\/]/).pop().replace(/\.[^.]+$/, '')
          const newAsset = { id: `file_${Date.now()}`, name, rows }
          setAssetList(prev => [...prev, newAsset])
        }
      }
    } catch (err) {
      setError('打开文件失败: ' + (err.message || err))
    } finally {
      setLoading(false)
    }
  }, [])

  const handleFileOpen = useCallback(async (filePath) => {
    setLoading(true)
    setError('')
    try {
      const ext = '.' + filePath.split('.').pop().toLowerCase()

      if (ext === '.xlsx') {
        const data = await window.investmentAPI.convertXlsx(filePath)
        if (data && data.data) {
          const newAsset = { id: `file_${Date.now()}`, name: data.name || 'Excel Data', rows: data.data }
          setAssetList(prev => [...prev, newAsset])
        }
      } else if (ext === '.csv') {
        const result = await window.investmentAPI.runPython('python-bridge/bridge.py', ['compute', filePath])
        if (!result.stdout || !result.stdout.trim()) throw new Error('Bridge returned empty response')
        const data = JSON.parse(result.stdout.trim())
        if (data.data) {
          const newAsset = { id: `file_${Date.now()}`, name: data.name || 'File Data', rows: data.data }
          setAssetList(prev => [...prev, newAsset])
        }
      } else {
        // JSON / TSV / TXT: read directly and parse
        const textData = await window.investmentAPI.readTextFile(filePath)
        const cleaned = stripBOM(textData)
        const rows = parseFile(cleaned, ext)
        if (rows.length > 0) {
          const name = filePath.split(/[\\/]/).pop().replace(/\.[^.]+$/, '')
          const newAsset = { id: `file_${Date.now()}`, name, rows }
          setAssetList(prev => [...prev, newAsset])
        }
      }
    } catch (err) {
      setError('加载文件失败: ' + (err.message || err))
    } finally {
      setLoading(false)
    }
  }, [])

  const addAsset = useCallback((asset) => {
    setAssetList(prev => {
      const exists = prev.some(a => (a.id || a.name) === (asset.id || asset.name))
      if (exists) return prev
      return [...prev, asset]
    })
  }, [])

  useEffect(() => {
    const api = window.investmentAPI
    if (!api) {
      console.warn('investmentAPI not available — running in browser without Electron')
      return
    }
    loadMarketData()
    loadIntelReport()

    const unsubData = api.onRefreshData ? api.onRefreshData(() => loadMarketData()) : null
    const unsubIntel = api.onRefreshIntel ? api.onRefreshIntel(() => loadIntelReport()) : null
    const unsubFile = api.onFileOpen ? api.onFileOpen((path) => handleFileOpen(path)) : null

    return () => {
      if (typeof unsubData === 'function') unsubData()
      if (typeof unsubIntel === 'function') unsubIntel()
      if (typeof unsubFile === 'function') unsubFile()
    }
  }, [loadMarketData, loadIntelReport, handleFileOpen])

  const value = {
    assetList,
    loading,
    intelReport,
    error,
    setError,
    addAsset,
    loadMarketData,
    loadIntelReport,
    handleCollectData,
    handleGenerateIntel,
    handleLoadSample,
    handleOpenCsv,
  }

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp() {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used within AppProvider')
  return ctx
}

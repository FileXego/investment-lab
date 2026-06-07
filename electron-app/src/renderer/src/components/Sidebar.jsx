import React, { useState, useCallback, useEffect, useRef } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useApp, getMarket, marketLabels, marketEmoji, parseFile } from '../context/AppContext'

/* ── localStorage helpers ────────────────────────────────────────────── */
function loadJSON(key, fallback) {
  try { const v = localStorage.getItem(key); return v ? JSON.parse(v) : fallback } catch { return fallback }
}

const EXPANDED_KEY = 'sidebar_expanded_cats'
const CUSTOM_CATS_KEY = 'sidebar_custom_categories'
const PINNED_KEY = 'sidebar_pinned_assets'
const ASSET_CAT_MAP_KEY = 'sidebar_asset_cat_map'

export default function Sidebar() {
  const {
    assetList, loading, intelReport, error, setError,
    addAsset, handleCollectData, handleGenerateIntel,
    handleLoadSample, handleOpenCsv,
  } = useApp()
  const navigate = useNavigate()
  const location = useLocation()
  const [intelOpen, setIntelOpen] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const [pinLimitMsg, setPinLimitMsg] = useState(false)

  /* ── B1: Expanded categories (persisted to localStorage) ───────────── */
  const [expandedCats, setExpandedCats] = useState(() =>
    loadJSON(EXPANDED_KEY, { us: true, hk: true, cn: true, commodity: true, other: true })
  )
  useEffect(() => { try { localStorage.setItem(EXPANDED_KEY, JSON.stringify(expandedCats)) } catch {} }, [expandedCats])

  const toggleCat = useCallback((m) => {
    setExpandedCats(prev => ({ ...prev, [m]: !prev[m] }))
  }, [])

  /* ── B3: Pinned assets (max 4, persisted to localStorage) ──────────── */
  const [pinnedAssetIds, setPinnedAssetIds] = useState(() => loadJSON(PINNED_KEY, []))
  useEffect(() => { try { localStorage.setItem(PINNED_KEY, JSON.stringify(pinnedAssetIds)) } catch {} }, [pinnedAssetIds])

  const pinnedAssets = assetList.filter(a => pinnedAssetIds.includes(a.id || a.name || ''))
  const MAX_PINS = 4

  const handlePin = useCallback((asset) => {
    const id = asset.id || asset.name || ''
    setPinnedAssetIds(prev => {
      if (prev.includes(id)) return prev // already pinned
      if (prev.length >= MAX_PINS) {
        setPinLimitMsg(true)
        setTimeout(() => setPinLimitMsg(false), 2500)
        return prev
      }
      return [...prev, id]
    })
  }, [])

  const handleUnpin = useCallback((assetId) => {
    setPinnedAssetIds(prev => prev.filter(id => id !== assetId))
  }, [])

  /* ── B2: Custom categories (persisted to localStorage) ─────────────── */
  const [customCats, setCustomCats] = useState(() => loadJSON(CUSTOM_CATS_KEY, []))
  useEffect(() => { try { localStorage.setItem(CUSTOM_CATS_KEY, JSON.stringify(customCats)) } catch {} }, [customCats])

  // assetId → customCategoryId mapping
  const [assetCatMap, setAssetCatMap] = useState(() => loadJSON(ASSET_CAT_MAP_KEY, {}))
  useEffect(() => { try { localStorage.setItem(ASSET_CAT_MAP_KEY, JSON.stringify(assetCatMap)) } catch {} }, [assetCatMap])

  const [addingCat, setAddingCat] = useState(false)
  const [newCatName, setNewCatName] = useState('')
  const addCatInputRef = useRef(null)
  const [editingCatId, setEditingCatId] = useState(null)
  const [editCatName, setEditCatName] = useState('')

  useEffect(() => {
    if (addingCat && addCatInputRef.current) addCatInputRef.current.focus()
  }, [addingCat])

  const handleAddCategory = useCallback(() => {
    const name = newCatName.trim()
    if (!name) return
    setCustomCats(prev => [...prev, { id: `custom_${Date.now()}`, name }])
    setNewCatName('')
    setAddingCat(false)
  }, [newCatName])

  const handleDeleteCategory = useCallback((catId) => {
    setCustomCats(prev => prev.filter(c => c.id !== catId))
    // Also clean up asset assignments to this category
    setAssetCatMap(prev => {
      const next = { ...prev }
      Object.keys(next).forEach(k => { if (next[k] === catId) delete next[k] })
      return next
    })
  }, [])

  const handleStartEdit = useCallback((cat) => {
    setEditingCatId(cat.id)
    setEditCatName(cat.name)
  }, [])

  const handleSaveEdit = useCallback(() => {
    if (!editCatName.trim()) return
    setCustomCats(prev => prev.map(c => c.id === editingCatId ? { ...c, name: editCatName.trim() } : c))
    setEditingCatId(null)
    setEditCatName('')
  }, [editingCatId, editCatName])

  const handleAssignCategory = useCallback((assetId, catId) => {
    setAssetCatMap(prev => ({ ...prev, [assetId]: catId }))
  }, [])

  /* ── Group assets by market ─────────────────────────────────────────── */
  const groups = {}
  for (const asset of assetList) {
    const id = asset.id || asset.name || ''
    const market = getMarket(id)
    if (!groups[market]) groups[market] = []
    groups[market].push(asset)
  }

  // Custom category groups: assets assigned to each custom category
  const customGroups = {}
  for (const cat of customCats) {
    customGroups[cat.id] = assetList.filter(a => assetCatMap[a.id || a.name || ''] === cat.id)
  }

  const marketOrder = ['us', 'hk', 'cn', 'commodity', 'other']

  /* ── B4: Multi-format drag-drop ────────────────────────────────────── */

  const handleDrop = useCallback((e) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    if (!file) return
    const name = file.name
    const ext = '.' + name.split('.').pop().toLowerCase()
    const supportedExts = ['.csv', '.tsv', '.txt', '.json', '.xlsx']
    if (!supportedExts.includes(ext)) return

    if (ext === '.xlsx') {
      // XLSX must be processed via Python bridge (needs file.path in Electron)
      const filePath = file.path
      if (!filePath) {
        setError('无法读取Excel文件路径')
        return
      }
      setError('')
      window.investmentAPI.convertXlsx(filePath)
        .then(data => {
          if (data && data.data && data.data.length > 0) {
            const newAsset = { id: `dropped_${Date.now()}`, name: name.replace(/\.[^.]+$/, ''), rows: data.data }
            addAsset(newAsset)
            navigate(`/asset/${encodeURIComponent(newAsset.id)}`)
          }
        })
        .catch(err => setError('解析Excel文件失败: ' + (err.message || err)))
      return
    }

    // Text-based formats: read as text and parse
    const reader = new FileReader()
    reader.onload = (evt) => {
      const text = evt.target.result
      try {
        const rows = parseFile(text, ext)
        if (rows.length > 0) {
          const newAsset = { id: `dropped_${Date.now()}`, name: name.replace(/\.[^.]+$/, ''), rows }
          addAsset(newAsset)
          navigate(`/asset/${encodeURIComponent(newAsset.id)}`)
        }
      } catch (err) {
        setError('解析文件失败: ' + err.message)
      }
    }
    reader.onerror = () => setError('读取文件失败')
    reader.readAsText(file)
  }, [addAsset, navigate, setError])

  const handleDragOver = useCallback((e) => { e.preventDefault(); setDragOver(true) }, [])
  const handleDragLeave = useCallback(() => setDragOver(false), [])

  /* ── Intel render ──────────────────────────────────────────────────── */

  const parseInlineMarkdown = (text) => {
    const parts = []
    const regex = /\[([^\]]+)\]\(([^)]+)\)/g
    let last = 0
    let m
    while ((m = regex.exec(text)) !== null) {
      const url = m[2]
      const label = m[1]
      if (m.index > last) parts.push(text.slice(last, m.index))
      parts.push(
        <a key={m.index} href={url} className="intel-link"
          onClick={(e) => { e.preventDefault(); window.open(url, '_blank', 'noopener,noreferrer') }}
        >{label}</a>
      )
      last = regex.lastIndex
    }
    if (last < text.length) parts.push(text.slice(last))
    return parts.length > 0 ? parts : text
  }

  const renderIntelContent = (md) => {
    if (!md) return null
    const lines = md.split('\n')
    return lines.map((line, i) => {
      const key = `${i}-${line.slice(0, 20)}`
      if (line.startsWith('### ')) return <div key={key} className="markdown-h3">{parseInlineMarkdown(line.slice(4))}</div>
      if (line.startsWith('## ')) return <div key={key} className="markdown-h2">{parseInlineMarkdown(line.slice(3))}</div>
      if (line.startsWith('# ')) return <div key={key} className="markdown-h1">{parseInlineMarkdown(line.slice(2))}</div>
      if (line.startsWith('- ')) return <li key={key} style={{ marginLeft: 16 }}>{parseInlineMarkdown(line.slice(2))}</li>
      if (line.trim() === '') return <br key={key} />
      return <p key={key}>{parseInlineMarkdown(line)}</p>
    })
  }

  /* ── Helper: render one asset item with pin + assign ───────────────── */
  const renderAssetItem = (asset, showPin = true, showAssign = false) => {
    const assetId = asset.id || asset.name || ''
    const encodedId = encodeURIComponent(assetId)
    const isActive = location.pathname === `/asset/${encodedId}`
    const lastClose = asset.rows && asset.rows.length > 0
      ? asset.rows[asset.rows.length - 1]?.close
      : null
    const isPinned = pinnedAssetIds.includes(assetId)

    return (
      <div
        key={assetId}
        className={`asset-item ${isActive ? 'active' : ''}`}
        onClick={() => navigate(`/asset/${encodedId}`)}
      >
        <span className="name">{asset.name || assetId}</span>
        {lastClose != null && (
          <span className="price">{Number(lastClose).toFixed(2)}</span>
        )}
        {showPin && (
          <button
            className={`pin-btn ${isPinned ? 'pinned' : ''}`}
            title={isPinned ? '已置顶' : '置顶'}
            onClick={(e) => { e.stopPropagation(); isPinned ? handleUnpin(assetId) : handlePin(asset) }}
          >
            {isPinned ? '★' : '☆'}
          </button>
        )}
        {showAssign && customCats.length > 0 && (
          <select
            className="asset-assign-select"
            value={assetCatMap[assetId] || ''}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => { e.stopPropagation(); handleAssignCategory(assetId, e.target.value) }}
          >
            <option value="">—</option>
            {customCats.map(cat => (
              <option key={cat.id} value={cat.id}>{cat.name}</option>
            ))}
          </select>
        )}
      </div>
    )
  }

  return (
    <aside className="sidebar">
      {/* Brand */}
      <div className="sidebar-brand">
        <h1>Investment Lab</h1>
        <div className="accent-line" />
      </div>

      {/* Data source */}
      <div className="sidebar-section">
        <h2>数据源</h2>
        <div
          className={`drop-zone ${dragOver ? 'drag-over' : ''}`}
          onDrop={handleDrop}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
        >
          拖拽CSV/TSV/JSON/XLSX文件到此处
        </div>
        <button className="btn btn-sm btn-file btn-block mb-sm" onClick={handleOpenCsv}>
          Open File...
        </button>
        <button className="btn btn-sm btn-file btn-block" onClick={handleLoadSample}>
          Load Sample
        </button>
      </div>

      {/* B3: Pinned assets section */}
      {pinnedAssets.length > 0 && (
        <div className="pinned-section">
          <div className="pinned-section-title">📌 置顶 ({pinnedAssets.length}/{MAX_PINS})</div>
          {pinnedAssets.map(asset => {
            const id = asset.id || asset.name || ''
            const encodedId = encodeURIComponent(id)
            const isActive = location.pathname === `/asset/${encodedId}`
            const lastClose = asset.rows && asset.rows.length > 0
              ? asset.rows[asset.rows.length - 1]?.close
              : null
            return (
              <div
                key={id}
                className={`pinned-asset-item ${isActive ? 'active' : ''}`}
                onClick={() => navigate(`/asset/${encodedId}`)}
              >
                <span className="name">{asset.name || id}</span>
                {lastClose != null && (
                  <span className="price">{Number(lastClose).toFixed(2)}</span>
                )}
                <button
                  className="unpin-btn"
                  title="取消置顶"
                  onClick={(e) => { e.stopPropagation(); handleUnpin(id) }}
                >
                  ❌
                </button>
              </div>
            )
          })}
        </div>
      )}
      {pinLimitMsg && (
        <div className="pin-limit-msg">已达到最大置顶数量（{MAX_PINS}个）</div>
      )}

      {/* Market categories */}
      <div className="sidebar-section">
        <h2>市场分类 ({assetList.length})</h2>
      </div>
      <div className="sidebar-categories">
        {/* Built-in market categories */}
        {marketOrder.map(market => {
          const assets = groups[market] || []
          if (assets.length === 0) return null
          const isExpanded = expandedCats[market] !== false
          return (
            <div key={market} className="category-panel">
              <div className="category-header" onClick={() => toggleCat(market)}>
                <span className={`category-arrow ${isExpanded ? 'open' : ''}`}>▶</span>
                <span className="category-label">{marketEmoji[market]} {marketLabels[market]}</span>
                <span className="category-count">{assets.length}</span>
              </div>
              {isExpanded && (
                <div className="category-content">
                  {assets.map(asset => renderAssetItem(asset, true, true))}
                </div>
              )}
            </div>
          )
        })}

        {/* B2: Custom categories */}
        {customCats.map(cat => {
          const assets = customGroups[cat.id] || []
          const catKey = `custom_${cat.id}`
          const isExpanded = expandedCats[catKey] !== false
          return (
            <div key={cat.id} className="category-panel custom-category">
              <div className="category-header" onClick={() => toggleCat(catKey)}>
                <span className={`category-arrow ${isExpanded ? 'open' : ''}`}>▶</span>
                {editingCatId === cat.id ? (
                  <input
                    className="category-edit-input"
                    value={editCatName}
                    onChange={e => setEditCatName(e.target.value)}
                    onBlur={handleSaveEdit}
                    onKeyDown={e => { if (e.key === 'Enter') handleSaveEdit(); if (e.key === 'Escape') setEditingCatId(null) }}
                    onClick={e => e.stopPropagation()}
                    autoFocus
                  />
                ) : (
                  <span className="category-label">📂 {cat.name}</span>
                )}
                <span className="category-count">{assets.length}</span>
                {editingCatId !== cat.id && (
                  <>
                    <button
                      className="cat-edit-btn"
                      title="重命名"
                      onClick={(e) => { e.stopPropagation(); handleStartEdit(cat) }}
                    >
                      ✏️
                    </button>
                    <button
                      className="cat-delete-btn"
                      title="删除分类"
                      onClick={(e) => { e.stopPropagation(); handleDeleteCategory(cat.id) }}
                    >
                      ❌
                    </button>
                  </>
                )}
              </div>
              {isExpanded && assets.length > 0 && (
                <div className="category-content">
                  {assets.map(asset => renderAssetItem(asset, true, false))}
                </div>
              )}
              {isExpanded && assets.length === 0 && (
                <div className="category-empty">拖拽或分配资产到此分类</div>
              )}
            </div>
          )
        })}

        {/* Add custom category button */}
        {addingCat ? (
          <div className="add-category-inline">
            <input
              ref={addCatInputRef}
              className="category-edit-input"
              placeholder="输入分类名称..."
              value={newCatName}
              onChange={e => setNewCatName(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter') handleAddCategory()
                if (e.key === 'Escape') { setAddingCat(false); setNewCatName('') }
              }}
              onBlur={() => { if (!newCatName.trim()) { setAddingCat(false) } }}
            />
            <button className="btn btn-sm btn-secondary" onClick={handleAddCategory}>确定</button>
            <button className="btn btn-sm btn-outline" onClick={() => { setAddingCat(false); setNewCatName('') }}>取消</button>
          </div>
        ) : (
          <button className="add-category-btn" onClick={() => setAddingCat(true)}>
            + 添加分类
          </button>
        )}

        {assetList.length === 0 && customCats.length === 0 && (
          <div className="sidebar-empty">尚无数据 — 请先采集数据</div>
        )}
      </div>

      {/* Actions */}
      <div className="sidebar-section">
        <h2>操作</h2>
        <button
          className="btn btn-primary btn-block mb-sm"
          onClick={handleCollectData}
          disabled={loading}
        >
          {loading ? <span className="spinner-sm" /> : null}
          Collect Data
        </button>
        <button
          className="btn btn-primary btn-block"
          onClick={handleGenerateIntel}
          disabled={loading}
        >
          {loading ? <span className="spinner-sm" /> : null}
          Generate Intel
        </button>
      </div>

      {/* Error */}
      {error && (
        <div className="sidebar-error">{error}</div>
      )}

      {/* Intel Report */}
      {intelReport && (
        <div className="sidebar-section">
          <div className="intel-toggle" onClick={() => setIntelOpen(!intelOpen)}>
            <span className={`arrow ${intelOpen ? 'open' : ''}`}>▶</span>
            情报报告
          </div>
          <Link to="/intel" className="btn btn-sm btn-file btn-block" style={{ marginTop: 8 }}>
            详情 — 全页阅读
          </Link>
          {intelOpen && (
            <div className="intel-content fade-in">
              {renderIntelContent(intelReport.slice(0, 600) + '\n\n*（展开查看前600字摘要，点击上方「详情」按钮查看完整报告）*')}
            </div>
          )}
        </div>
      )}

      {/* Footer */}
      <div className="sidebar-footer">Investment Lab v1.0.0</div>
    </aside>
  )
}

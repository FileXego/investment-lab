import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useApp, getMarket, marketLabels, marketEmoji } from '../context/AppContext'

export default function HomePage() {
  const { assetList } = useApp()
  const navigate = useNavigate()

  /* ── Group assets by market ─────────────────────────────────────────── */

  const groups = {}
  for (const asset of assetList) {
    const id = asset.id || asset.name || ''
    const market = getMarket(id)
    if (!groups[market]) groups[market] = []
    groups[market].push(asset)
  }

  const marketOrder = ['us', 'hk', 'cn', 'commodity'] // exclude 'other' on homepage
  const totalAssets = assetList.length

  return (
    <div className="home-page">
      {/* Welcome */}
      <div className="home-welcome fade-in">
        <h1>Investment Lab</h1>
        <p className="text-muted">金融数据分析与投资研究平台</p>
      </div>

      {/* Quick stats */}
      <div className="home-stats fade-in stagger-1">
        <div className="stat-card">
          <div className="stat-value">{totalAssets}</div>
          <div className="stat-label">资产总数</div>
        </div>
      </div>

      {/* Market category cards */}
      <div className="home-categories fade-in stagger-2">
        <h2>市场分类</h2>
        <div className="category-grid">
          {marketOrder.map(market => {
            const assets = groups[market] || []
            if (assets.length === 0) return null
            const topAsset = assets[0]
            const topPrice = topAsset?.rows?.[topAsset.rows.length - 1]?.close
            return (
              <div
                key={market}
                className="category-card"
                onClick={() => {
                  const id = assets[0].id || assets[0].name
                  navigate(`/asset/${encodeURIComponent(id)}`)
                }}
              >
                <div className="category-card-header">
                  <span className="category-card-emoji">{marketEmoji[market]}</span>
                  <span className="category-card-name">{marketLabels[market]}</span>
                  <span className="category-card-count">{assets.length} 项</span>
                </div>
                <div className="category-card-preview">
                  {topAsset ? (
                    <>
                      <span className="top-asset-name">{topAsset.name}</span>
                      {topPrice != null && (
                        <span className="top-asset-price">{Number(topPrice).toFixed(2)}</span>
                      )}
                    </>
                  ) : (
                    <span className="text-muted">暂无数据</span>
                  )}
                </div>
              </div>
            )
          })}
        </div>

        {/* Empty state */}
        {assetList.length === 0 && (
          <div className="empty-state" style={{ marginTop: 24 }}>
            <div className="icon">📊</div>
            <h3>暂无资产数据</h3>
            <p>请先采集数据或加载示例数据开始分析。</p>
            <p className="text-sm text-muted" style={{ marginTop: 8 }}>
              支持K线图、技术指标和风险评估
            </p>
          </div>
        )}
      </div>
    </div>
  )
}

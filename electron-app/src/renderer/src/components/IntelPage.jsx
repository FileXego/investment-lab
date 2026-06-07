import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApp } from '../context/AppContext'

/** Parse Markdown inline links and lines into React elements */
function renderMarkdown(md) {
  if (!md) return <p className="text-muted">暂无情报报告。请先生成。</p>
  const lines = md.split('\n')
  const linkRegex = /\[([^\]]+)\]\(([^)]+)\)/g

  const parseLine = (text) => {
    const parts = []
    linkRegex.lastIndex = 0  // reset global regex state
    let last = 0
    let m
    while ((m = linkRegex.exec(text)) !== null) {
      const url = m[2]  // capture before closure
      const label = m[1]
      if (m.index > last) parts.push(text.slice(last, m.index))
      parts.push(
        <a key={m.index} href={url} className="intel-link"
          onClick={(e) => { e.preventDefault(); window.open(url, '_blank', 'noopener,noreferrer') }}>
          {label}
        </a>
      )
      last = linkRegex.lastIndex
    }
    if (last < text.length) parts.push(text.slice(last))
    return parts
  }

  return lines.map((line, i) => {
    const key = `${i}-${line.slice(0, 20)}`
    if (line.startsWith('### ')) return <h3 key={key} className="intel-h3">{parseLine(line.slice(4))}</h3>
    if (line.startsWith('## ')) return <h2 key={key} className="intel-h2">{parseLine(line.slice(3))}</h2>
    if (line.startsWith('# ')) return <h1 key={key} className="intel-h1">{parseLine(line.slice(2))}</h1>
    if (line.startsWith('- ')) return <li key={key} style={{ marginLeft: 20, marginBottom: 4 }}>{parseLine(line.slice(2))}</li>
    if (line.startsWith('| ')) return <div key={key} className="intel-table-row"><code>{parseLine(line)}</code></div>
    if (line.trim() === '') return <br key={key} />
    return <p key={key} style={{ margin: '2px 0' }}>{parseLine(line)}</p>
  })
}

export default function IntelPage() {
  const { intelReport, handleGenerateIntel } = useApp()

  return (
    <div className="intel-page fade-in">
      <div className="intel-header">
        <Link to="/" className="btn btn-outline btn-sm">← 返回首页</Link>
        <h2 style={{ margin: 0, fontSize: 22 }}>投研敏感性训练日报</h2>
        <button className="btn btn-primary btn-sm" onClick={handleGenerateIntel}>
          重新生成
        </button>
      </div>
      <div className="intel-body">
        {renderMarkdown(intelReport)}
      </div>
    </div>
  )
}

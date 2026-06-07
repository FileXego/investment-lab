import React, { useRef, useEffect, useCallback } from 'react'
import { Routes, Route } from 'react-router-dom'
import { AppProvider, useApp } from './context/AppContext'
import Sidebar from './components/Sidebar'
import HomePage from './components/HomePage'
import AssetDetail from './components/AssetDetail'
import IntelPage from './components/IntelPage'
import StatusBar from './components/StatusBar'
import ErrorBoundary from './components/ErrorBoundary'

function LoadingOverlay() {
  const { loading } = useApp()
  if (!loading) return null
  return (
    <div className="loading-overlay fade-in">
      <span className="spinner" />
      <span>处理中...</span>
    </div>
  )
}

function ResizableLayout() {
  const handleRef = useRef(null)
  const containerRef = useRef(null)

  const onMouseDown = useCallback((e) => {
    e.preventDefault()
    const handle = handleRef.current
    const container = containerRef.current
    if (!handle || !container) return
    handle.classList.add('dragging')
    const startX = e.clientX
    const startWidth = container.style.getPropertyValue('--sidebar-width')
      ? parseInt(container.style.getPropertyValue('--sidebar-width'))
      : 280

    const onMouseMove = (ev) => {
      const delta = ev.clientX - startX
      const newWidth = Math.min(500, Math.max(200, startWidth + delta))
      container.style.setProperty('--sidebar-width', `${newWidth}px`)
      try { localStorage.setItem('sidebar-width', String(newWidth)) } catch {}
    }
    const onMouseUp = () => {
      handle.classList.remove('dragging')
      document.removeEventListener('mousemove', onMouseMove)
      document.removeEventListener('mouseup', onMouseUp)
    }
    document.addEventListener('mousemove', onMouseMove)
    document.addEventListener('mouseup', onMouseUp)
  }, [])

  // Restore saved width
  useEffect(() => {
    try {
      const saved = localStorage.getItem('sidebar-width')
      if (saved && containerRef.current) {
        containerRef.current.style.setProperty('--sidebar-width', `${saved}px`)
      }
    } catch {}
  }, [])

  return (
    <div className="app-layout" ref={containerRef}>
      <Sidebar />
      <div className="resize-handle" ref={handleRef} onMouseDown={onMouseDown} />
      <main className="workspace">
        <ErrorBoundary>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/asset/:id" element={<AssetDetail />} />
            <Route path="/intel" element={<IntelPage />} />
          </Routes>
        </ErrorBoundary>
      </main>
      <StatusBar />
      <LoadingOverlay />
    </div>
  )
}

export default function App() {
  return (
    <AppProvider>
      <ResizableLayout />
    </AppProvider>
  )
}

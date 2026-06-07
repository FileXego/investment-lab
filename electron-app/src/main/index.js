const { app, BrowserWindow, Menu, Tray, ipcMain, dialog, nativeImage, shell } = require('electron')
const { join } = require('path')
const { spawn } = require('child_process')
const { readFileSync, existsSync, mkdirSync, appendFileSync } = require('fs')
const { autoUpdater } = require('electron-updater')

// ── Single instance lock ──────────────────────────────────────────────────────

const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore()
      mainWindow.show()
      mainWindow.focus()
    }
  })
}

// ── State ────────────────────────────────────────────────────────────────────

let mainWindow = null
let tray = null
const isDev = !app.isPackaged
const ROOT = join(__dirname, '..', '..')
const PROJECT_ROOT = join(ROOT, '..')   // D:\investment
const LOG_DIR = join(PROJECT_ROOT, 'logs')

function appendAppLog(file, message) {
  try {
    mkdirSync(LOG_DIR, { recursive: true })
    appendFileSync(join(LOG_DIR, file), `[${new Date().toISOString()}] ${message}\n`, 'utf-8')
  } catch {
    // Logging must never block the desktop app from opening.
  }
}

// ── Database (inlined — better-sqlite3, read-only) ───────────────────────────

let _db = null
function getDB() {
  if (!_db) {
    const Database = require('better-sqlite3')
    const dbPath = join(PROJECT_ROOT, 'data', 'investment.db')
    _db = new Database(dbPath, { readonly: true })
  }
  return _db
}
function closeDB() { if (_db) { _db.close(); _db = null } }

// ── Python Bridge ────────────────────────────────────────────────────────────

function runPython(script, args = []) {
  // Script paths starting with 'python-bridge/' are inside electron-app
  // All others (market_data/, automation/) are in the parent project
  const baseDir = script.startsWith('python-bridge') ? ROOT : PROJECT_ROOT
  const path = require('path')
  const scriptPath = path.resolve(baseDir, script)

  // Path traversal guard: resolved path must stay within project
  const rootToCheck = script.startsWith('python-bridge') ? ROOT : PROJECT_ROOT
  if (!scriptPath.startsWith(path.resolve(rootToCheck))) {
    throw new Error(`Path traversal blocked: ${script}`)
  }

  const candidates = process.env.INVESTMENT_PYTHON
    ? [{ command: process.env.INVESTMENT_PYTHON, prefixArgs: [], fixed: true }]
    : [
        { command: 'python', prefixArgs: [], fixed: false },
        { command: 'py', prefixArgs: ['-3'], fixed: false },
        { command: 'python3', prefixArgs: [], fixed: false },
      ]

  return new Promise((resolve, reject) => {
    let attempt = 0
    let lastError = null

    const runAttempt = () => {
      const candidate = candidates[attempt]
      if (!candidate) {
        reject(lastError || new Error('No Python interpreter found'))
        return
      }

      const commandArgs = [...candidate.prefixArgs, scriptPath, ...args]
      const py = spawn(candidate.command, commandArgs, {
        cwd: baseDir,
        env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
      })

      let settled = false
      const timer = setTimeout(() => {
        settled = true
        py.kill()
        lastError = new Error(`Python timeout (180s): ${candidate.command}`)
        reject(lastError)
      }, 180_000)

      let stdout = ''
      let stderr = ''
      py.stdout.on('data', (d) => (stdout += d.toString()))
      py.stderr.on('data', (d) => (stderr += d.toString()))

      py.on('close', (code) => {
        if (settled) return
        settled = true
        clearTimeout(timer)
        if (code === 0) {
          resolve({ stdout, stderr })
          return
        }
        lastError = new Error(`Python script exited with code ${code} via ${candidate.command}: ${stderr.slice(0, 500)}`)
        if (!candidate.fixed && attempt < candidates.length - 1) {
          attempt += 1
          runAttempt()
          return
        }
        console.error('Python stderr:', stderr.slice(0, 500))
        reject(lastError)
      })

      py.on('error', (err) => {
        if (settled) return
        settled = true
        clearTimeout(timer)
        lastError = err
        if (!candidate.fixed && attempt < candidates.length - 1) {
          attempt += 1
          runAttempt()
          return
        }
        reject(err)
      })
    }

    runAttempt()
  })
}

function readMarketData() {
  const dataDir = join(PROJECT_ROOT, 'market_data', 'data', 'latest')
  if (!existsSync(dataDir)) return []

  const { readdirSync, readFileSync } = require('fs')
  return readdirSync(dataDir)
    .filter((f) => f.endsWith('.csv') && f !== 'training_watchlist_latest.csv')
    .map((f) => {
      const raw = readFileSync(join(dataDir, f), 'utf-8')
      const lines = raw.trim().split('\n')
      if (lines.length < 2) return null
      const headers = lines[0].split(',').map((h) => h.trim().toLowerCase())
      const rows = lines.slice(1).map((line) => {
        const cells = line.split(',')
        const row = {}
        headers.forEach((h, i) => {
          const val = (cells[i] || '').trim()
          row[h] = isNaN(+val) || val === '' ? val : +val
        })
        return row
      })
      return { id: f.replace('.csv', ''), name: f.replace('.csv', ''), rows }
    })
    .filter(Boolean)
}

function readIntelReport() {
  const reportDir = join(PROJECT_ROOT, 'automation', 'reports')
  if (!existsSync(reportDir)) return null
  const { readdirSync, readFileSync } = require('fs')
  const files = readdirSync(reportDir).filter((f) => f.endsWith('.md'))
  if (!files.length) return null
  const latest = files.sort().pop()
  return readFileSync(join(reportDir, latest), 'utf-8')
}

function parseJsonField(value, fallback = []) {
  if (Array.isArray(value)) return value
  if (!value) return fallback
  try {
    const parsed = JSON.parse(value)
    return Array.isArray(parsed) ? parsed : fallback
  } catch {
    return fallback
  }
}

function safeDateValue(value) {
  return typeof value === 'string' ? value : ''
}

function assetRegion(assetId) {
  if (!assetId) return 'GLOBAL'
  if (assetId.startsWith('cn_')) return 'CN'
  if (assetId.startsWith('hk_')) return 'HK'
  if (assetId.startsWith('us_') || assetId.startsWith('nasdaq_') || assetId.startsWith('sp500_')) return 'US'
  if (assetId.startsWith('gold_')) return 'COMMODITY'
  return 'GLOBAL'
}

function normalizeEvent(row, impacts = []) {
  return {
    id: row.id,
    eventDate: row.event_date,
    eventTime: row.event_time,
    title: row.title,
    summary: row.summary,
    category: row.category,
    region: row.region,
    scope: row.scope,
    sourceId: row.source_id,
    sourceName: row.source_name,
    authority: row.authority,
    sourceUrl: row.source_url,
    tier: row.tier,
    reliabilityScore: row.reliability_score,
    reliabilityLabel: row.reliability_label,
    riskLevel: row.risk_level,
    riskTags: parseJsonField(row.risk_tags),
    assetIds: parseJsonField(row.asset_ids),
    sectors: parseJsonField(row.sectors),
    expectedChannels: parseJsonField(row.expected_channels),
    questions: parseJsonField(row.questions),
    labels: parseJsonField(row.labels),
    impacts,
  }
}

function isEventRelevant(event, assetId) {
  if (!assetId) return true
  if (event.assetIds.includes(assetId)) return true
  if (event.scope === 'global') return true

  const region = assetRegion(assetId)
  if (event.region === 'GLOBAL') return true
  if (region === 'CN' && event.region === 'CN') return true
  if (region === 'HK' && (event.region === 'HK' || event.region === 'CN')) return true
  if (region === 'US' && event.region === 'US') return true
  if (region === 'COMMODITY' && (event.region === 'GLOBAL' || event.region === 'US')) return true
  return false
}

function readEvents(assetId, start, end) {
  try {
    const db = getDB()
    let sql = 'SELECT * FROM events WHERE 1 = 1'
    const params = []
    if (start) { sql += ' AND event_date >= ?'; params.push(start) }
    if (end) { sql += ' AND event_date <= ?'; params.push(end) }
    sql += ' ORDER BY event_date DESC, reliability_score DESC LIMIT 500'

    const rows = db.prepare(sql).all(...params)
    const impactRows = assetId
      ? db.prepare('SELECT * FROM event_impacts WHERE asset_id = ?').all(assetId)
      : []
    const impactsByEvent = new Map()
    for (const impact of impactRows) {
      const list = impactsByEvent.get(impact.event_id) || []
      list.push({
        windowDays: impact.window_days,
        eventDate: impact.event_date,
        assetClose: impact.asset_close,
        futureDate: impact.future_date,
        futureClose: impact.future_close,
        assetReturn: impact.asset_return,
        benchmarkId: impact.benchmark_id,
        benchmarkReturn: impact.benchmark_return,
        abnormalReturn: impact.abnormal_return,
      })
      impactsByEvent.set(impact.event_id, list)
    }

    return rows
      .map((row) => normalizeEvent(row, impactsByEvent.get(row.id) || []))
      .filter((event) => isEventRelevant(event, assetId))
      .sort((a, b) => safeDateValue(a.eventDate).localeCompare(safeDateValue(b.eventDate)))
  } catch (err) {
    console.warn('Failed to read events:', err.message)
    return []
  }
}

// ── Window ───────────────────────────────────────────────────────────────────

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    title: 'Investment Lab',
    backgroundColor: '#faf7f2',
    show: false,
    webPreferences: {
      preload: join(__dirname, '..', 'preload', 'index.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  mainWindow.once('ready-to-show', () => mainWindow.show())
  mainWindow.webContents.on('did-finish-load', () => {
    appendAppLog('electron-renderer.log', `loaded ${mainWindow.webContents.getURL()}`)
  })
  mainWindow.webContents.on('did-fail-load', (_event, code, description, validatedURL) => {
    appendAppLog('electron-renderer.log', `did-fail-load code=${code} url=${validatedURL} description=${description}`)
  })
  mainWindow.webContents.on('render-process-gone', (_event, details) => {
    appendAppLog('electron-renderer.log', `render-process-gone reason=${details.reason} exitCode=${details.exitCode}`)
  })
  mainWindow.webContents.on('console-message', (_event, level, message, line, sourceId) => {
    if (level >= 2) {
      appendAppLog('electron-renderer.log', `console level=${level} ${sourceId}:${line} ${message}`)
    }
  })

  // Enable right-click context menu (copy/paste/select-all) for text fields
  const { Menu: ContextMenu } = require('electron')
  mainWindow.webContents.on('context-menu', (_e, params) => {
    const template = []
    if (params.selectionText) {
      template.push({ role: 'copy', label: '复制' })
      template.push({ role: 'cut', label: '剪切' })
    }
    if (params.editFlags.canPaste) {
      template.push({ role: 'paste', label: '粘贴' })
    }
    template.push({ role: 'selectAll', label: '全选' })
    if (template.length > 0) {
      ContextMenu.buildFromTemplate(template).popup()
    }
  })

  const rendererUrl = process.env.ELECTRON_RENDERER_URL
  if (rendererUrl) {
    mainWindow.loadURL(rendererUrl)
    mainWindow.webContents.openDevTools()
  } else {
    mainWindow.loadFile(join(__dirname, '..', 'renderer', 'index.html'))
  }

  mainWindow.on('close', (e) => {
    if (tray) {
      e.preventDefault()
      mainWindow.hide()
    }
  })
}

// ── Tray ─────────────────────────────────────────────────────────────────────

function createTray() {
  // Use the app icon for tray
  const iconPath = join(isDev ? ROOT : __dirname, 'resources', 'icon.ico')
  let trayIcon
  try {
    trayIcon = nativeImage.createFromPath(iconPath)
  } catch {
    trayIcon = nativeImage.createEmpty()
  }
  tray = new Tray(trayIcon)
  tray.setToolTip('Investment Lab')

  const contextMenu = Menu.buildFromTemplate([
    { label: 'Show', click: () => mainWindow.show() },
    { type: 'separator' },
    {
      label: 'Collect Market Data',
      click: () => {
        runPython('market_data/collect_market_data.py')
          .then(() => mainWindow.webContents.send('data:refresh'))
          .catch((err) => dialog.showErrorBox('Collection failed', err.message))
      },
    },
    {
      label: 'Generate Intel Report',
      click: () => {
        runPython('automation/investment_intel.py')
          .then(() => mainWindow.webContents.send('intel:refresh'))
          .catch((err) => dialog.showErrorBox('Intel failed', err.message))
      },
    },
    {
      label: 'Collect Events',
      click: () => {
        runPython('automation/collect_events.py')
          .then(() => mainWindow.webContents.send('events:refresh'))
          .catch((err) => dialog.showErrorBox('Events failed', err.message))
      },
    },
    { type: 'separator' },
    { label: 'Quit', click: () => { if (tray) { tray.destroy(); tray = null } app.quit() } },
  ])
  tray.setContextMenu(contextMenu)
  tray.on('double-click', () => mainWindow.show())
}

// ── Menu ─────────────────────────────────────────────────────────────────────

function createMenu() {
  const template = [
    {
      label: 'File',
      submenu: [
        {
          label: 'Open File...',
          accelerator: 'CmdOrCtrl+O',
          click: async () => {
            const { canceled, filePaths } = await dialog.showOpenDialog({
              filters: [
                { name: '表格文件 (CSV, TSV, JSON, XLSX)', extensions: ['csv', 'tsv', 'txt', 'json', 'xlsx'] },
                { name: 'CSV', extensions: ['csv'] },
                { name: 'TSV / TXT', extensions: ['tsv', 'txt'] },
                { name: 'JSON', extensions: ['json'] },
                { name: 'Excel', extensions: ['xlsx'] },
              ],
              properties: ['openFile'],
            })
            if (!canceled && filePaths[0]) {
              mainWindow.webContents.send('file:open', filePaths[0])
            }
          },
        },
        { type: 'separator' },
        { label: 'Quit', click: () => { mainWindow.destroy(); if (tray) { tray.destroy(); tray = null } app.quit() } },
      ],
    },
    {
      label: 'Data',
      submenu: [
        {
          label: 'Collect Market Data',
          click: () => {
            runPython('market_data/collect_market_data.py')
              .then(() => mainWindow.webContents.send('data:refresh'))
              .catch((err) => dialog.showErrorBox('Collection failed', err.message))
          },
        },
        {
          label: 'Generate Intel Report',
          click: () => {
            runPython('automation/investment_intel.py')
              .then(() => mainWindow.webContents.send('intel:refresh'))
              .catch((err) => dialog.showErrorBox('Intel failed', err.message))
          },
        },
        {
          label: 'Collect Events',
          click: () => {
            runPython('automation/collect_events.py')
              .then(() => mainWindow.webContents.send('events:refresh'))
              .catch((err) => dialog.showErrorBox('Events failed', err.message))
          },
        },
      ],
    },
    {
      label: 'View',
      submenu: [
        { role: 'reload' },
        { role: 'toggleDevTools' },
        { type: 'separator' },
        { role: 'resetZoom' },
        { role: 'zoomIn' },
        { role: 'zoomOut' },
        { type: 'separator' },
        { role: 'togglefullscreen' },
      ],
    },
  ]
  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

// ── IPC Handlers ─────────────────────────────────────────────────────────────

function setupIPC() {
  ipcMain.handle('market:list', () => readMarketData())
  ipcMain.handle('intel:report', () => readIntelReport())
  ipcMain.handle('events:list', (_e, assetId, start, end) => readEvents(assetId, start, end))
  ipcMain.handle('python:run', async (_e, script, args) => {
    return runPython(script, args)
  })
  ipcMain.handle('app:version', () => app.getVersion())
  ipcMain.handle('dialog:openFile', async () => {
    const { canceled, filePaths } = await dialog.showOpenDialog({
      filters: [
        { name: '表格文件 (CSV, TSV, JSON, XLSX)', extensions: ['csv', 'tsv', 'txt', 'json', 'xlsx'] },
        { name: 'CSV', extensions: ['csv'] },
        { name: 'TSV / TXT', extensions: ['tsv', 'txt'] },
        { name: 'JSON', extensions: ['json'] },
        { name: 'Excel', extensions: ['xlsx'] },
      ],
      properties: ['openFile'],
    })
    return canceled ? null : filePaths[0]
  })
  // Legacy alias
  ipcMain.handle('dialog:openCsv', async () => {
    const { canceled, filePaths } = await dialog.showOpenDialog({
      filters: [
        { name: '表格文件 (CSV, TSV, JSON, XLSX)', extensions: ['csv', 'tsv', 'txt', 'json', 'xlsx'] },
      ],
      properties: ['openFile'],
    })
    return canceled ? null : filePaths[0]
  })
  ipcMain.handle('file:readText', async (_e, filePath) => {
    const { readFileSync, existsSync } = require('fs')
    if (!existsSync(filePath)) throw new Error(`File not found: ${filePath}`)
    return readFileSync(filePath, 'utf-8')
  })
  ipcMain.handle('convert:xlsx', async (_e, filePath) => {
    const result = await runPython('python-bridge/convert_xlsx.py', [filePath])
    if (!result.stdout || !result.stdout.trim()) throw new Error('XLSX conversion returned empty')
    const data = JSON.parse(result.stdout.trim())
    if (data.error) throw new Error(data.error)
    return data
  })

  // ── Database queries (inlined) ─────────────────────────────────
  ipcMain.handle('db:assets', () => {
    return getDB().prepare('SELECT * FROM assets ORDER BY id').all()
  })
  ipcMain.handle('db:prices', (_e, assetId, start, end) => {
    let sql = 'SELECT * FROM prices WHERE asset_id = ?'
    const params = [assetId]
    if (start) { sql += ' AND date >= ?'; params.push(start) }
    if (end) { sql += ' AND date <= ?'; params.push(end) }
    sql += ' ORDER BY date ASC'
    return getDB().prepare(sql).all(...params)
  })
  ipcMain.handle('db:metrics', (_e, assetId) => {
    const rows = getDB()
      .prepare('SELECT date, data FROM metrics WHERE asset_id = ? ORDER BY date ASC')
      .all(assetId)
    return rows.map((row) => {
      try { return { date: row.date, ...JSON.parse(row.data) } }
      catch { return { date: row.date } }
    })
  })
  ipcMain.handle('db:collection-status', () => {
    const row = getDB()
      .prepare('SELECT * FROM collection_log ORDER BY run_at DESC LIMIT 1')
      .get()
    if (!row) return null
    return {
      runAt: row.run_at,
      assetCount: row.asset_count,
      rowCount: row.row_count,
      issues: JSON.parse(row.issues || '[]'),
      durationMs: row.duration_ms,
    }
  })
  ipcMain.handle('db:stats', () => {
    const db = getDB()
    return {
      assetCount: db.prepare('SELECT COUNT(*) as n FROM assets').get().n,
      priceCount: db.prepare('SELECT COUNT(*) as n FROM prices').get().n,
    }
  })
  ipcMain.handle('sample:load', () => {
    const samplePath = join(ROOT, 'src', 'renderer', 'public', 'sample.csv')
    return existsSync(samplePath) ? readFileSync(samplePath, 'utf-8') : ''
  })
  ipcMain.handle('predict:run', async (_e, assetId, benchmarkId) => {
    const result = await runPython('python-bridge/predict.py', ['compute', assetId, benchmarkId || ''])
    return JSON.parse(result.stdout)
  })
}

// ── Auto Update ──────────────────────────────────────────────────────────────

function setupAutoUpdate() {
  if (isDev) return
  autoUpdater.checkForUpdatesAndNotify()
  setInterval(() => autoUpdater.checkForUpdatesAndNotify(), 4 * 60 * 60 * 1000)
}

// ── App Lifecycle ────────────────────────────────────────────────────────────

if (gotLock) {
  app.whenReady().then(() => {
    createMenu()
    setupIPC()
    createWindow()
    createTray()
    setupAutoUpdate()

    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow()
      else mainWindow.show()
    })
  })

  app.on('window-all-closed', () => {
    closeDB()
    if (tray) { tray.destroy(); tray = null }
    app.quit()
  })
}

const { contextBridge, ipcRenderer } = require('electron')

/**
 * Helper: creates an IPC listener that returns an unsubscribe function.
 * ipcRenderer.on() returns `this`, not a function, so we wrap it.
 */
function listen(channel, cb) {
  ipcRenderer.on(channel, cb)
  return () => ipcRenderer.removeListener(channel, cb)
}

contextBridge.exposeInMainWorld('investmentAPI', {
  // Market data
  listMarketData: () => ipcRenderer.invoke('market:list'),
  onRefreshData: (cb) => listen('data:refresh', cb),

  // Intel report
  getIntelReport: () => ipcRenderer.invoke('intel:report'),
  onRefreshIntel: (cb) => listen('intel:refresh', cb),

  // Structured market events
  listEvents: (assetId, start, end) => ipcRenderer.invoke('events:list', assetId, start, end),
  onRefreshEvents: (cb) => listen('events:refresh', cb),

  // Python bridge
  runPython: (script, args) => ipcRenderer.invoke('python:run', script, args),

  // App info
  getVersion: () => ipcRenderer.invoke('app:version'),

  // File dialog (multi-format)
  openFileDialog: () => ipcRenderer.invoke('dialog:openFile'),
  // Legacy alias
  openCsvDialog: () => ipcRenderer.invoke('dialog:openFile'),

  // Read text file contents (for CSV/TSV/JSON)
  readTextFile: (filePath) => ipcRenderer.invoke('file:readText', filePath),

  // Convert XLSX via Python bridge
  convertXlsx: (filePath) => ipcRenderer.invoke('convert:xlsx', filePath),

  // Listen for file open from menu
  onFileOpen: (cb) => listen('file:open', (_e, path) => cb(path)),

  // Database queries
  dbAssets: () => ipcRenderer.invoke('db:assets'),
  dbPrices: (assetId, start, end) => ipcRenderer.invoke('db:prices', assetId, start, end),
  dbMetrics: (assetId) => ipcRenderer.invoke('db:metrics', assetId),
  dbCollectionStatus: () => ipcRenderer.invoke('db:collection-status'),
  dbStats: () => ipcRenderer.invoke('db:stats'),
  loadSampleCsv: () => ipcRenderer.invoke('sample:load'),
  runPrediction: (assetId, benchmarkId) => ipcRenderer.invoke('predict:run', assetId, benchmarkId),
})

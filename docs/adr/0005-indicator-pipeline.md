# ADR-0005: Indicator Calculation Pipeline

**Date**: 2026-06-05
**Status**: Accepted
**Deciders**: User + AI Orchestrator

## Context

Investment Lab computes technical indicators (SMA, EMA, RSI, MACD, Bollinger Bands, ATR,
Sharpe ratio, drawdown) for ~200 assets. These indicators drive the chart overlays
and inform the user's hypothesis evaluation.

Two compute environments exist:
1. **Python** (data collection + analysis): full numpy/scipy/ta-lib stack
2. **JavaScript** (browser/Electron renderer): lightweight, no native deps

## Decision

**Python is the primary compute engine. JavaScript is the offline fallback.**

### Pipeline

```
CSV/Yahoo/EastMoney
       │
       ▼
┌─────────────────┐
│  Python Bridge   │  ← bridge.py compute(path)
│  (full stack)    │     pandas, scipy, statsmodels
└────────┬────────┘
         │ JSON
         ▼
┌─────────────────┐
│  SQLite metrics  │  ← precomputed, cached
│  (persistent)    │     one row per asset+date
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  React Renderer  │  ← reads metrics table
│  (Lightweight    │     or uses useAnalysis.js fallback
│   Charts)        │
└─────────────────┘
```

### Primary Path (Python → SQLite → React)
1. `bridge.py compute` calculates all indicators for a CSV
2. Results written to `metrics` table (JSON column)
3. Electron main process reads metrics via better-sqlite3
4. React renders charts from precomputed data

### Fallback Path (JavaScript only)
1. `useAnalysis.js` hook implements SMA, RSI, MACD, BB, ATR, drawdown
2. Used when: running in plain browser (dev mode without Electron), or SQLite unavailable
3. Computes on-the-fly in the renderer thread (acceptable for single-asset view)

### Why Not JS-Only or Python-Only?

| Approach | Pros | Cons |
|----------|------|------|
| JS only | No Python dependency, faster startup | Limited statistical capabilities, no pandas |
| Python only | Full analytics stack, accurate | Requires Python runtime, slower IPC |
| **Hybrid (chosen)** | Best of both, graceful degradation | Two implementations to maintain |

## Alternatives Considered

| Alternative | Rejected Because |
|-------------|-----------------|
| Remove JS calculation entirely | App can't run in browser dev mode for quick UI iteration |
| Remove Python calculation | Can't leverage pandas/scipy for batch analysis (200 assets) |
| Real-time JS calculation always | 200 assets × 500 data points = 100K operations on renderer thread. Too slow. |
| Precompute everything in Python and store as static files | No query flexibility. Can't filter by date range or indicator threshold |

## Consequences

- **Positive**: Python handles heavy lifting (batch, accurate). JS handles real-time interaction
  (single asset, instant). Metrics cache avoids recomputation. Browser dev mode still works.
- **Negative**: Two codebases for indicator logic — changes must be synced.
  Risk of subtle numerical differences between Python and JS implementations.
- **Mitigation**: JS fallback uses identical formulas to Python bridge.
  Test suite validates both produce same results (±0.01 tolerance).

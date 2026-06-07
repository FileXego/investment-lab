# ADR-0004: Error Handling and Observability

**Date**: 2026-06-05
**Status**: Accepted
**Deciders**: User + AI Orchestrator

## Context

Investment Lab depends on external data sources (Yahoo Finance, EastMoney, government RSS feeds)
that can fail for many reasons: network timeout, rate limiting, API changes, data format drift.

When failures occur, the system must:
1. Not crash or show a blank screen
2. Tell the user what failed and when
3. Allow the operator to diagnose root cause within 5 minutes
4. Degrade gracefully — core features remain usable with stale data

## Decision

### Python-Side Logging

All Python scripts (collectors, intel, bridge) write structured logs to:
```
D:\investment\data\logs\
├── market_data.log      # collection runs
├── automation.log       # intel report generation  
└── bridge.log           # bridge.py compute requests
```

Log format (one JSON line per event):
```json
{
  "timestamp": "2026-06-05T14:30:00",
  "level": "INFO",
  "module": "collect_market_data",
  "event": "asset_fetch",
  "asset_id": "us_nvda",
  "status": "success",
  "rows": 607,
  "duration_ms": 1240,
  "source": "Yahoo Chart"
}
```

Error log:
```json
{
  "timestamp": "2026-06-05T14:30:00",
  "level": "ERROR",
  "module": "collect_market_data",
  "event": "asset_fetch_failed",
  "asset_id": "cn_smic",
  "error_type": "TimeoutError",
  "error_message": "Connection to EastMoney timed out after 20s",
  "retry_count": 3
}
```

### UI Status Bar

The Electron app displays a persistent status bar at the bottom:

```
┌─────────────────────────────────────────────────┐
│  ◆ 数据更新时间: 2026-06-05 14:21  ·  13/13 标的正常  │
│    上次错误: cn_smic 采集失败 (06-04) → 已使用回退数据    │
└─────────────────────────────────────────────────┘
```

When an error occurs:
- Status bar turns amber with the error summary
- User can click to see full error details
- Stale data continues to display with a "可能不是最新" badge

### Electron Main Process Error Handling

- `runPython()` rejects with structured error: `{exitCode, stderr}`
- IPC `invoke` failures are caught in React with try/catch
- Uncaught errors in main process are logged to a crash log
- Auto-update failures are silent (logged, not shown to user)

### Error Classification

| Category | User Sees | Operator Sees |
|----------|-----------|---------------|
| Network timeout | "数据源超时，正在使用上次数据" | Log with endpoint + duration |
| Data format change | "数据格式异常" | Log with expected vs actual format |
| Python script crash | "采集模块异常，代码: X" | Full stderr in log |
| Disk full | "存储空间不足" | Available disk space in log |
| Permission denied | "文件访问被拒绝" | Target path in log |

## Alternatives Considered

| Alternative | Rejected Because |
|-------------|-----------------|
| Silent failure (catch + ignore) | User doesn't know data is stale |
| Full stack trace in UI | Overwhelming for non-technical users |
| External monitoring (Sentry, etc.) | Overkill for a local desktop app. Adds network dependency |
| Python exception propagation to UI | Couples Python internals to UI presentation |

## Consequences

- **Positive**: 5-minute diagnosis target. User never sees a blank screen.
  Graceful degradation with stale data.
- **Negative**: Log files grow over time — need a rotation/cleanup mechanism later.
- **Risk**: If the logging itself fails (disk full), the system should still function.
  Logging errors must never crash the main process.

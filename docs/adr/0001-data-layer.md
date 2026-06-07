# ADR-0001: SQLite as the Data Layer

**Date**: 2026-06-05
**Status**: Accepted
**Deciders**: User + AI Orchestrator

## Context

Investment Lab needs persistent storage for:
- Market price data (~200 assets, daily OHLCV, 5-year history)
- Indicator calculations (SMA, RSI, MACD, Bollinger, ATR)
- Asset metadata (symbol, name, exchange, currency, training_reason)
- Research hypotheses, evidence, and review logs (future phase)

Currently data is stored as CSV files (`market_data/data/latest/*.csv`).
Each run overwrites the file. No quality metadata. No query capability.

## Decision

Use **SQLite** as the primary data store, with CSV dual-write for backward compatibility.

### Schema

**assets** — asset metadata
| Column | Type | Notes |
|--------|------|-------|
| id | TEXT PK | e.g. `us_nvda` |
| symbol | TEXT | e.g. `NVDA` |
| name | TEXT | e.g. `NVIDIA` |
| asset_class | TEXT | e.g. `us_ai_chip_stock` |
| currency | TEXT | `USD`, `CNY`, `HKD` |
| exchange | TEXT | `NASDAQ`, `SSE`, `HKEX` |
| training_reason | TEXT | why this asset is in the training set |
| created_at | TEXT | ISO datetime |

**prices** — daily OHLCV with quality markers
| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | autoincrement |
| asset_id | TEXT FK | → assets.id |
| date | TEXT | `YYYY-MM-DD` |
| open | REAL | |
| high | REAL | |
| low | REAL | |
| close | REAL | |
| volume | REAL | |
| adj_close | REAL | adjusted close (if available) |
| source | TEXT | `Yahoo Chart` / `EastMoney Kline` |
| fetched_at | TEXT | ISO datetime of collection |
| is_adjusted | INTEGER | 0=raw, 1=adjusted |
| quality_flag | TEXT | `normal` / `suspect` / `missing` / `estimated` |
| UNIQUE(asset_id, date) | | |

**metrics** — precomputed indicators (JSON blob)
| Column | Type | Notes |
|--------|------|-------|
| asset_id | TEXT PK (part) | |
| date | TEXT PK (part) | |
| computed_at | TEXT | when the metrics were calculated |
| data | TEXT | JSON: `{sma20, sma60, rsi14, macd, bb, atr, drawdown, sharpe, ...}` |

### Dual Write
- Python collector writes to **both** SQLite and CSV
- CSV output preserved for `analysis_lab` (legacy HTML tool)
- Electron reads from SQLite as primary source

### Migration
One-time migration script (`data/migrate.py`) imports all existing CSV data into SQLite.
Migration is idempotent — safe to re-run.

### DB Location
`D:\investment\data\investment.db` — single file, no server, no auth needed.

## Alternatives Considered

| Alternative | Rejected Because |
|-------------|-----------------|
| CSV only (status quo) | No query, no quality flags, full overwrite on each run |
| PostgreSQL | Requires server, overkill for local desktop app |
| JSON files | No indexing, no relational queries |
| SQLite without CSV dual-write | Breaks legacy analysis_lab tool |

## Consequences

- **Positive**: Queryable data (e.g., "show all dates where volume > 2x average").
  Quality flags enable data anomaly detection. Metrics caching avoids recomputation.
- **Negative**: Added complexity — dual write means two code paths to maintain.
  SQLite file must be excluded from git.
- **Risk**: If SQLite file gets corrupted, CSV fallback provides recovery.

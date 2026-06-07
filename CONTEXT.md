# Investment Lab — Domain Context

## Overview
Investment Lab is a **research hypothesis management tool** for personal investors.
Its core value: help you remember *why* you follow a stock, track supporting/opposing evidence,
and remind you when to re-validate your judgments.

It is **not** a trading platform. It does not execute orders or give buy/sell advice.

## Glossary

### Asset
A tracked financial instrument. Could be a stock (AAPL), ETF (SPY), futures contract (GC=F),
or cryptocurrency. Identified by `symbol` and exchange.

### Hypothesis
A testable claim about an asset's future performance or valuation. Structured as:
- **Rationale** (为什么关注) — the trigger that made you look
- **Core Claim** (核心假设) — the falsifiable statement
- **Supporting Evidence** — facts that align with the claim
- **Opposing Evidence** — facts that contradict the claim
- **Risks** — what could invalidate the claim
- **Review Date** — when to re-evaluate

Hypothesis states: `pending` → `confirmed` | `falsified` | `suspended`

### Fact
Objective, verifiable data. Always tagged with **source** and **fetched_at**.
Examples: closing price ¥128.86, P/E ratio 35.2, Q2 net profit ¥4.2B.

### Analysis
Computed from facts. Always tagged with the **method** used.
Examples: SMA(20) = 125.34, RSI(14) = 51.2, drawdown = -12.3%.

### Judgment
User-authored. Subjective. Tagged with **author** (= user) and **created_at**.
Examples: "I believe profit growth is sustainable", "The market has already priced this in".

### Evidence
A specific fact or observation that supports or opposes a hypothesis.
Can link to external sources (regulatory filing, earnings report, news article).

### Review
The act of re-evaluating a hypothesis against new evidence.
Triggered by: scheduled review date, significant price move, new disclosure, or user initiative.

### Quality Flag
Per-row data quality indicator: `normal`, `suspect` (unusual values), `missing` (gap filled),
`estimated` (derived, not observed).

### Data Source
Where raw data originates. Tiered by authority:
- **T1**: Official/regulatory (exchange, central bank, SEC/CSRC filings)
- **T2**: Authoritative third-party (Yahoo Finance, Bloomberg)
- **T3**: Media/reports (needs cross-verification)
- **T4**: Unverified (social media, forums — never used as sole basis)

## Design Principles

1. **Facts ≠ Analysis ≠ Judgment** — visually and structurally separated
2. **No buy/sell advice** — system outputs data, changes, and open questions only
3. **Source everything** — every data point has provenance
4. **Hypothesis-first** — charts serve the hypothesis, not the reverse
5. **Low input cost** — templates, shortcuts, pre-filled structures
6. **Maintainable** — change a data source without rewriting the app

## Module Boundaries

```
investment/
├── market_data/     → data collection only (Python, stdout)
├── automation/      → intel reports only (Python, stdout)
├── electron-app/    → UI + orchestration (Electron + React)
│   ├── python-bridge/ → Python ↔ JS data bridge
│   └── src/renderer/  → React UI
├── share/           → shared Python utilities
├── data/            → SQLite DB + logs
└── docs/            → ADRs + this context
```

## Decision Log

See `docs/adr/` for architectural decisions:
- [ADR-0001](docs/adr/0001-data-layer.md) — SQLite as the data layer
- [ADR-0002](docs/adr/0002-hypothesis-model.md) — Research hypothesis model
- [ADR-0003](docs/adr/0003-ui-architecture.md) — UI layout and information hierarchy
- [ADR-0004](docs/adr/0004-error-handling.md) — Error handling and observability
- [ADR-0005](docs/adr/0005-indicator-pipeline.md) — Indicator calculation pipeline

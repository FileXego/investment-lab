# ADR-0003: UI Architecture — Layout and Information Hierarchy

**Date**: 2026-06-05
**Status**: Accepted
**Deciders**: User + AI Orchestrator

## Context

Investment Lab serves two purposes:
1. Technical market analysis (charts, indicators)
2. Research hypothesis management (notes, evidence, review tracking)

Both must coexist without one overwhelming the other. The UI must make the user's
own judgments the focal point, with market data serving as supporting context.

## Decision

### Page Structure

**Homepage** — Task-oriented review panel
```
┌─────────────────────────────────────────────┐
│  Investment Lab                              │
│  ──────────────────────────────────────────  │
│  今日待办 (Today's Tasks)                     │
│  ├─ AAPL: 距离上次研究已 15 天，建议复盘        │
│  ├─ TSLA: 近5日下跌 12%，是否影响原判断？       │
│  └─ 宁德时代: "毛利率改善"假设等待下一期季报      │
│                                              │
│  自选股概览                                    │
│  ┌──────┬──────┬──────┬──────┐               │
│  │ NVDA │ AAPL │ TSLA │  ... │               │
│  └──────┴──────┴──────┴──────┘               │
│                                              │
│  未完成笔记 (3)                                │
└─────────────────────────────────────────────┘
```

**Asset Detail** — 60/40 split
```
┌────────────────────────────┬─────────────────┐
│  价格与均线                   │  研究假设          │
│  ┌────────────────────────┐ │  ────────────── │
│  │  [Candlestick Chart]    │ │  假设 1: ...    │
│  │                        │ │    状态: 待验证   │
│  │                        │ │    复盘: 06-15   │
│  └────────────────────────┘ │  ────────────── │
│  指标卡片                     │  假设 2: ...    │
│  [回报][回撤][波动][RSI]      │    状态: 已成立   │
│  回撤图  成交量图              │  ────────────── │
│                             │  [+ 新建假设]    │
└────────────────────────────┴─────────────────┘
```

### Color Tag System (Fact / Analysis / Judgment)

| Type | Tag Color | Label | Example |
|------|-----------|-------|---------|
| Fact | Gray `#8899aa` | `数据` | "收盘价 ¥128.86 · Yahoo Chart · 06-05 14:21" |
| Analysis | Amber `#c4952e` | `指标` | "SMA(20) = 125.34 · RSI(14) = 51.2" |
| Judgment | Sage `#7b8c7b` | `判断` | "我认为利润增长可持续 · 创建于 05-20" |

### Sidebar (280px, dark wood `#1a0e08`)
- Asset list (scrollable)
- Data collection / Intel generation actions
- Collapsible intel report viewer
- File upload / sample data
- Version info

### Design System
Refer to `electron-app/src/renderer/src/styles/index.css` for the complete "Warm Wood Study" theme.

## Alternatives Considered

| Alternative | Rejected Because |
|-------------|-----------------|
| Charts-only (no hypothesis panel) | Misses the core value proposition — the app becomes just another chart viewer |
| Hypothesis-only (no charts) | Users need visual context for their judgments. Charts are the primary evidence source |
| 50/50 split | Hypothesis panel needs enough width for readable Markdown content |
| Single landing page with everything | Cognitive overload. Task/review items should be the first thing users see |
| Bright/corporate color scheme | Doesn't match the "wood study" warm, contemplative aesthetic |

## Consequences

- **Positive**: Clear separation between observation (charts) and interpretation (hypotheses).
  Homepage reduces "what should I look at?" friction. Color tags make provenance obvious.
- **Negative**: 60/40 split constrains chart width on smaller screens.
- **Risk**: Users accustomed to full-width charts might find the split cramped initially.
  Mitigated by the responsive design — on small screens, panels stack vertically.

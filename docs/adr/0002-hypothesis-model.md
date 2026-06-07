# ADR-0002: Research Hypothesis Model (1:N)

**Date**: 2026-06-05
**Status**: Accepted
**Deciders**: User + AI Orchestrator

## Context

The core value proposition of Investment Lab is **hypothesis management** — helping users
remember *why* they follow a stock, track evidence, and validate or falsify their judgments.

Unlike a simple watchlist or a trade journal, the system must:
- Let users articulate testable claims about an asset
- Track evidence for and against each claim
- Remind users when to re-evaluate
- Preserve the history of their thinking (what they believed, when, and why)

## Decision

Each asset can have **multiple active hypotheses** (1:N relationship).
Hypotheses are authored in **Markdown templates** and updated via **incremental append**.

### Hypothesis Structure (Markdown Template)

```markdown
## 关注理由 (Rationale)
<!-- Why did you start tracking this asset? -->

## 核心假设 (Core Hypothesis)
<!-- A falsifiable statement about future performance or valuation -->

## 支持证据 (Supporting Evidence)
<!-- Facts that align with your hypothesis -->
- [YYYY-MM-DD] evidence description [source link]

## 反对证据 (Opposing Evidence)
<!-- Facts that contradict your hypothesis -->
- [YYYY-MM-DD] evidence description [source link]

## 主要风险 (Key Risks)
<!-- What could invalidate the hypothesis -->

## 复盘日期 (Review Date)
<!-- YYYY-MM-DD — when to re-evaluate -->

## 自由笔记 (Free Notes)
<!-- Any additional thoughts -->
```

### State Machine

```
  pending ──────→ confirmed
    │  │              │
    │  └──→ falsified │
    │                 │
    └────→ suspended ←┘
```

- **pending**: Newly created, awaiting evidence
- **confirmed**: Evidence supports the hypothesis
- **falsified**: Evidence contradicts the hypothesis
- **suspended**: Deferred or no longer actively tracked

### Incremental Update
When a user revisits a hypothesis:
1. The original Markdown content is preserved (immutable history)
2. New evidence is appended to the supporting/opposing sections with timestamps
3. Status can be changed at any time
4. A review log entry records the update timestamp

## Alternatives Considered

| Alternative | Rejected Because |
|-------------|-----------------|
| 1:1 hypothesis per asset | Forces users to abandon old hypotheses or combine unrelated ideas into one blob |
| Structured form fields | Too rigid. Different hypotheses have different evidence structures. Markdown gives flexibility while the template provides guidance |
| Full edit (overwrite) | Loses historical record of what user thought and when |
| Flat notes with tags | No structure for the evidence/hypothesis relationship |

## Consequences

- **Positive**: Users can track multiple competing hypotheses (e.g., "bull case" and "bear case"
  simultaneously). Templates reduce input friction. History is preserved.
- **Negative**: 1:N adds complexity to the data model and UI. Status management across
  multiple hypotheses requires clear visual distinction.
- **Risk**: Users might create too many shallow hypotheses instead of deeply researching a few.
  Mitigated by the homepage review panel which surfaces overdue items.

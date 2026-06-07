-- Investment Lab SQLite Schema
-- Run once: python data/migrate.py

CREATE TABLE IF NOT EXISTS assets (
    id          TEXT PRIMARY KEY,
    symbol      TEXT NOT NULL,
    name        TEXT NOT NULL,
    asset_class TEXT,
    currency    TEXT DEFAULT 'USD',
    exchange    TEXT,
    training_reason TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS prices (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id    TEXT NOT NULL REFERENCES assets(id),
    date        TEXT NOT NULL,          -- YYYY-MM-DD
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL NOT NULL,
    volume      REAL DEFAULT 0,
    adj_close   REAL,
    source      TEXT NOT NULL,          -- 'Yahoo Chart' / 'EastMoney Kline'
    fetched_at  TEXT DEFAULT (datetime('now')),
    is_adjusted INTEGER DEFAULT 0,      -- 0=raw, 1=adjusted
    quality_flag TEXT DEFAULT 'normal', -- normal/suspect/missing/estimated
    UNIQUE(asset_id, date)
);

CREATE INDEX IF NOT EXISTS idx_prices_asset_date ON prices(asset_id, date);
CREATE INDEX IF NOT EXISTS idx_prices_date ON prices(date);

CREATE TABLE IF NOT EXISTS metrics (
    asset_id    TEXT NOT NULL,
    date        TEXT NOT NULL,          -- YYYY-MM-DD
    computed_at TEXT DEFAULT (datetime('now')),
    data        TEXT NOT NULL,          -- JSON blob
    PRIMARY KEY (asset_id, date),
    FOREIGN KEY (asset_id) REFERENCES assets(id),
    FOREIGN KEY (asset_id, date) REFERENCES prices(asset_id, date)
);

-- Research hypotheses (ADR-0002 — schema ready, UI coming later)
CREATE TABLE IF NOT EXISTS hypotheses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id    TEXT NOT NULL REFERENCES assets(id),
    status      TEXT DEFAULT 'pending',  -- pending/confirmed/falsified/suspended
    content     TEXT NOT NULL,           -- Markdown
    review_date TEXT,                    -- YYYY-MM-DD
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_hypotheses_asset ON hypotheses(asset_id);
CREATE INDEX IF NOT EXISTS idx_hypotheses_review ON hypotheses(review_date);

-- Dated market events used for chart markers and post-event impact review.
CREATE TABLE IF NOT EXISTS events (
    id                 TEXT PRIMARY KEY,
    event_date         TEXT NOT NULL,          -- YYYY-MM-DD
    event_time         TEXT,
    title              TEXT NOT NULL,
    summary            TEXT,
    category           TEXT DEFAULT 'general',
    region             TEXT DEFAULT 'GLOBAL',
    scope              TEXT DEFAULT 'global',  -- global/market/sector/asset/manual
    source_id          TEXT,
    source_name        TEXT,
    authority          TEXT,
    source_url         TEXT,
    tier               TEXT,
    reliability_score  INTEGER DEFAULT 1,
    reliability_label  TEXT,
    risk_level         TEXT DEFAULT 'low',
    risk_tags          TEXT DEFAULT '[]',      -- JSON array
    asset_ids          TEXT DEFAULT '[]',      -- JSON array, empty means broad/global
    sectors            TEXT DEFAULT '[]',      -- JSON array
    expected_channels  TEXT DEFAULT '[]',      -- JSON array: rates/fx/demand/cost/etc.
    questions          TEXT DEFAULT '[]',      -- JSON array
    labels             TEXT DEFAULT '[]',      -- JSON array: unreliable/cold_prompt/etc.
    created_at         TEXT DEFAULT (datetime('now')),
    updated_at         TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_events_date ON events(event_date);
CREATE INDEX IF NOT EXISTS idx_events_scope ON events(scope);
CREATE INDEX IF NOT EXISTS idx_events_region ON events(region);
CREATE INDEX IF NOT EXISTS idx_events_risk ON events(risk_level);

-- Post-event observation only. This is not causal proof.
CREATE TABLE IF NOT EXISTS event_impacts (
    event_id          TEXT NOT NULL REFERENCES events(id),
    asset_id          TEXT NOT NULL REFERENCES assets(id),
    window_days       INTEGER NOT NULL,
    event_date        TEXT NOT NULL,
    asset_close       REAL,
    future_date       TEXT,
    future_close      REAL,
    asset_return      REAL,
    benchmark_id      TEXT,
    benchmark_return  REAL,
    abnormal_return   REAL,
    computed_at       TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (event_id, asset_id, window_days)
);

CREATE INDEX IF NOT EXISTS idx_event_impacts_asset ON event_impacts(asset_id);
CREATE INDEX IF NOT EXISTS idx_event_impacts_event ON event_impacts(event_id);

CREATE TABLE IF NOT EXISTS event_collection_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at      TEXT DEFAULT (datetime('now')),
    event_count INTEGER,
    impact_count INTEGER,
    issues      TEXT,
    duration_ms INTEGER
);

-- Collection run log
CREATE TABLE IF NOT EXISTS collection_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at      TEXT DEFAULT (datetime('now')),
    asset_count INTEGER,
    row_count   INTEGER,
    issues      TEXT,                    -- JSON array of error strings
    duration_ms INTEGER
);

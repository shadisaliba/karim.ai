-- Karim SQLite Database Schema
-- File: database/karim.db

-- Trade log: every signal and trade
CREATE TABLE IF NOT EXISTS trade_log (
    trade_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,                -- ISO 8601 UTC
    instrument TEXT NOT NULL,

    -- Layer 1
    market_state TEXT,
    htf_bias TEXT,
    ltf_bias TEXT,
    session TEXT,
    atr_value REAL,
    atr_vs_avg REAL,
    ema_21 REAL,
    ema_50 REAL,
    ema_200 REAL,
    structure_sequence TEXT,                -- JSON

    -- Layer 2
    setup_type TEXT,
    combined_score REAL,
    displacement_strength REAL,
    retrace_quality REAL,
    fvg_quality REAL,
    sweep_details TEXT,                     -- JSON
    displacement_details TEXT,              -- JSON
    retrace_details TEXT,                   -- JSON
    fvg_details TEXT,                       -- JSON

    -- Layer 3+4
    signal_generated INTEGER NOT NULL,      -- 0 or 1
    trade_taken INTEGER NOT NULL,           -- 0 or 1
    skip_reason TEXT,
    risk_check_results TEXT,                -- JSON
    entry_price REAL,
    stop_price REAL,
    tp1_price REAL,
    tp2_price REAL,
    position_size_coins REAL,
    notional_usd REAL,
    leverage REAL,
    risk_usd REAL,

    -- Outcome
    exit_price REAL,
    exit_reason TEXT,
    pnl_usd REAL,
    pnl_pct REAL,
    r_multiple REAL,
    duration_minutes INTEGER,
    tp1_hit INTEGER,
    tp1_time TEXT,

    -- Reasoning
    reasoning_chain TEXT,
    knowledge_base_refs TEXT,               -- JSON array of KB IDs

    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_trade_log_timestamp ON trade_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_trade_log_instrument ON trade_log(instrument);
CREATE INDEX IF NOT EXISTS idx_trade_log_setup ON trade_log(setup_type);

-- Candle store
CREATE TABLE IF NOT EXISTS candles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    instrument TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    timestamp TEXT NOT NULL,                -- Candle open time, ISO 8601
    close_time TEXT NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    trades INTEGER,
    UNIQUE(instrument, timeframe, timestamp)
);

CREATE INDEX IF NOT EXISTS idx_candles_lookup ON candles(instrument, timeframe, timestamp DESC);

-- Knowledge base
CREATE TABLE IF NOT EXISTS knowledge (
    id TEXT PRIMARY KEY,                    -- "kb-0001" format
    created_at TEXT NOT NULL,
    category TEXT NOT NULL,                 -- level | rule | pattern | bias | avoid
    content TEXT NOT NULL,
    price REAL,
    price_upper REAL,
    instrument TEXT,
    level_type TEXT,
    applies_to_layer TEXT,
    rule_type TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    expires_at TEXT,
    priority INTEGER NOT NULL DEFAULT 3,
    times_referenced INTEGER NOT NULL DEFAULT 0,
    last_referenced TEXT
);

CREATE INDEX IF NOT EXISTS idx_knowledge_category ON knowledge(category, active);

-- Persisted state (key-value store for crash recovery)
CREATE TABLE IF NOT EXISTS state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,                    -- JSON serialized
    updated_at TEXT NOT NULL
);

-- FVG registry
CREATE TABLE IF NOT EXISTS fvgs (
    fvg_id TEXT PRIMARY KEY,
    instrument TEXT NOT NULL,
    direction TEXT NOT NULL,                -- bullish | bearish
    timeframe TEXT NOT NULL,
    top REAL NOT NULL,
    bottom REAL NOT NULL,
    midpoint REAL NOT NULL,
    formation_time TEXT NOT NULL,
    state TEXT NOT NULL,                    -- unmitigated | partially_mitigated | fully_mitigated | inverted
    preceded_by_sweep INTEGER,
    broke_structure INTEGER,
    zone_location TEXT,
    quality_score REAL,
    size_atr_multiple REAL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fvgs_active ON fvgs(instrument, state) WHERE state IN ('unmitigated', 'partially_mitigated');

-- Backtest results
CREATE TABLE IF NOT EXISTS backtest_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    setup_type TEXT NOT NULL,
    instrument TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    config_snapshot TEXT NOT NULL,           -- JSON of config at time of backtest
    result_json TEXT NOT NULL,              -- Full BacktestResult serialized
    created_at TEXT DEFAULT (datetime('now'))
);

-- Economic events calendar
CREATE TABLE IF NOT EXISTS economic_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    institution TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_name TEXT NOT NULL,
    scheduled_time TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL,
    halt_start TEXT NOT NULL,
    halt_end TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_events_time ON economic_events(scheduled_time);

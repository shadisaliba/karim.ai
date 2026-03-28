# KARIM — BUILD PLAYBOOK V2
## Step-by-Step Prompt Guide for Claude Code
### Companion to KARIM_BUILD_SPEC_V4.md
### Date: 2026-03-24
### RULE: ONE TASK PER PROMPT. VERIFY BEFORE ADVANCING.

---

## HOW TO USE

1. Place `KARIM_BUILD_SPEC_V4.md` in `~/karim/`
2. Each numbered step = one Claude Code prompt
3. Each step has: PROMPT, EXPECTED FILES, VERIFY, FIX (if verify fails)
4. 🔒 = mandatory manual checkpoint — do NOT skip
5. Steps build on each other — do not jump ahead

---

## PRE-FLIGHT (do this yourself, not in Claude Code)

```bash
# Create project
mkdir -p ~/karim && cd ~/karim

# Python venv
python3 -m venv venv
source venv/bin/activate

# Core dependencies
pip install pytest pytest-asyncio pytest-cov aiohttp websockets fastapi uvicorn[standard] \
  pydantic pyyaml aiosqlite structlog httpx python-dotenv

# Create .env
cat > .env << 'EOF'
BYBIT_API_KEY=
BYBIT_API_SECRET=
BYBIT_TESTNET=true
BINANCE_API_KEY=
BINANCE_API_SECRET=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
DISCORD_WEBHOOK_URL=
EOF

# Copy spec
cp ~/Downloads/KARIM_BUILD_SPEC_V4.md ~/karim/
```

---

## PHASE 1: FOUNDATION

---

### Step 1: Project Scaffold

**PROMPT:**
```
Read KARIM_BUILD_SPEC_V4.md — this is the complete spec. Read Section 21 (Directory Structure).

Create the EXACT directory structure from Section 21. Create every directory and every __init__.py file. Also create:
- .gitignore (Python standard: __pycache__, .env, venv/, *.pyc, database/*.db, logs/)
- README.md (project name, one-line description, setup instructions placeholder)
- requirements.txt with these packages: pytest pytest-asyncio pytest-cov aiohttp websockets fastapi uvicorn pydantic pyyaml aiosqlite structlog httpx python-dotenv

Do NOT write any Python code yet. Just the scaffold.

After creating, run: find . -name "__init__.py" | wc -l
Expected: at least 15 __init__.py files
```

**VERIFY:**
```bash
find ~/karim -name "__init__.py" | wc -l       # Should be ≥ 15
ls ~/karim/core/ ~/karim/modules/ ~/karim/execution/ ~/karim/brokers/ ~/karim/data/ ~/karim/backtest/ ~/karim/chat/ ~/karim/alerts/ ~/karim/models/ ~/karim/logging/ ~/karim/bridge/ ~/karim/tests/
```

**FIX if missing dirs:** `Directories X, Y, Z are missing from the scaffold. Create them with __init__.py files. Reference Section 21 of the spec.`

---

### Step 2: Database Schema

**PROMPT:**
```
Read Section 19 (Database Schema) of KARIM_BUILD_SPEC_V4.md.

Create database/schema.sql containing the EXACT SQL from Section 19. Copy it character-for-character — all CREATE TABLE statements, all CREATE INDEX statements.

Then create a database/init_db.py script that:
1. Opens/creates database/karim.db using aiosqlite
2. Reads schema.sql
3. Executes all statements
4. Prints confirmation: "Database initialized: X tables created"

Run: python database/init_db.py
Expected: "Database initialized: 6 tables created" (trade_log, candles, knowledge, state, fvgs, economic_events, backtest_results)
```

**VERIFY:**
```bash
cd ~/karim && python database/init_db.py
sqlite3 database/karim.db ".tables"
# Should list: backtest_results  candles  economic_events  fvgs  knowledge  state  trade_log
```

**FIX:** `The database init failed with: [error]. Fix schema.sql to match Section 19 exactly. Do not change the spec — fix the SQL.`

---

### Step 3: Config

**PROMPT:**
```
Read Section 20 (Configurable Inputs) of KARIM_BUILD_SPEC_V4.md.

Create config.yaml with the EXACT YAML from Section 20. Copy every parameter, every comment, every section header.

Then create a core/config_loader.py that:
1. Loads config.yaml using PyYAML
2. Merges with .env variables (using python-dotenv)
3. Returns a flat dict accessible as config["karim"]["leverage"] etc.
4. Validates required fields exist (mode, instruments, allocated_capital, primary_exchange)
5. Raises ValueError with clear message if required field is missing

Run: python -c "from core.config_loader import load_config; c = load_config(); print(f'Config loaded: mode={c[\"karim\"][\"mode\"]}, instruments={c[\"karim\"][\"instruments\"]}')"
```

**VERIFY:**
```bash
python -c "from core.config_loader import load_config; c = load_config(); print(c['karim']['mode'])"
# Should print: signal_only
```

---

### Step 4: Data Models

**PROMPT:**
```
Read Sections 5, 8, 9, 17, and 18 of KARIM_BUILD_SPEC_V4.md for all dataclass definitions.

Create models/schemas.py with EVERY dataclass referenced in the spec:

1. Candle — OHLCV with: timestamp, close_time, timeframe, instrument, open, high, low, close, volume, trades, is_closed
2. StructureState — from Section 9 Module A output
3. LiquiditySweep — from Section 9 Module B output
4. DisplacementEvent — from Section 9 Module C output
5. RetraceQuality — from Section 9 Module D output
6. FairValueGap — from Section 4.4.1/Module E output
7. KnowledgeEntry — from Section 4.4.1 (full schema with all fields)
8. PositionSize — from Section 8 Layer 4 (coins, notional_usd, risk_usd, risk_pct, leverage_used, margin_required)
9. Fill — broker fill: fill_id, ticker, side (long/short), size_coins, fill_price, notional_usd, timestamp, paper (bool)
10. Position — open position: ticker, side, size_coins, entry_price, stop_price, tp1_price, tp2_price, leverage, state (entry_pending/position_open/tp1_hit/trailing), opened_at, unrealized_pnl
11. Order — exchange order: order_id, ticker, order_type, side, price, size, status, created_at
12. OrderBook — best bid/ask: bid_price, bid_qty, ask_price, ask_qty, spread_pct
13. SetupSignal — from Section 8 Layer 2: setup_type, direction, entry_price, stop_price, tp1_price, tp2_price, combined_score, displacement, retrace, fvg, sweep, reasoning
14. TradeLog — from Section 18.1 (ALL fields)
15. BacktestResult — from Section 17.5 (ALL fields)
16. EconomicEvent — from Section 7.7
17. TradingState — from Section 3.2: all fields listed (current_prices, current_spread, open_positions, daily_pnl, consecutive_losses, cooldown_until, active_fvgs, liquidity_levels, market_state, last_reconcile_time, data_feed_healthy, exchange_connected, is_halted, current_session, knowledge_entries)

Use Python dataclasses with type hints. Use Optional[] for nullable fields. Use field(default_factory=list) for lists, field(default_factory=dict) for dicts.

After creating, run: python -c "from models.schemas import *; print('All 17 dataclasses imported OK')"
```

**VERIFY:**
```bash
python -c "from models.schemas import Candle, StructureState, LiquiditySweep, DisplacementEvent, RetraceQuality, FairValueGap, KnowledgeEntry, PositionSize, Fill, Position, Order, OrderBook, SetupSignal, TradeLog, BacktestResult, EconomicEvent, TradingState; print('All 17 OK')"
```

**FIX:** `Import failed for [class]. Error: [error]. Fix the dataclass definition. Check Section X of the spec for the exact fields.`

---

### Step 5: Scoring Formulas

**PROMPT:**
```
Read Section 10 (Composite Score Formulas) of KARIM_BUILD_SPEC_V4.md.

Create modules/scoring.py with these 4 functions, copying the EXACT implementation from the spec:

1. displacement_strength_score(atr_multiple, body_ratio_avg, overlap_score, volume_expansion, num_candles) → float
   - Section 10.1 — copy the exact formula

2. calculate_overlap_score(candles: list[Candle]) → float
   - Section 10.2 — copy exactly
   - Import Candle from models.schemas

3. retrace_quality_score(depth_pct, overlap, body_ratio, vol_contraction, ema_rejection, reclaim_failure) → float
   - Section 10.3 — copy exactly

4. fvg_quality_score(size_atr_mult, preceded_by_sweep, broke_structure, zone_correct, is_stacked) → float
   - Section 10.4 — copy exactly

Every function must:
- Accept the exact parameter names from the spec
- Return a float between 0.0 and 1.0
- Use round(x, 3) for output
- Have a docstring explaining the formula

Run: python -c "from modules.scoring import *; print(displacement_strength_score(2.0, 0.8, 0.1, 1.5, 3))"
```

**VERIFY:**
```bash
python -c "
from modules.scoring import *
# Displacement: moderate values → expect ~0.5-0.7
d = displacement_strength_score(2.0, 0.8, 0.1, 1.5, 3)
assert 0.0 <= d <= 1.0, f'Out of range: {d}'
print(f'displacement: {d}')

# Retrace: ideal values → expect high score
r = retrace_quality_score(50.0, 0.7, 0.4, 0.5, True, True)
assert 0.0 <= r <= 1.0, f'Out of range: {r}'
print(f'retrace: {r}')

# FVG: all bonuses → expect high
f = fvg_quality_score(0.8, True, True, True, True)
assert 0.0 <= f <= 1.0, f'Out of range: {f}'
print(f'fvg: {f}')

# Overlap: non-overlapping candles
from models.schemas import Candle
from datetime import datetime
c1 = Candle(timestamp=datetime.now(), close_time=datetime.now(), timeframe='5m', instrument='BTCUSDT', open=100, high=110, low=100, close=110, volume=1, trades=1, is_closed=True)
c2 = Candle(timestamp=datetime.now(), close_time=datetime.now(), timeframe='5m', instrument='BTCUSDT', open=115, high=125, low=115, close=125, volume=1, trades=1, is_closed=True)
o = calculate_overlap_score([c1, c2])
assert o == 0.0, f'Should be 0 for non-overlapping: {o}'
print(f'overlap (non-overlapping): {o}')
print('ALL SCORING CHECKS PASSED')
"
```

---

### Step 6: Scoring Tests

**PROMPT:**
```
Create tests/conftest.py with shared test fixtures:
- A function make_candle(open, high, low, close, volume=100, timeframe="5m") that returns a Candle with dummy timestamp/instrument
- A function make_candles(ohlcv_list: list[tuple]) that creates multiple candles from [(o,h,l,c), ...] tuples
- A default config dict loaded from config.yaml

Then create tests/test_scoring.py with comprehensive tests:

For displacement_strength_score:
- test_min_values: all at minimum thresholds → score near 0
- test_max_values: all maxed → score near 1.0
- test_moderate: mid-range values → between 0.3-0.7
- test_always_bounded: random inputs → always 0.0-1.0
- test_more_candles_lower_efficiency: same ATR but 5 candles vs 2 → lower score

For calculate_overlap_score:
- test_no_overlap: candles with no price overlap → 0.0
- test_full_overlap: identical candles → 1.0
- test_partial_overlap: expected range
- test_single_candle: → 0.0
- test_empty: → 0.0

For retrace_quality_score:
- test_ideal_retrace: 50% depth, high overlap, low body, vol contraction, both bonuses → > 0.7
- test_terrible_retrace: out of zone, no overlap, high body → 0.0 or very low
- test_depth_at_edges: 38.2% and 61.8% → score ~0.5 for depth component
- test_bonuses_additive: test EMA and reclaim bonuses independently
- test_out_of_zone: depth at 25% → depth component is 0

For fvg_quality_score:
- test_all_bonuses: everything true → high score
- test_no_bonuses: everything false, small size → low score
- test_size_scaling: larger FVGs score higher

Run: pytest tests/test_scoring.py -v --tb=short
All must pass.
```

**VERIFY:**
```bash
pytest tests/test_scoring.py -v --tb=short
```

**FIX:** `Test [name] failed: [error]. The test reflects the spec formula. Fix scoring.py to match Section 10, not the test.`

---

### Step 7: Session Manager

**PROMPT:**
```
Read Section 6.1 of KARIM_BUILD_SPEC_V4.md.

Create core/session_manager.py:

Class SessionManager:
- __init__(config: dict)
- is_trading_allowed(utc_now: datetime) → tuple[bool, str]
  - EXACT logic from Section 6.1
  - Returns (True/False, reason string)
  - Reason is one of: "asia_session", "us_session", "london_only_blocked", "dead_hours"
- get_current_session(utc_now: datetime) → str
  - Returns: "asia" | "us" | "london" | "dead" | "asia_london_overlap" | "us_london_overlap"
- get_session_times() → dict
  - Returns the configured session UTC boundaries

Use the exact time boundaries from the spec:
Asia: 00:00-09:00, London: 08:00-16:30, US: 13:30-21:00

Then create tests/test_session_manager.py:
Test EVERY row of the truth table from Section 6.1:
- test_asia_only: 04:00 UTC → allowed, "asia_session"
- test_asia_london_overlap: 08:30 UTC → allowed, "asia_session" (Asia takes priority)
- test_london_only: 10:00 UTC → blocked, "london_only_blocked"
- test_london_only_noon: 12:00 UTC → blocked, "london_only_blocked"
- test_us_london_overlap: 14:00 UTC → allowed, "us_session"
- test_us_only: 17:00 UTC → allowed, "us_session"
- test_dead_hours: 22:00 UTC → blocked, "dead_hours"
- test_midnight: 00:00 UTC → allowed, "asia_session"
- test_boundary_asia_end: 08:59 UTC → allowed (Asia still active)
- test_boundary_london_starts_alone: 09:00 UTC → blocked (Asia just ended, London only)
- test_boundary_us_starts: 13:30 UTC → allowed (US just started)
- test_boundary_london_ends: 16:30 UTC → allowed (US still active)
- test_boundary_us_ends: 21:00 UTC → blocked (US just ended)
- test_boundary_dead_end: 23:59 UTC → blocked (dead hours)

Run: pytest tests/test_session_manager.py -v
```

**VERIFY:**
```bash
pytest tests/test_session_manager.py -v
# ALL 14+ tests must pass
```

🔒 **MANUAL CHECK:** Open `core/session_manager.py`, verify Asia ends at 09:00 (not 08:00), US starts at 13:30 (not 13:00), London ends at 16:30 (not 16:00). These are the exact values from the spec.

**FIX:** `Test [name] failed. The boundaries are wrong. Asia=00:00-09:00, London=08:00-16:30, US=13:30-21:00. Fix session_manager.py.`

---

### Step 8: Event Calendar

**PROMPT:**
```
Read Sections 6.2 and 7.7 of KARIM_BUILD_SPEC_V4.md.

Create core/event_calendar.py:

Class EventCalendar:
- __init__(config: dict)
- load_events(events: list[dict]) → None
  - Each event: {institution, event_type, event_name, scheduled_time, duration_minutes}
  - Computes halt_start (scheduled - 15min) and halt_end (scheduled + duration + 30min)
  - Only stores events where event_type == "monetary_policy"
  - fiscal_data events are stored but do NOT trigger halts
- is_halted(utc_now: datetime) → tuple[bool, str]
  - Returns (True, "FED FOMC halt until {time}") if within ANY event's halt window
  - Returns (False, "") if no halt active
- next_event(utc_now: datetime) → EconomicEvent | None
  - Returns the next upcoming event (any type) for display
- get_todays_events(utc_now: datetime) → list[EconomicEvent]
  - Returns all events for today

Use EconomicEvent dataclass from models/schemas.py.

Create tests/test_event_calendar.py:
- test_halt_before_event: 10min before FOMC → halted
- test_halt_during_event: during FOMC → halted
- test_halt_after_event: 15min after FOMC ends → halted (30min window)
- test_no_halt_outside_window: 2 hours before → not halted
- test_no_halt_after_window: 45min after end → not halted (30min window passed)
- test_fiscal_data_no_halt: CPI release event → NOT halted (fiscal, not monetary)
- test_multiple_events_same_day: FED at 14:00 and ECB at 12:00 → both halt windows work
- test_next_event: returns closest upcoming
- test_no_events: empty calendar → not halted

Run: pytest tests/test_event_calendar.py -v
```

**VERIFY:**
```bash
pytest tests/test_event_calendar.py -v
```

---

### Step 9: Candle Store

**PROMPT:**
```
Read Sections 7.5 and 19 (candles table) of KARIM_BUILD_SPEC_V4.md.

Create data/candle_store.py:

Class CandleStore:
- __init__(db_path: str, buffer_sizes: dict)
  - buffer_sizes from config: {"1m": 500, "5m": 300, "15m": 200, "1H": 168, "4H": 120}
- async init() → None
  - Creates candles table if not exists
- async add(candle: Candle) → None
  - Inserts candle into SQLite
  - Uses UNIQUE constraint (instrument, timeframe, timestamp) — ON CONFLICT REPLACE
  - After insert, trim buffer if over limit for that timeframe
- async get(timeframe: str, n: int, instrument: str = "BTCUSDT") → list[Candle]
  - Returns last N closed candles for that timeframe, ordered by timestamp ASC
- async get_latest(timeframe: str, instrument: str = "BTCUSDT") → Candle | None
  - Returns most recent closed candle
- async is_fresh(timeframe: str, max_age_seconds: float, instrument: str = "BTCUSDT") → bool
  - True if latest candle's close_time is within max_age_seconds of now
- async backfill(candles: list[Candle]) → int
  - Bulk insert, returns count added
- async trim(timeframe: str, instrument: str = "BTCUSDT") → int
  - Deletes oldest candles beyond buffer size, returns count deleted
- async count(timeframe: str, instrument: str = "BTCUSDT") → int

Create tests/test_candle_store.py:
- test_add_and_get: add 5 candles, get(3) → returns last 3 in order
- test_get_latest: returns most recent
- test_buffer_trim: add 510 1m candles, count → 500 (buffer limit)
- test_is_fresh: add candle with recent timestamp → True; old timestamp → False
- test_backfill: bulk insert 100 candles, count → 100
- test_duplicate_handling: add same candle twice → no error, count still 1
- test_empty: get from empty store → empty list
- test_get_latest_empty: → None

Use aiosqlite. All methods are async.

Run: pytest tests/test_candle_store.py -v
```

**VERIFY:**
```bash
pytest tests/test_candle_store.py -v
```

---

### Step 10: WebSocket Manager + Binance WS

**PROMPT:**
```
Read Sections 7.1, 7.2, and 7.6 of KARIM_BUILD_SPEC_V4.md.

Create data/websocket_manager.py:

Class WebSocketManager:
- __init__()
- async connect(name: str, url: str, on_message: Callable) → None
  - Connects to WebSocket URL
  - Starts listening loop as asyncio task
  - Updates last_message_time[name] on each message
  - On disconnect: auto-reconnect with backoff (5s, 10s, 20s — max 3 retries)
  - After 3 failed retries: log CRITICAL, mark stream unhealthy
- is_stale(name: str, threshold_seconds: float) → bool
  - True if now - last_message_time[name] > threshold
- async disconnect_all() → None
  - Graceful close of all connections

Create data/binance_ws.py:

Class BinanceWebSocketFeed:
- __init__(config: dict, candle_store: CandleStore, ws_manager: WebSocketManager)
- async start() → None
  - Connects to all configured streams using ws_manager
  - Streams: btcusdt@kline_1m, btcusdt@kline_5m, btcusdt@kline_15m, btcusdt@ticker, btcusdt@bookTicker
- parse_kline(msg: dict) → Candle | None
  - EXACT parsing logic from Section 7.1
  - Only returns Candle if k["x"] is True (closed candle)
  - Returns None for in-progress candles
- parse_ticker(msg: dict) → dict
  - Extract: last_price, open_24h, high_24h, low_24h, volume_24h
- parse_book_ticker(msg: dict) → OrderBook
  - Extract: bid_price, bid_qty, ask_price, ask_qty, compute spread_pct
- on_kline_message(msg: dict) → None
  - Parse kline
  - If closed: add to candle_store, set asyncio.Event for that timeframe
  - If not closed: update real-time price in TradingState
- on_ticker_message(msg: dict) → None
  - Update TradingState.current_prices
- on_book_message(msg: dict) → None
  - Update TradingState.current_spread

Create tests/test_websocket.py:
- test_parse_kline_closed: mock Binance kline message with x=true → returns Candle
- test_parse_kline_not_closed: mock with x=false → returns None
- test_parse_ticker: mock ticker message → correct values
- test_parse_book_ticker: mock book message → correct OrderBook with spread
- test_staleness: set last_message_time to 60s ago, threshold 30s → stale
- test_not_stale: set to 10s ago, threshold 30s → not stale

Use the EXACT message formats from Section 7.1 of the spec for mock data.

Run: pytest tests/test_websocket.py -v
```

**VERIFY:**
```bash
pytest tests/test_websocket.py -v
```

---

### Step 11: Binance REST + State + Watchdog

**PROMPT:**
```
Read Sections 7.3, 7.4, 3.2, and 14.2 of KARIM_BUILD_SPEC_V4.md.

Create data/binance_rest.py:
- Class BinanceRESTClient:
  - __init__(config: dict)
  - async fetch_klines(symbol, interval, limit) → list[Candle]
    - Parse Binance REST kline array format from Section 7.3
    - Rate limited: asyncio.Semaphore(10)
    - Timeout: 10s, retry 3x with 2s delay
  - async fetch_ticker(symbol) → dict
  - async fetch_funding_rate(symbol) → float
  - async fetch_open_interest(symbol) → float
  - async fetch_historical_klines(symbol, interval, start_ms, end_ms) → list[Candle]
    - Handles pagination (max 1000 per request)
    - Used by backtest data loader

Create core/state.py:
- Class TradingState:
  - All fields from Section 3.2 of the spec
  - Method: reset_daily() — resets daily_pnl, daily_trade_count at 00:00 UTC
  - Method: record_trade_result(pnl, is_win) — updates daily_pnl, consecutive_losses, cooldown
  - Method: to_dict() → serializable snapshot for web UI
  - Method: async persist(db) → save critical fields to SQLite state table
  - Method: async load(db) → restore from SQLite
  - Uses the state table from the schema

Create core/watchdog.py:
- async watchdog_loop(state, ws_manager, broker, alert_dispatcher)
  - Runs every 10 seconds
  - Checks: WS health, exchange ping, candle freshness, reconciliation recency
  - 3 consecutive failures → halt + alert CRITICAL
  - Logic from Section 14.2 of spec
  - Method: get_health_status() → dict

Create tests/test_state.py:
- test_reset_daily: set pnl=-50, reset → pnl=0
- test_record_win: record positive pnl → consecutive_losses=0
- test_record_loss: record negative → consecutive_losses increments
- test_cooldown: after max losses → cooldown_until set
- test_persist_and_load: set values, persist, create new state, load → same values
- test_to_dict: returns JSON-serializable dict

Run: pytest tests/test_state.py -v
```

**VERIFY:**
```bash
pytest tests/test_state.py -v
pytest tests/ -v --tb=short | tail -5
# Should show increasing test count, 0 failures
```

🔒 **CHECKPOINT — PHASE 1 COMPLETE**
```bash
pytest tests/ -v --tb=short 2>&1 | grep -E "passed|failed|error"
# Expected: ~50+ tests passed, 0 failed
```

---

## PHASE 2: ANALYSIS MODULES

Each module gets its own step. One module per prompt.

---

### Step 12: Structure Engine (Module A)

**PROMPT:**
```
Read Section 9 Module A of KARIM_BUILD_SPEC_V4.md.

Create modules/structure.py:

Class StructureEngine:
- __init__(config: dict)

- detect_swings(candles: list[Candle], pivot_length: int = None) → list[tuple]
  - Fractal swing detection from the spec
  - Returns: [("swing_high", price, timestamp), ("swing_low", price, timestamp), ...]
  - Sorted chronologically
  - pivot_length defaults to config value (5)

- classify_structure(swings: list[tuple]) → str
  - Examines last 4-6 swings
  - Determines: HH/HL/LH/LL for each swing relative to its predecessor
  - Returns: "bullish" | "bearish" | "neutral"
  - Logic: if last 3 labels include 2+ HH or HL → bullish. 2+ LH or LL → bearish. Else neutral.

- detect_mss(swings: list[tuple], candles: list[Candle]) → dict | None
  - Market Structure Shift detection
  - Bullish MSS: after LL sequence, candle CLOSES above prior LH
  - Bearish MSS: after HH sequence, candle CLOSES below prior HL  
  - Returns: {"direction": str, "price": float, "time": datetime} or None

- calculate_ema(candles: list[Candle], period: int) → float | None
  - EMA with SMA seed (Section 9 Module A)
  - SMA of first `period` closes, then EMA formula
  - Returns None if insufficient candles

- analyze(candles: list[Candle]) → StructureState
  - Combines all above methods
  - Returns full StructureState dataclass

Create tests/test_structure.py:

Build test candle sequences manually using conftest.make_candle:

- test_swing_high_detection: 
  Create candles: [low, low, HIGH_PEAK, low, low] → detects swing high at peak

- test_swing_low_detection:
  Create candles: [high, high, LOW_VALLEY, high, high] → detects swing low at valley

- test_no_swing_insufficient_candles:
  Less than 2*pivot_length+1 candles → empty list

- test_classify_bullish:
  Swings: swing_low(100), swing_high(110), swing_low(105), swing_high(115) → HH,HL → "bullish"

- test_classify_bearish:
  Swings: swing_high(110), swing_low(100), swing_high(105), swing_low(95) → LH,LL → "bearish"

- test_classify_neutral:
  Mixed swings → "neutral"

- test_mss_bullish:
  After LL sequence, price closes above prior LH → MSS detected

- test_mss_bearish:
  After HH sequence, price closes below prior HL → MSS detected

- test_ema_calculation:
  Known close prices → verify EMA matches manual calculation

- test_ema_insufficient_data:
  Fewer candles than period → None

- test_analyze_full:
  Complete candle set → returns valid StructureState with all fields populated

Run: pytest tests/test_structure.py -v
```

**VERIFY:**
```bash
pytest tests/test_structure.py -v
```

---

### Step 13: Liquidity Engine (Module B)

**PROMPT:**
```
Read Section 9 Module B and Section 4.4.2 of KARIM_BUILD_SPEC_V4.md.

Create modules/liquidity.py:

Class LiquidityEngine:
- __init__(config: dict)

- identify_levels(structure: StructureState, candles_by_tf: dict, session_times: dict, knowledge_levels: list[KnowledgeEntry] = None) → list[dict]
  - Collects levels from all sources:
    a. Prior swing highs/lows from structure.last_swing_high/low and structure_sequence
    b. Equal highs/lows (find_equal_levels)
    c. Session highs/lows from candle data using session times
    d. Prior day high/low from candle data
    e. Prior week high/low from candle data
    f. User KB levels (category="level", active, not expired)
  - Each level: {"price": float, "type": str, "source": str, "weight": int}
  - Computed levels get weight=3, KB levels get their priority value
  - Sort by weight descending
  - Return full list

- find_equal_levels(swings: list[tuple], tolerance_pct: float) → list[dict]
  - Group swing highs within tolerance_pct of each other
  - 2+ touches = equal highs (price = average of group)
  - Same for lows
  - Return: [{"price": avg, "type": "equal_highs", "touches": count, "source": "computed"}]

- detect_sweep(current_candle: Candle, levels: list[dict], recent_candles: list[Candle]) → LiquiditySweep | None
  - For each level: check if current candle's high (or low) exceeds level by min_sweep_distance_pct
  - If exceeded: check if any of the last sweep_reclaim_window_candles closed back inside
  - If reclaimed → sweep detected
  - If still beyond → not a sweep (breakout)
  - Return LiquiditySweep with swept_level_source including KB ID if from KB

- calculate_session_hl(candles_1m: list[Candle], session_start: str, session_end: str) → tuple[float, float]
  - Filter candles within session UTC window
  - Return (session_high, session_low) from the PREVIOUS completed session

Create tests/test_liquidity.py:
- test_identify_levels_from_swings: known swings → levels include swing highs/lows
- test_equal_highs: 3 swing highs within 0.03% → detected as equal_highs
- test_equal_highs_not_enough: only 1 swing high → not detected
- test_sweep_detected: candle wicks above level, closes back below → sweep
- test_breakout_not_sweep: candle goes above and stays for 4 candles → no sweep
- test_sweep_timing: reclaims on candle 3 of 3 → sweep; candle 4 → no sweep
- test_kb_level_injection: KB entry with price=85000 → appears in levels list
- test_level_sorting: KB level with priority=5 appears before computed level with weight=3
- test_session_hl: candles spanning Asia session → correct high/low

Run: pytest tests/test_liquidity.py -v
```

**VERIFY:**
```bash
pytest tests/test_liquidity.py -v
```

---

### Step 14: Displacement Engine (Module C)

**PROMPT:**
```
Read Section 9 Module C and Section 10.1 of KARIM_BUILD_SPEC_V4.md.

Create modules/displacement.py:

Class DisplacementEngine:
- __init__(config: dict)

- detect(candles: list[Candle], structure: StructureState) → DisplacementEvent | None
  - Examines the most recent 2-6 candles for displacement
  - Checks ALL 5 criteria from spec:
    1. Body > body_multiple(1.8) × rolling avg body
    2. Net move > atr_multiple(1.5) × ATR
    3. Breaks prior micro structure
    4. overlap_score < max_overlap_score(0.3)
    5. Body-to-wick ratio > min_body_wick_ratio(0.6)
  - If ALL pass: compute strength_score using displacement_strength_score from scoring.py
  - If strength < displacement_min_strength(0.50): return None (not strong enough)
  - If passes: return DisplacementEvent with all metrics

- calculate_atr(candles: list[Candle], period: int = 14) → float
  - ATR = average of True Range over last `period` candles
  - True Range = max(high-low, abs(high-prev_close), abs(low-prev_close))
  
- calculate_avg_body(candles: list[Candle], period: int = 20) → float
  - Mean of abs(close - open) for last `period` candles

Create tests/test_displacement.py:
- test_strong_displacement: large body candles, 2x ATR, low overlap → detected, high strength
- test_drift_rejected: small body candles, 0.8x ATR → NOT detected
- test_overlap_rejected: big candles but overlapping → NOT detected (overlap > 0.3)
- test_wick_rejected: big range but mostly wick (body < 60% range) → NOT detected
- test_strength_below_minimum: barely qualifies on criteria but strength < 0.50 → None
- test_strength_score_components: verify each component contributes correctly
- test_atr_calculation: known candles → known ATR
- test_avg_body_calculation: known candles → known avg body
- test_insufficient_candles: < 14 candles → graceful None

Run: pytest tests/test_displacement.py -v
```

**VERIFY:**
```bash
pytest tests/test_displacement.py -v
```

---

### Step 15: Retrace Quality Engine (Module D)

**PROMPT:**
```
Read Section 9 Module D and Section 10.3 of KARIM_BUILD_SPEC_V4.md.

Create modules/retrace.py:

Class RetraceEngine:
- __init__(config: dict)

- evaluate(displacement: DisplacementEvent, retrace_candles: list[Candle], ema_values: dict) → RetraceQuality
  - Measures retrace depth as % of displacement leg
  - Checks if in zone (38.2-61.8%) — disqualify if outside 23.6-78.6%
  - Computes overlap score of retrace candles
  - Compares retrace body avg to displacement body avg (body_ratio)
  - Measures volume contraction
  - Checks EMA interaction (price within ema_rejection_tolerance of 21 or 50 EMA)
  - Checks reclaim failure (retrace did NOT close past invalidation)
  - Checks disqualifying conditions: 2+ strong closes against direction, vol expansion in reclaim
  - Computes quality_score using retrace_quality_score from scoring.py
  - If quality < retrace_min_quality(0.45): retracement_valid = False
  - Sets invalidation_level = displacement extreme + buffer

- measure_depth(displacement: DisplacementEvent, retrace_candles: list[Candle]) → float
  - For bearish displacement (short setup):
    displacement_range = displacement.displacement_high - displacement.displacement_low
    retrace_distance = max(c.high for c in retrace_candles) - displacement.displacement_low
    depth_pct = (retrace_distance / displacement_range) * 100
  - For bullish displacement (long setup): inverse

- check_ema_rejection(retrace_candles: list[Candle], ema_values: dict, tolerance_pct: float) → bool
  - True if any retrace candle's high/low is within tolerance_pct of the 21 or 50 EMA
  - AND the next candle reversed away from the EMA

Create tests/test_retrace.py:
- test_ideal_corrective: 50% depth, overlapping, small bodies, vol down, EMA rejection, reclaim failure → valid, high score
- test_impulsive_reclaim: strong bodies against direction → invalid (disqualified)
- test_too_shallow: 25% depth → invalid (depth outside zone)
- test_too_deep: 75% depth → invalid
- test_in_zone_edge: 38.5% → valid (barely in zone)
- test_two_strong_closes_disqualify: 2 strong candles against direction → invalid
- test_volume_expansion_disqualify: retrace vol > displacement vol → lower score
- test_ema_rejection_bonus: price stalls at EMA → bonus in score
- test_reclaim_failure_bonus: price fails to close past invalidation → bonus
- test_quality_below_minimum: all criteria technically pass but quality < 0.45 → invalid
- test_depth_measurement_short: known displacement + retrace → correct depth %
- test_depth_measurement_long: inverse

Run: pytest tests/test_retrace.py -v
```

**VERIFY:**
```bash
pytest tests/test_retrace.py -v
```

---

### Step 16: FVG Engine (Module E)

**PROMPT:**
```
Read Section 9 Module E and Section 10.4 of KARIM_BUILD_SPEC_V4.md.

Create modules/fvg.py:

Class FVGEngine:
- __init__(config: dict)

- scan(candles: list[Candle], atr: float, instrument: str = "BTCUSDT") → list[FairValueGap]
  - Scan for 3-candle FVG formations
  - Bullish FVG: candle[i+2].low > candle[i].high → gap on candle[i+1]
  - Bearish FVG: candle[i+2].high < candle[i].low → gap on candle[i+1]
  - Filter: gap size must be > fvg_min_size_atr_multiple × ATR
  - For each FVG: compute quality using fvg_quality_score from scoring.py
  - Return list of new FairValueGap objects

- update_states(fvgs: list[FairValueGap], latest_candle: Candle, atr: float) → list[FairValueGap]
  - For each FVG:
    - If unmitigated and candle entered the FVG but didn't fill it → partially_mitigated
    - If candle traded through entire FVG → fully_mitigated
    - If candle broke through FVG with displacement (body > 1.5x avg) → inverted
  - Return updated list

- classify_zone(fvg: FairValueGap, swing_high: float, swing_low: float) → str
  - Range midpoint = (swing_high + swing_low) / 2
  - FVG midpoint above range midpoint → "premium"
  - FVG midpoint below range midpoint → "discount"
  - FVG midpoint within 2% of range midpoint → "equilibrium"

- detect_stacked(fvgs: list[FairValueGap]) → list[list[FairValueGap]]
  - Two FVGs are stacked if they overlap by fvg_stack_overlap_pct
  - Group overlapping FVGs into lists
  - Return groups of 2+

- get_active(fvgs: list[FairValueGap]) → list[FairValueGap]
  - Return only unmitigated + partially_mitigated

- cleanup_old(fvgs: list[FairValueGap], current_time: datetime, max_age_candles: int, candle_duration_minutes: int) → list[FairValueGap]
  - Remove FVGs older than max_age_candles × candle_duration

Create tests/test_fvg.py:
- test_bullish_fvg_detection: 3 candles with gap above → bullish FVG found
- test_bearish_fvg_detection: 3 candles with gap below → bearish FVG found
- test_no_fvg_overlap: candles overlap fully → no FVG
- test_fvg_too_small: tiny gap below ATR threshold → filtered out
- test_midpoint_calculation: verify CE is (top + bottom) / 2
- test_zone_premium: FVG in upper half of swing range → "premium"
- test_zone_discount: FVG in lower half → "discount"
- test_state_unmitigated: no price return → stays unmitigated
- test_state_partially_mitigated: price touches edge but doesn't fill → partially
- test_state_fully_mitigated: price goes through entire gap → fully
- test_state_inverted: strong displacement through gap → inverted
- test_stacked_detection: two overlapping FVGs → stacked group
- test_cleanup_old: FVG older than max age → removed
- test_quality_score: known inputs → correct score from formula

Run: pytest tests/test_fvg.py -v
```

**VERIFY:**
```bash
pytest tests/test_fvg.py -v
```

---

### Step 17: Market State Classifier (Layer 1)

**PROMPT:**
```
Read Section 8 Layer 1 of KARIM_BUILD_SPEC_V4.md.

Create modules/market_state.py:

Class MarketStateClassifier:
- __init__(config: dict, structure_engine: StructureEngine, liquidity_engine: LiquidityEngine)

- classify(candles_by_tf: dict[str, list[Candle]], knowledge_entries: list[KnowledgeEntry] = None) → tuple[str, str]
  - Returns (state, reasoning)
  - state is one of: trend_up, trend_down, range, distribution_after_sweep, accumulation_after_sweep, no_trade
  - reasoning is a natural language string explaining why
  
  Logic (from spec):
  1. Run StructureEngine.analyze on 4H closed candles → get structure
  2. Run StructureEngine.analyze on 1H closed candles → get LTF structure
  3. Compute ATR(14) on 4H. Compare to 20-period rolling average.
     If ATR < 0.8 × avg → return "no_trade", "Volatility too low"
  4. Classify based on 4H structure_sequence:
     - HH+HL dominant → "trend_up"
     - LH+LL dominant → "trend_down"
     - Check for sweep + failure patterns → distribution/accumulation
     - Price oscillating between levels → "range"
     - Conflicting → "no_trade"
  5. Apply KB bias entries (soft weight adjustment)
  6. Check for next liquidity target — if none → "no_trade"

Create tests/test_market_state.py:
- test_trend_up: 4H candles showing HH, HL, HH → "trend_up"
- test_trend_down: 4H candles showing LH, LL, LH → "trend_down"
- test_no_trade_low_volatility: ATR below threshold → "no_trade"
- test_no_trade_conflicting: mixed swings → "no_trade"
- test_range: price oscillating between 2 levels → "range"
- test_distribution: swept highs then failing → "distribution_after_sweep"
- test_accumulation: swept lows then failing → "accumulation_after_sweep"
- test_reasoning_string: verify reasoning includes key metrics
- test_kb_bias_adjustment: bias entry shifts classification

Run: pytest tests/test_market_state.py -v
```

**VERIFY:**
```bash
pytest tests/test_market_state.py -v
```

---

### Step 18: Setup Detector (Layer 2)

**PROMPT:**
```
Read Section 8 Layer 2 (all three setups) and Section 10.5 of KARIM_BUILD_SPEC_V4.md.

Create modules/setup_detector.py:

Import SetupSignal from models/schemas.py.

Class SetupDetector:
- __init__(config, structure_engine, liquidity_engine, displacement_engine, retrace_engine, fvg_engine)

- detect(market_state: str, candles_by_tf: dict, structure: StructureState, knowledge_entries: list = None) → list[SetupSignal]
  - If market_state == "no_trade" → return []
  - Check each setup for compatibility with market_state
  - Evaluate FBAD, Failed Reclaim, HTF Continuation
  - Return all signals that pass with combined_score >= combined_score_min(0.50)

- evaluate_fbad(market_state, candles_by_tf, structure, knowledge_entries) → SetupSignal | None
  - Check all 4 preconditions (P1-P4 from spec)
  - Check all 10 setup conditions (S1-S10 from spec)
  - Compute combined_score = disp(0.35) + retrace(0.40) + fvg(0.25)
  - If combined >= 0.50 → return SetupSignal with full details
  - Calculate entry, stop, TP1, TP2 prices
  - Build reasoning string

- evaluate_failed_reclaim(market_state, candles_by_tf, structure, knowledge_entries) → SetupSignal | None
  - Check all preconditions and conditions from Setup B spec
  - Same scoring formula

- evaluate_htf_continuation(market_state, candles_by_tf, structure, knowledge_entries) → SetupSignal | None
  - Check all preconditions and conditions from Setup C spec
  - Same scoring formula

Create tests/test_setup_detector.py:
- test_fbad_short_detected: construct candle sequence with sweep → displacement → weak retrace → signal generated
- test_fbad_long_detected: inverse sequence → long signal
- test_no_signal_no_trade_state: market_state="no_trade" → empty list
- test_no_signal_low_score: setup forms but combined < 0.50 → no signal
- test_compatibility_filter: bullish setup in bearish state → not evaluated
- test_stop_calculation: verify stop = displacement_high + buffer
- test_tp_calculation: verify TP1 at displacement origin
- test_reasoning_includes_scores: reasoning string contains all score components
- test_failed_reclaim_basic: construct failed reclaim sequence → signal
- test_htf_continuation_basic: strong trend + LTF setup → signal

Run: pytest tests/test_setup_detector.py -v
```

**VERIFY:**
```bash
pytest tests/test_setup_detector.py -v
```

🔒 **CHECKPOINT — PHASE 2 COMPLETE**
```bash
pytest tests/ -v --tb=short 2>&1 | grep -E "passed|failed"
# Expected: ~120+ tests passed, 0 failed
```

---

## PHASE 3: EXECUTION + RISK

---

### Step 19: Base Broker + Bybit (Paper)

**PROMPT:**
```
Read Sections 13.1 and 13.2 of KARIM_BUILD_SPEC_V4.md.

Create brokers/base_broker.py with the EXACT abstract interface from Section 13.1. Every method is async and abstract.

Create brokers/bybit_broker.py:
- Class BybitBroker(BaseBroker):
  - __init__(config: dict)
  - mode from config: "paper" | "testnet" | "live"
  
  Paper mode implementation:
  - _positions: dict[str, Position] (in-memory)
  - _orders: list[Order] (in-memory)
  - _balance: float (starts at allocated_capital)
  - _trade_history: list[dict]
  - _last_prices: dict[str, float]
  
  - open_long: creates Position with side="long", generates Fill, deducts margin from balance
  - open_short: creates Position with side="short", generates Fill
  - close_position: removes from _positions, adjusts balance by P&L
  - modify_stop: updates Position.stop_price
  - modify_tp: updates Position.tp_price
  - get_position: lookup from _positions
  - get_all_positions: return _positions
  - get_open_orders: filter _orders by status
  - has_stop_order: check if any order with type "stop_loss" exists for ticker
  - place_emergency_stop: create stop order immediately
  - cancel_all_orders: mark all orders for ticker as cancelled
  - get_balance: return _balance
  - get_price: return from _last_prices
  - ping: always True in paper mode
  
  Paper fill simulation:
  - fill_price = last_price + (paper_slippage_pct * direction)
  - direction: +1 for buys, -1 for sells
  - Generate unique fill_id

Create brokers/binance_broker.py:
- Same structure as Bybit, paper mode only initially
- Class BinanceBroker(BaseBroker): same paper implementation

Create tests/test_brokers.py:
- test_open_long_paper: open position → get_position returns it
- test_open_short_paper: same for shorts
- test_close_position: close → get_position returns None, balance adjusted
- test_partial_close: close 50% → position size halved, balance partially adjusted
- test_modify_stop: new stop → position.stop_price updated
- test_has_stop_order: after open_long with stop → True
- test_place_emergency_stop: → new stop order created
- test_get_balance_reflects_pnl: open at 100, close at 110 → balance increased
- test_cancel_all_orders: → all orders cancelled
- test_ping: → True
- test_fill_includes_slippage: fill_price != last_price when slippage > 0

Run: pytest tests/test_brokers.py -v
```

**VERIFY:**
```bash
pytest tests/test_brokers.py -v
```

---

### Step 20: Risk Governor

**PROMPT:**
```
Read Section 8 Layer 4 of KARIM_BUILD_SPEC_V4.md.

Create execution/risk.py:

Class RiskGovernor:
- __init__(config, session_manager, event_calendar)

- check_all(state: TradingState, signal: SetupSignal, utc_now: datetime) → tuple[bool, str, dict]
  - Returns (allowed, reason, check_results)
  - check_results = {"R1_session": True, "R2_halt": True, ...} for all 12 checks
  - Implements ALL 12 checks from the spec:
    R1: session_manager.is_trading_allowed(utc_now)
    R2: event_calendar.is_halted(utc_now)
    R3: state.daily_pnl > -max_daily_drawdown_pct
    R4: state.consecutive_losses < max_consecutive_losses
    R5: state.cooldown_until is None or utc_now > cooldown_until
    R6: signal.instrument not in state.open_positions
    R7: abs(signal.entry_price - signal.stop_price) / signal.entry_price <= max_stop_distance_pct
    R8: state.current_spread.get(instrument, 0) <= max_spread_pct
    R9: fresh setup check (compare to last trade)
    R10: state.data_feed_healthy
    R11: state.exchange_connected
    R12: last reconcile within 5 minutes
  - If ANY fails: return (False, failure_reason, results)
  - If ALL pass: return (True, "all_checks_passed", results)

- calculate_position_size(capital, risk_pct, entry, stop, leverage, max_leverage) → PositionSize
  - EXACT formula from Section 8 Layer 4 of spec
  - Returns PositionSize dataclass

- record_result(state: TradingState, pnl: float, is_win: bool) → None
  - Updates daily_pnl
  - If loss: increment consecutive_losses. If >= max: set cooldown_until = now + cooldown_minutes
  - If win: reset consecutive_losses to 0

Create tests/test_risk.py:
- For EACH of the 12 checks, create a test that:
  a. Sets up state where ONLY that check fails
  b. Verifies check_all returns (False, correct_reason)
- test_all_pass: everything OK → (True, "all_checks_passed")
- test_position_sizing: known values → verify coins, notional, risk, leverage match manual calc
- test_position_sizing_capped: when notional > capital*leverage → capped
- test_record_win: resets consecutive_losses
- test_record_loss: increments consecutive_losses
- test_cooldown_activated: after max losses → cooldown_until set
- test_daily_pnl_tracks: record 3 trades → daily_pnl = sum

Run: pytest tests/test_risk.py -v
```

**VERIFY:**
```bash
pytest tests/test_risk.py -v
# Should have at least 18 tests (12 individual checks + 6 other tests)
```

---

### Step 21: Execution Engine

**PROMPT:**
```
Read Section 8 Layer 3 of KARIM_BUILD_SPEC_V4.md.

Create execution/executor.py:

Class ExecutionEngine:
- __init__(config, primary_broker: BaseBroker, fallback_broker: BaseBroker, alert_dispatcher)

- async execute(signal: SetupSignal, position_size: PositionSize, state: TradingState) → Fill | None
  - Follows the EXACT 16-step execution flow from Section 8 Layer 3:
  1. Verify confirmation candle closed through trigger
  2. Get current price
  3. Check slippage → ABORT if exceeded
  4. Check extended move → ABORT if exceeded  
  5. Submit to primary broker
  6. If fails → try fallback
  7. If both fail → ABORT, log, alert
  8. On fill → IMMEDIATELY place stop on exchange
  9. If stop fails → EMERGENCY CLOSE, alert CRITICAL
  10. Place TP orders
  11. Create Position in state
  12. Log and alert

Each abort/failure path must log the reason and return None.
Every alert uses alert_dispatcher.send() with appropriate level.

Create tests/test_execution.py:
- test_successful_execution: signal + broker works → Fill returned, position in state
- test_slippage_abort: current price too far from trigger → None, logged
- test_extended_move_abort: price moved 2x ATR past trigger → None
- test_primary_fails_fallback_succeeds: primary raises, fallback works → Fill from fallback
- test_both_fail: both brokers raise → None, CRITICAL alert
- test_stop_placed_immediately: after fill, verify broker.has_stop_order → True
- test_stop_failure_emergency_close: mock stop failure → close_position called, CRITICAL alert

Run: pytest tests/test_execution.py -v
```

**VERIFY:**
```bash
pytest tests/test_execution.py -v
```

---

### Step 22: Trade Manager

**PROMPT:**
```
Read Section 9 Module F (trade management states and trailing stop) of KARIM_BUILD_SPEC_V4.md.

Create execution/trade_manager.py:

Class TradeManager:
- __init__(config, broker, alert_dispatcher, structure_engine)

- async monitor_position(position: Position, signal: SetupSignal, state: TradingState) → TradeLog
  - Runs continuously while position is open (checks every 5 seconds)
  - On each check:
    1. Get latest price
    2. Check if stop was hit → exit, log
    3. Check if TP1 hit → close 50%, move stop to BE + offset, change state to "tp1_hit"
    4. Check if TP2 hit → close remainder, log
    5. Check invalidation conditions (from Setup A/B/C spec):
       - 5m close past displacement extreme
       - 2 consecutive strong closes against direction
       - HTF bias change
    6. Check time stop: trade duration > max_trade_duration → exit
    7. If state is "tp1_hit" or "trailing": update trailing stop
  - Returns completed TradeLog

- async update_trailing_stop(position, candles, config)
  - EXACT trailing stop logic from Section 9 Module F
  - For longs: trail to most recent swing low - ATR buffer
  - For shorts: trail to most recent swing high + ATR buffer
  - Never trail wider (stops only move IN your favor)
  - Minimum distance: 0.5x ATR from current price
  - If new stop is better: modify on exchange

- check_invalidation(position, signal, latest_5m_candles, current_htf_bias) → tuple[bool, str]
  - Returns (True, reason) if invalidated

Create tests/test_trade_manager.py:
- test_tp1_hit: price reaches TP1 → 50% closed, stop moved to BE
- test_tp2_hit: price reaches TP2 → fully closed, TradeLog with positive P&L
- test_stopped_out: price hits stop → fully closed, TradeLog with negative P&L
- test_invalidation_displacement_exceeded: 5m closes past displacement extreme → exit
- test_invalidation_strong_closes: 2 strong closes against direction → exit
- test_time_stop: trade open > max duration → exit
- test_trailing_stop_short: after TP1, new swing high forms → stop trails to swing + buffer
- test_trailing_stop_never_widens: trail can only tighten, never widen
- test_trailing_min_distance: trail won't go tighter than 0.5x ATR

Run: pytest tests/test_trade_manager.py -v
```

**VERIFY:**
```bash
pytest tests/test_trade_manager.py -v
```

---

### Step 23: Reconciliation + Recovery

**PROMPT:**
```
Read Section 15 of KARIM_BUILD_SPEC_V4.md.

Create execution/reconciliation.py:
- async reconcile_positions(state, broker, alert_dispatcher)
  - EXACT logic from Section 15.2
  - Query exchange, compare to internal, handle 3 mismatch cases
  - Update state.last_reconcile_time on every run

Create core/recovery.py:
- async startup_recovery(config, broker, candle_store, state, alert_dispatcher, binance_rest)
  - EXACT sequence from Section 15.1
  - Steps 1-7: load state, connect exchange, check positions, handle mismatches, backfill candles

Create tests/test_reconciliation.py:
- test_orphaned_position: exchange has position, internal doesn't → loaded, emergency stop placed, CRITICAL alert
- test_closed_while_offline: internal has position, exchange doesn't → trade history queried, P&L updated
- test_size_mismatch: both exist but different sizes → internal corrected to match exchange
- test_clean_reconciliation: both match → no changes

Create tests/test_recovery.py:
- test_fresh_start: no saved state, no exchange positions → clean start
- test_recovery_with_position: saved state has position, exchange confirms → loaded
- test_recovery_orphan: exchange has position not in saved state → handled
- test_candle_backfill: candle store empty → REST backfill called

Run: pytest tests/test_reconciliation.py tests/test_recovery.py -v
```

**VERIFY:**
```bash
pytest tests/test_reconciliation.py tests/test_recovery.py -v
```

🔒 **CHECKPOINT — PHASE 3 COMPLETE**
```bash
pytest tests/ -v --tb=short 2>&1 | grep -E "passed|failed"
# Expected: ~180+ tests passed, 0 failed
```

---

## PHASE 4: CHAT + ALERTS

---

### Step 24: Knowledge Base

**PROMPT:**
```
Read Section 4.4 of KARIM_BUILD_SPEC_V4.md.

Create core/knowledge_base.py:

Class KnowledgeBase:
- __init__(db_path: str)
- async init() → None (create table if not exists)
- _next_id() → str: returns "kb-{N:04d}" where N is max existing + 1
- async add(entry: KnowledgeEntry) → str (returns assigned ID)
- async get(id: str) → KnowledgeEntry | None
- async get_all(active_only: bool = True) → list[KnowledgeEntry]
- async get_by_category(category: str, active_only: bool = True) → list[KnowledgeEntry]
- async get_levels(instrument: str = None) → list[KnowledgeEntry]
- async get_rules(layer: str = None) → list[KnowledgeEntry]
- async deactivate(id: str) → bool
- async delete(id: str) → bool
- async update_reference(id: str) → None (increment times_referenced, update last_referenced)
- async check_expiry() → int (deactivate expired entries, return count)

Create tests/test_knowledge_base.py:
- test_add_and_get: add entry → get by ID → matches
- test_auto_id: first entry → "kb-0001", second → "kb-0002"
- test_get_all_active_only: add 3, deactivate 1 → get_all returns 2
- test_get_by_category: add level + rule → get_by_category("level") returns 1
- test_get_levels: add level entries → get_levels returns them
- test_get_levels_instrument_filter: add BTC + ETH levels → filter by BTC → only BTC
- test_get_rules_layer_filter: add layer1 + layer2 rules → filter by layer2 → only layer2
- test_deactivate: deactivate → get_all active_only=True skips it
- test_expiry_check: add entry with past expires_at → check_expiry → deactivated
- test_reference_counting: add, reference 3x → times_referenced=3
- test_persistence: add, close DB, reopen → data still there

Run: pytest tests/test_knowledge_base.py -v
```

**VERIFY:**
```bash
pytest tests/test_knowledge_base.py -v
```

---

### Step 25: Chat Commands

**PROMPT:**
```
Read Section 4.3 of KARIM_BUILD_SPEC_V4.md.

Create chat/commands.py:

Class CommandParser:
- __init__(state: TradingState, knowledge_base: KnowledgeBase, config: dict, trade_log_db, risk_governor)

- async process(message: str) → str
  - If message starts with "/": parse as structured command
  - If not: pass to responder as free-form (for now, return "Free-form not yet implemented")
  - Return response string

Implement EVERY command from the table in Section 4.3:

- handle_status(state) → str: format market_state, position, session, risk, mode
- handle_why(trade_id, db) → str: query trade_log, return full reasoning chain
- handle_state(state) → str: Layer 1 output with all inputs
- handle_levels(state) → str: all liquidity levels + active FVGs formatted
- handle_fvgs(state) → str: active FVGs with details
- handle_risk(state) → str: daily P&L, losses, cooldown
- handle_config(param, value, config) → str: validate, update, persist, confirm
- handle_halt(state, broker) → str: set halted, close positions, confirm
- handle_resume(state) → str: unset halted, confirm
- handle_teach(args, knowledge_base) → str: parse input, create KnowledgeEntry, add, confirm with ID
  - Parse: "/teach level 85000 major_support" → category=level, price=85000, level_type=major_support
  - Parse: "/teach rule layer2 require RSI divergence before short" → category=rule, applies_to_layer=layer2
  - Parse: "/teach avoid 85000-86000 chop zone" → category=avoid, price=85000, price_upper=86000
  - Parse: "/teach bias bearish distributing from 88k" → category=bias
  - Parse: "/teach pattern 3 equal highs = sweep target" → category=pattern
- handle_forget(kb_id, knowledge_base) → str: deactivate, confirm
- handle_knowledge(knowledge_base) → str: list all active entries
- handle_history(n, db) → str: last N trade logs summarized
- handle_explain(state, modules) → str: full natural language explanation of current thinking
- handle_performance(db) → str: compute winrate, avg R, PF, Sharpe, total P&L
- handle_reconcile(reconciliation_func) → str: trigger, report result
- handle_alerts(on_off, config) → str: toggle, confirm
- handle_help() → str: list all commands with descriptions
- handle_position(state) → str: detailed view of current position

Create tests/test_chat_commands.py:
- test_status: mock state → returns formatted string with key info
- test_teach_level: "/teach level 85000 major_support" → KB entry created, confirmed
- test_teach_rule: "/teach rule layer2 require RSI divergence" → correct parsing
- test_teach_avoid: "/teach avoid 85000-86000 chop zone" → price + price_upper set
- test_teach_bias: "/teach bias bearish distributing" → category=bias
- test_teach_pattern: "/teach pattern 3 equal highs" → category=pattern
- test_forget: "/forget kb-0001" → deactivated, confirmed
- test_config_update: "/config leverage 3" → config updated
- test_halt: mock broker → halted flag set, positions closed
- test_resume: → halted flag cleared
- test_history: mock DB with 5 trades → last 3 returned when n=3
- test_help: returns list of all commands
- test_unknown_command: "/xyz" → helpful error message

Run: pytest tests/test_chat_commands.py -v
```

**VERIFY:**
```bash
pytest tests/test_chat_commands.py -v
```

---

### Step 26: Alerts

**PROMPT:**
```
Read Section 16 of KARIM_BUILD_SPEC_V4.md.

Create alerts/dispatcher.py:
- Class AlertDispatcher with async queue, send method, dispatcher_loop
- Routes to channels based on min_level config

Create alerts/telegram_bot.py:
- Class TelegramChannel:
  - __init__(config): reads bot_token and chat_id from config
  - should_send(level) → bool: compare level to min_level
  - async send(level, title, message): POST to Telegram API using httpx
  - Format with Markdown: bold title, level emoji, message body

Create alerts/discord_webhook.py:
- Class DiscordChannel:
  - Same pattern as Telegram
  - POST to webhook URL as embed with color coding

Create tests/test_alerts.py:
- test_dispatcher_routes_to_telegram: send INFO → telegram receives
- test_dispatcher_filters_by_level: discord min=WARNING, send INFO → discord does NOT receive
- test_critical_always_sent: send CRITICAL → all channels receive regardless of min_level
- test_send_failure_doesnt_crash: mock HTTP failure → no exception raised, error logged

Use mock/patch for HTTP calls — do NOT make real API calls in tests.

Run: pytest tests/test_alerts.py -v
```

**VERIFY:**
```bash
pytest tests/test_alerts.py -v
```

---

### Step 27: Reasoning Chain Builder

**PROMPT:**
```
Create logging/reasoning.py:

Class ReasoningBuilder:
- __init__()
- build_reasoning(market_state, structure, sweep, displacement, retrace, fvg, risk_result, signal, knowledge_refs) → str
  - Generates a natural language paragraph explaining the full decision process
  - Example output:
    "At 14:35 UTC, I classified BTCUSDT as distribution_after_sweep on the 4H. The 4H structure shows LH at 87,800 → LL at 85,900 → LH at 87,500 (bearish sequence). ATR(14) is 342, which is 1.2x the 20-period average — sufficient volatility. Price swept the 87,500 swing high (exceeding by 0.12%) at 14:15 UTC and closed back below within 2 candles. Displacement was bearish: strength 0.72 (ATR multiple 2.1, body ratio 0.81, overlap 0.08, volume expansion 1.6x, 3 candles). The first retrace reached 50.2% depth with quality 0.61 (overlap 0.68, body ratio 0.45, volume contraction 0.55, EMA rejection at 21 EMA, reclaim failure confirmed). A bearish FVG (quality 0.78) exists at 87,100-87,350 in the premium zone, unmitigated, preceded by sweep and structure break. Combined score: 0.68 (disp 0.35×0.72 + retrace 0.40×0.61 + fvg 0.25×0.78). All risk checks passed. Entry SHORT on 5m bearish close below retrace structure low at 87,050. Stop at 87,550. TP1 at 86,800. TP2 at 85,800. Risk: $2.50 (0.5%). Knowledge base level kb-0012 (85,000 major support) noted as potential deeper target."

Create logging/trade_log.py:
- Class TradeLogWriter:
  - __init__(db_path: str)
  - async write(log: TradeLog) → None (insert into trade_log table)
  - async get(trade_id: str) → TradeLog | None
  - async get_recent(n: int) → list[TradeLog]
  - async get_all() → list[TradeLog]
  - async get_performance_metrics() → dict (winrate, avg_r, pf, sharpe, total_pnl, etc.)

No separate tests needed for this step — tested through integration.

Run: python -c "from logging.reasoning import ReasoningBuilder; print('OK')"
Run: python -c "from logging.trade_log import TradeLogWriter; print('OK')"
```

---

### Step 28: Web Server + UI

**PROMPT:**
```
Read Sections 4.1 of KARIM_BUILD_SPEC_V4.md.

Create chat/server.py:
- FastAPI application
- Serves static files from chat/static/
- WebSocket /ws/chat: receives messages, passes to CommandParser, returns responses
- WebSocket /ws/dashboard: pushes state.to_dict() every 2 seconds
- All REST endpoints from Section 4.1.3:
  GET /, /api/status, /api/trades, /api/trades/{id}, /api/levels, /api/fvgs, /api/config, /api/performance, /api/knowledge, /api/health
  POST /api/config, /api/knowledge, /api/halt, /api/resume, /api/reconcile
  DELETE /api/knowledge/{id}

Create chat/responder.py:
- Class Responder: wraps CommandParser output with formatting for web/CLI display
- For /explain: builds narrative from ReasoningBuilder

Create chat/cli.py:
- Simple async REPL that connects to ws://localhost:{port}/ws/chat
- Input loop: read line → send via WebSocket → print response
- Ctrl+C to exit

Create chat/static/index.html:
- Layout from Section 4.1.1 (4-panel design)
- Chat panel (left): message input, conversation scroll
- Dashboard (right): market state, session, P&L, position
- FVG/Levels panel: active FVGs with badges
- Trade log (bottom): expandable rows

Create chat/static/app.js:
- Connect to /ws/chat and /ws/dashboard
- Handle message send/receive
- Update dashboard on state_update messages
- Format trade logs
- Handle /teach, /halt, etc. through chat

Create chat/static/style.css:
- Dark theme (trading UI style)
- Grid layout matching the wireframe
- Responsive for mobile
- Color coding: green for bullish/profit, red for bearish/loss
- Status badges for FVG states

This is a visual component — do NOT write automated tests for the UI. 
But DO verify: python -c "from chat.server import app; print('FastAPI app created')"
```

**VERIFY:**
```bash
python -c "from chat.server import app; print('FastAPI app created')"
# Then manually: 
# Terminal 1: cd ~/karim && uvicorn chat.server:app --port 7777
# Browser: http://localhost:7777 — verify page loads
# Kill server after verification
```

🔒 **CHECKPOINT — PHASE 4 COMPLETE**
```bash
pytest tests/ -v --tb=short 2>&1 | grep -E "passed|failed"
# Expected: ~210+ tests passed, 0 failed
```

---

## PHASE 5: BACKTESTING

---

### Step 29: Backtest Engine

**PROMPT:**
```
Read Section 17 of KARIM_BUILD_SPEC_V4.md.

Create backtest/data_loader.py:
- async fetch_historical(symbol, interval, start_date, end_date, db_path) → list[Candle]
  - Uses binance_rest fetch_historical_klines
  - Caches in SQLite candles table to avoid re-downloading
  - Handles pagination (1000 candles per request)
  - Returns all candles for the requested range

Create backtest/replay_engine.py:
- Class ReplayEngine:
  - __init__(modules_dict, config)
  - Uses SAME module instances as live (StructureEngine, etc.)
  - async run(candles_by_tf: dict) → BacktestResult
  - Feeds candles one-at-a-time through pipeline
  - Multi-TF sync: when processing 5m candle at time T, only use 1H/4H candles closed before T
  - No look-ahead bias

Create backtest/paper_executor.py:
- Class BacktestExecutor:
  - Simulates fills: entry = close + slippage × direction
  - Intra-candle stop/TP check: if both within candle HL range, stop hits first (worst case)
  - Tracks simulated balance and positions

Create backtest/result_aggregator.py:
- Compute ALL BacktestResult metrics from Section 17.5
- Including Sharpe ratio: (mean daily return / std daily return) × sqrt(365)
- Including max drawdown: peak-to-trough equity
- Including equity curve: list of (time, equity)

Create backtest/report.py:
- Console output: summary table
- JSON output: serialized BacktestResult to file
- Optional: simple HTML with equity curve chart

Create tests/test_backtest.py:
- test_replay_no_lookahead: at candle N, verify candle N+1 is not visible
- test_paper_fill_slippage: fill price includes slippage
- test_intrabar_stop_priority: when stop and TP both in candle range → stop hits first
- test_result_aggregator_metrics: known trades → correct winrate, PF, max DD
- test_sharpe_calculation: known returns → correct Sharpe
- test_equity_curve: known trades → curve matches manual computation

Run: pytest tests/test_backtest.py -v
```

**VERIFY:**
```bash
pytest tests/test_backtest.py -v
```

---

### Step 30: Run FBAD Backtest

**PROMPT:**
```
Create a backtest runner script: backtest/run.py

This script:
1. Loads config from config.yaml
2. Initializes all modules (same as live would)
3. Downloads 180 days of BTCUSDT historical klines (1m, 5m, 15m, 1H, 4H) from Binance REST API
4. If download is too large, start with 30 days and note that 180 days is needed later
5. Runs the FBAD backtest through ReplayEngine
6. Outputs BacktestResult to console and saves to backtest/results/fbad_btcusdt.json
7. Checks against minimum thresholds from Section 17.6:
   - Winrate > 45%
   - Profit Factor > 1.3
   - Max Drawdown < 10%
   - At least 30 trades (for 180 days; proportionally less for shorter periods)
8. Reports honestly which thresholds were met and which were not

CRITICAL:
- Do NOT fake results
- If Binance API is unreachable (network restrictions), print that clearly and skip
- If data downloads partially, use what you have
- Report exact numbers

Usage: python -m backtest.run --setup FBAD --symbol BTCUSDT --days 180
```

**VERIFY:**
```bash
python -m backtest.run --setup FBAD --symbol BTCUSDT --days 30 2>&1 | head -30
# Should show download progress and results (or clear error about network)
```

🔒 **MANUAL CHECK:** If backtest ran, review the results. Are trade counts reasonable? Is winrate realistic (not 0% or 100%)? Do the reasoning chains make sense?

---

## PHASE 6: INTEGRATION

---

### Step 31: Main Engine Loop

**PROMPT:**
```
Read Sections 3.1 and 3.3 of KARIM_BUILD_SPEC_V4.md.

Create core/engine.py:

Class TradingEngine:
- __init__(config, modules, state, candle_store, brokers, risk_governor, alert_dispatcher, knowledge_base)

- async run() → None
  - Main loop: awaits new_candle_5m event
  - On each cycle:
    1. Check watchdog health → skip if unhealthy
    2. Check session → skip if blocked, log reason
    3. Check event calendar → skip if halted, log reason
    4. Check knowledge_base.check_expiry()
    5. Get latest closed candles from store (all TFs)
    6. Verify multi-TF sync: all TFs have fresh closed candles
    7. Run Layer 1 → get market_state + reasoning
    8. Update state.market_state
    9. If no_trade → log (signal_generated=False, skip_reason=market_state) and continue
    10. Run Layer 2 → get list of SetupSignals
    11. For each signal:
        a. Run risk_governor.check_all → if blocked, log signal with skip_reason
        b. Calculate position_size
        c. If mode == "signal_only": log signal with trade_taken=False, alert, continue
        d. If mode == "paper" or "live": run executor.execute
        e. If filled: create TradeLog, start trade_manager task, alert
    12. Update FVG states with latest candle
    13. Persist state

Create main.py:
- Entry point
- Loads config, creates all modules, initializes DB
- Runs startup recovery
- Starts all 8 async tasks from Section 3.1
- Handles graceful shutdown (SIGINT/SIGTERM):
  - If position open and halt_on_shutdown=True: close positions
  - Persist state
  - Disconnect all
  - Print shutdown summary
- Startup banner: mode, instruments, capital, session status, next event

Create tests/test_integration.py:
- test_full_pipeline: feed mock candles → verify Layer 1 runs, Layer 2 evaluates, signals logged
- test_session_blocking: set time to 10:00 UTC → engine skips with london_only_blocked
- test_event_halt: add FOMC event in 10 min → engine halts
- test_risk_blocking: daily_pnl at -1.5% → risk blocks
- test_signal_only_mode: signal generated → logged but NOT executed
- test_no_trade_state: Layer 1 returns no_trade → Layer 2 not called
- test_kb_level_influences: taught level → appears in Module B output during pipeline
- test_fvg_state_update: FVGs updated on each cycle

Run: pytest tests/test_integration.py -v
```

**VERIFY:**
```bash
pytest tests/test_integration.py -v
pytest tests/ -v --tb=short 2>&1 | grep -E "passed|failed"
# Expected: ~230+ tests passed, 0 failed
```

🔒 **FINAL CHECKPOINT**
```bash
# Start Karim
cd ~/karim && source venv/bin/activate
python main.py &
sleep 10

# Test endpoints
curl -s http://localhost:7777/api/status | python -m json.tool | head -20
curl -s http://localhost:7777/api/health | python -m json.tool

# Test chat
curl -s -X POST http://localhost:7777/api/halt
curl -s http://localhost:7777/api/status | grep halted
curl -s -X POST http://localhost:7777/api/resume

# Open browser: http://localhost:7777 — verify UI renders

# Kill
kill %1
```

---

## PHASE 7: DEPLOYMENT

### Step 32: Signal-Only Mode

**Do this yourself:**
```bash
cd ~/karim && source venv/bin/activate
python main.py
# Open http://localhost:7777 in browser
# Type /status, /explain, /levels
# Monitor signals as they appear
# Goal: review 50+ signals
```

### Step 33: Paper Mode
```bash
# Via chat: /config mode paper
# Or edit config.yaml and restart
# Run for 2+ weeks
# Daily: /performance, /history 20
```

### Step 34: Optional Alfred Bridge
```
Only if needed. Read spec Section 2.2. 
Build bridge/alfred_adapter.py.
```

---

## TROUBLESHOOTING QUICK REFERENCE

| Problem | Diagnosis | Fix |
|---------|-----------|-----|
| Import error | Missing module | Check __init__.py exists in that directory |
| Test fails after code change | Regression | `pytest tests/ -v --tb=long` — read full traceback |
| WebSocket won't connect | Network issue | `curl https://api.binance.com/api/v3/ping` — check connectivity |
| No signals firing | Market state = no_trade | `/state` — check ATR, structure, volatility |
| Chat not loading | Port blocked | `curl localhost:7777/api/status` — if fails, server not running |
| DB locked | Concurrent access | Should not happen with async/single-loop. Check for thread usage. |
| Position mismatch | Crash recovery | `/reconcile` — forces check against exchange |
| Score always 0 | Formula issue | Check scoring.py against Section 10 formulas |
| Session wrong | Time boundary | Check UTC time. Verify session_manager against Section 6.1 table. |

---

## END OF BUILD PLAYBOOK V2

**34 steps. ~230+ tests. One module per prompt.**
**Follow in order. Verify each gate. Fix before advancing.**
**This playbook + KARIM_BUILD_SPEC_V4.md = complete build package.**

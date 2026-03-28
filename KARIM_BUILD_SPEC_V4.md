# KARIM — Standalone Market Structure Decision Engine
## Complete Production Build Specification for Claude Code
### Independent Trading System | Optionally Integrable with Stratton Oakmont / Alfred
### Date: 2026-03-24 | Version 4.0 — FINAL PRODUCTION GRADE
### Status: FINAL — READY FOR BUILD

---

## TABLE OF CONTENTS

1. Critical Build Rules
2. System Architecture
3. Concurrency Model
4. Chat Interface + Knowledge Base
5. Agent Identity and Purpose
6. Trading Rules (Sessions, Halts, Leverage)
7. Data Architecture (WebSocket, REST, Sync, Staleness)
8. Thinking Architecture — The Four Layers
9. Strategy Modules (A through G — Full Detail)
10. Composite Score Formulas
11. No-Trade Filters
12. Timeframe Architecture
13. Exchange Broker Adapters (Full API Spec)
14. Error Handling Philosophy
15. Crash Recovery + Position Reconciliation
16. Alerting and Notifications
17. Backtesting Engine
18. Logging and Trade Journal
19. Database Schema (Full SQLite DDL)
20. Configurable Inputs (Complete YAML)
21. Directory Structure
22. Build Order
23. Phased Rollout
24. Capital Allocation
25. Acceptance Criteria

---

## 1. CRITICAL BUILD RULES — READ BEFORE ANY CODE

1. **NEVER fabricate, hallucinate, or fake ANY data.** All pricing must come from live APIs. All backtest results must use real historical data. If data is unavailable, say so explicitly — do not approximate or simulate.
2. **Reference MOTHER_FAULT_LOG.md before every coding session.** All 16+ prevention rules apply.
3. **RULE-001**: Read this ENTIRE spec before writing a single line of code. The document is long because every omission becomes a production bug when money is on the line.
4. **RULE-002**: After completing any phase, audit every checklist item line-by-line against this spec.
5. **RULE-008**: If deviating from this spec, flag it explicitly and get approval before proceeding.
6. **RULE-012**: Zero fabrication. Period.
7. **RULE-013**: Always confer with the user before major architectural decisions.
8. **No hallucinated trade signals.** If market data is stale, unavailable, or suspicious — Karim does NOT trade. He waits.
9. **This agent handles real money on leverage.** Every line of code must reflect that gravity.
10. **This is a STANDALONE system.** It does NOT depend on Alfred, Stratton Oakmont, or any other codebase.
11. **Fail safe, not fail open.** When in doubt — close positions, halt trading, alert the user. Never assume things are fine.
12. **Stops go on the EXCHANGE, not locally.** If Karim crashes with a leveraged position and no exchange-side stop, that is a critical system failure. Every position must have a stop order living on the exchange within 1 second of fill.
13. **Only use CLOSED candles for decisions.** The current in-progress candle is used only for real-time sweep wick detection. All structure analysis, displacement measurement, retrace evaluation, FVG detection, and entry confirmation use closed candles exclusively.

---

## 2. SYSTEM ARCHITECTURE — STANDALONE WITH OPTIONAL ALFRED BRIDGE

### 2.1 Standalone First

Karim is a fully independent trading system with:
- His own Python 3.11+ project, virtual environment, entry point (`main.py`)
- His own Binance data feeds (WebSocket + REST) — not shared with any other project
- His own Bybit broker adapter (primary) and Binance Futures adapter (fallback)
- His own risk engine, SQLite database, structured logging, and alerting system
- His own web-based chat interface (primary) and CLI chat (backup)
- His own backtesting engine using identical analysis code as live trading
- His own separate bankroll — completely independent from the $1K Stratton Oakmont fund
- His own Telegram/Discord notification channels

### 2.2 Optional Alfred Bridge (Plugin — Build Last)

A separate module in `bridge/alfred_adapter.py` can optionally:
- Register Karim as `karim_004` in Alfred's agent registry
- Convert Karim's `SetupSignal` into Alfred's `TradeProposal` format
- Feed P&L into Alfred's dashboard
- Accept capital allocation from Alfred

**This is a plugin. Karim runs without it. It has zero imports from the Stratton Oakmont codebase.**

---

## 3. CONCURRENCY MODEL — asyncio SINGLE EVENT LOOP

The entire system runs on a single Python asyncio event loop. This is mandatory — no threading for trading logic.

### 3.1 Task Architecture

```
main.py → asyncio.run(main())
│
├── Task 1: WebSocketManager
│   ├── Binance kline streams (1m, 5m, 15m)
│   ├── Binance ticker stream
│   ├── Binance bookTicker stream
│   ├── Bybit private stream (position updates, fills) — when in live mode
│   └── Auto-reconnect with exponential backoff
│
├── Task 2: RESTPoller
│   ├── Binance 1H/4H klines (every 60 seconds)
│   ├── Binance funding rate (every 8 hours)
│   ├── Binance open interest (every 60 seconds)
│   └── Economic calendar refresh (every 24 hours)
│
├── Task 3: TradingEngine
│   ├── Triggered on every new CLOSED 5m candle from WebSocket
│   ├── Runs Layer 1 → Layer 2 → Layer 3 → Layer 4 pipeline
│   ├── Single writer to TradingState (except position fields)
│   └── Emits signals/trades to logger and alert dispatcher
│
├── Task 4: TradeManager
│   ├── Monitors open positions continuously (every 5 seconds)
│   ├── Checks stops, TPs, invalidation conditions, time stops
│   ├── Manages partial closes and trailing stops
│   └── Writes to TradingState position fields only
│
├── Task 5: ReconciliationLoop
│   ├── Every 60 seconds: compare exchange state vs internal state
│   ├── Uses asyncio.Lock for writing corrections
│   └── Alerts on mismatches
│
├── Task 6: Watchdog
│   ├── Every 10 seconds: health checks
│   ├── WebSocket freshness, exchange ping, candle store freshness
│   └── 3 consecutive failures → halt + alert
│
├── Task 7: FastAPIServer
│   ├── HTTP endpoints for dashboard data
│   ├── WebSocket endpoint for real-time chat
│   ├── WebSocket endpoint for dashboard push updates
│   └── Serves static web UI files
│
└── Task 8: AlertDispatcher
    ├── Async queue of alert messages
    ├── Routes to Telegram, Discord, WebUI based on config
    └── Fire-and-forget (never blocks trading engine)
```

### 3.2 Shared State Rules

| Writer | What it writes | Lock needed? |
|--------|---------------|-------------|
| TradingEngine (Task 3) | market_state, daily_pnl, consecutive_losses, cooldown, active_fvgs, liquidity_levels | No — single writer |
| TradeManager (Task 4) | open_positions, position stop/TP levels, position state | No — dedicated fields |
| ReconciliationLoop (Task 5) | Emergency position corrections | YES — `asyncio.Lock` |
| WebSocketManager (Task 1) | current_prices, current_spread, candle_store | No — dedicated fields |
| All readers (Tasks 6, 7, 8) | Read-only access to TradingState | No |

### 3.3 Event Flow: New Candle → Decision

```
1. Binance WebSocket receives kline message with is_closed=true
2. WebSocketManager parses → Candle dataclass → adds to candle_store
3. WebSocketManager sets event: new_candle_5m.set()
4. TradingEngine awaits new_candle_5m.wait()
5. TradingEngine clears event, begins pipeline
6. Pipeline runs Layer 1 → 2 → 3 → 4
7. If signal + risk approved: ExecutionEngine places orders
8. TradeManager picks up new position, begins monitoring
```

The `asyncio.Event` pattern ensures the engine processes exactly once per closed candle, never skips, never double-processes.

---

## 4. CHAT INTERFACE + KNOWLEDGE BASE

### 4.1 Web UI (Primary)

**Framework:** FastAPI backend + vanilla HTML/CSS/JS frontend (no React, no build step)
**Port:** Configurable, default 7777
**Host:** 0.0.0.0 (accessible from local network)
**Remote access:** User sets up Tailscale, ngrok, or Cloudflare tunnel externally

#### 4.1.1 Web UI Layout

```
┌─────────────────────────────────────────────────────────────────┐
│ KARIM — Market Structure Decision Engine          [SIGNAL_ONLY] │
│ Session: US_SESSION | BTC: $87,245 | Bias: BEARISH | P&L: +$23 │
├───────────────────────────────────┬─────────────────────────────┤
│                                   │ DASHBOARD                   │
│  CHAT                             │                             │
│                                   │ Market State: distribution  │
│  [Karim] Started in signal_only   │ HTF Bias: bearish (4H LH)  │
│  mode. Monitoring BTCUSDT.        │ LTF Bias: bearish (15m LL) │
│                                   │ ATR: 342 (1.2x avg)        │
│  [You] /explain                   │ Session: US (active)        │
│                                   │ Next Event: FOMC in 4h 23m │
│  [Karim] Right now I classify     │ Daily P&L: +$23.40 (0.8%)  │
│  BTCUSDT as distribution_after_   │ Trades Today: 2W / 1L      │
│  sweep on the 4H. Price swept     │ Consecutive Losses: 0      │
│  the 87,500 swing high at 14:30   │ Cooldown: inactive         │
│  and displaced bearishly breaking │ Position: FLAT              │
│  86,800. Displacement strength:   │                             │
│  0.72. First retrace underway —   │─────────────────────────────│
│  overlapping candles, declining   │ ACTIVE FVGs                 │
│  volume, sitting at 50% fib.     │                             │
│  Retrace quality: 0.61.          │ Bearish FVG 87,100-87,350  │
│  Watching for LTF confirmation.   │  ├ TF: 15m | Score: 0.78   │
│                                   │  ├ State: unmitigated       │
│  [You] /levels                    │  └ Zone: premium ✓          │
│                                   │                             │
│  [Karim] Tracking 8 levels:       │ Bullish FVG 85,200-85,450  │
│  • 87,500 swing_high (swept ✓)   │  ├ TF: 1H | Score: 0.54    │
│  • 86,800 micro_swing (broken)   │  ├ State: unmitigated       │
│  • 86,200 session_low            │  └ Zone: discount ✓          │
│  • 85,800 prior_day_low          │                             │
│  • 85,000 major_support (KB)     │─────────────────────────────│
│  • 84,500 equal_lows (3 touches) │ LIQUIDITY LEVELS            │
│  • 83,900 prior_week_low         │                             │
│  • 87,200 user_marked (KB)       │ ▲ 87,500 swing_high SWEPT  │
│                                   │ ▲ 87,200 user_marked       │
│  ┌──────────────────────────────┐ │ ▼ 86,200 session_low       │
│  │ Type message or /command...  │ │ ▼ 85,000 major_support KB  │
│  └──────────────────────────────┘ │ ▼ 84,500 equal_lows        │
├───────────────────────────────────┴─────────────────────────────┤
│ TRADE LOG                                              [expand] │
│                                                                 │
│ T-0324-001 | FBAD SHORT | 14:35 UTC | Entry: 87,050           │
│ Score: 0.68 | Stop: 87,550 | TP1: 86,800 | TP2: 85,800       │
│ Result: +$31.20 (+2.1R) | Duration: 43min                     │
│ [click to expand reasoning]                                     │
│                                                                 │
│ T-0324-002 | FBAD SHORT | 16:12 UTC | SKIPPED                 │
│ Reason: retrace_quality below threshold (0.38 < 0.45)          │
│ [click to expand reasoning]                                     │
│                                                                 │
│ T-0324-003 | Signal pending... | 18:45 UTC                     │
│ FBAD SHORT setup forming at 87,200 retrace zone                │
└─────────────────────────────────────────────────────────────────┘
```

#### 4.1.2 WebSocket Message Schemas

**Chat WebSocket (ws://host:7777/ws/chat):**

Client → Server:
```json
{
  "type": "message",
  "content": "/status"
}
```

Server → Client:
```json
{
  "type": "response",
  "content": "Market State: distribution_after_sweep\nHTF Bias: bearish...",
  "timestamp": "2026-03-24T18:45:00Z"
}
```

**Dashboard WebSocket (ws://host:7777/ws/dashboard):**

Server pushes every 2 seconds:
```json
{
  "type": "state_update",
  "data": {
    "price": 87245.50,
    "spread": 0.012,
    "market_state": "distribution_after_sweep",
    "htf_bias": "bearish",
    "ltf_bias": "bearish",
    "atr": 342.5,
    "atr_vs_avg": 1.2,
    "session": "us_session",
    "trading_allowed": true,
    "next_event": {"institution": "FED", "type": "FOMC", "in_seconds": 15780},
    "daily_pnl": 23.40,
    "daily_pnl_pct": 0.78,
    "trades_today": {"wins": 2, "losses": 1},
    "consecutive_losses": 0,
    "cooldown_active": false,
    "position": null,
    "active_fvgs": [...],
    "liquidity_levels": [...],
    "mode": "signal_only",
    "data_feed_healthy": true,
    "exchange_connected": true
  }
}
```

#### 4.1.3 REST API Endpoints

| Method | Path | Response | Description |
|--------|------|----------|-------------|
| GET | `/` | HTML | Serves index.html |
| GET | `/api/status` | JSON | Full TradingState snapshot |
| GET | `/api/trades?limit=50` | JSON | Trade log entries |
| GET | `/api/trades/{trade_id}` | JSON | Single trade with full reasoning |
| GET | `/api/levels` | JSON | All liquidity levels + active FVGs |
| GET | `/api/fvgs` | JSON | Active FVGs with state and scores |
| GET | `/api/config` | JSON | Current config |
| POST | `/api/config` | JSON | Update config param: `{"key": "leverage", "value": 3}` |
| GET | `/api/performance` | JSON | Aggregated performance metrics |
| GET | `/api/knowledge` | JSON | All knowledge base entries |
| POST | `/api/knowledge` | JSON | Add knowledge entry |
| DELETE | `/api/knowledge/{id}` | JSON | Deactivate knowledge entry |
| GET | `/api/health` | JSON | Watchdog health status |
| POST | `/api/halt` | JSON | Emergency halt |
| POST | `/api/resume` | JSON | Resume trading |
| POST | `/api/reconcile` | JSON | Force reconciliation |

### 4.2 CLI Chat (Backup)

```bash
python -m karim.chat.cli
```

Connects to FastAPI WebSocket at `ws://localhost:7777/ws/chat`. Simple REPL:
```
Karim CLI > /status
[Karim] Market State: distribution_after_sweep | Session: US | Mode: signal_only
Karim CLI > /explain
[Karim] Right now I classify BTCUSDT as distribution_after_sweep on the 4H...
Karim CLI > quit
```

Accessible remotely via SSH: `ssh user@mac-ip "cd ~/karim && source venv/bin/activate && python -m karim.chat.cli"`

### 4.3 Structured Commands — Complete Reference

| Command | Args | Response | Side Effects |
|---------|------|----------|-------------|
| `/status` | none | Market state, position, session, risk, mode | None |
| `/why` | `trade_id` | Full reasoning chain for that trade/signal | None |
| `/state` | none | Layer 1 output with all inputs: structure sequence, ATR, EMAs, bias reasoning | None |
| `/levels` | none | All liquidity levels sorted by weight, with sweep status, source (computed/KB) | None |
| `/fvgs` | none | All active FVGs with direction, zone, state, quality score, CE price | None |
| `/risk` | none | Daily P&L, consecutive losses, cooldown, max position status, exposure | None |
| `/config` | `param value` | Confirms update, shows old→new value | Updates config.yaml + live config |
| `/halt` | none | Confirms halt, lists any positions being closed | Sets is_halted=True, closes positions at market |
| `/resume` | none | Confirms resume, shows current state | Sets is_halted=False |
| `/teach` | `category args...` | Confirms entry created, shows ID | Adds to knowledge base |
| `/forget` | `kb_id` | Confirms deactivation | Deactivates KB entry |
| `/knowledge` | none | Lists all active KB entries with IDs, categories, content | None |
| `/history` | `[n]` (default 10) | Last N trade logs with summary | None |
| `/explain` | none | Full natural language explanation of current thinking across all layers | None |
| `/performance` | none | Winrate, avg R, profit factor, Sharpe, max DD, total P&L | None |
| `/reconcile` | none | Forces immediate reconciliation, reports result | Runs reconciliation |
| `/alerts` | `on` or `off` | Confirms toggle | Enables/disables notifications |
| `/backtest` | `setup days` | Starts backtest, streams progress, shows results | Runs backtest |
| `/position` | none | Detailed view of current open position (if any) with entry, stop, TP, unrealized P&L | None |
| `/help` | none | Lists all commands with brief description | None |

#### `/teach` Syntax Examples

```
/teach level 85000 major_support
→ Creates: category=level, price=85000.0, level_type=major_support, instrument=BTCUSDT, priority=3

/teach level 85000 major_support priority=5
→ Same but priority=5

/teach level 85000 major_support expires=24h
→ Same but expires_at = now + 24 hours

/teach rule layer2 require RSI divergence on 5m before any short entry
→ Creates: category=rule, applies_to_layer=layer2, rule_type=additional_filter, content="require RSI divergence on 5m before any short entry"

/teach bias bearish I think we're distributing from 88k, weight bearish setups heavily
→ Creates: category=bias, content="distributing from 88k, weight bearish setups heavily"

/teach avoid 85000-86000 this is a chop zone, do not trade inside this range
→ Creates: category=avoid, content="chop zone 85000-86000, do not trade inside this range"

/teach pattern when BTC makes 3 equal highs within 2% that is a high priority sweep target
→ Creates: category=pattern, content="when BTC makes 3 equal highs within 2% that is a high priority sweep target"
```

### 4.4 Knowledge Base — Full Schema and Integration

#### 4.4.1 KnowledgeEntry Dataclass

```python
@dataclass
class KnowledgeEntry:
    id: str                       # "kb-0001" format
    created_at: datetime
    category: str                 # "level" | "rule" | "pattern" | "bias" | "avoid"
    content: str                  # Natural language description
    
    # Level-specific fields:
    price: float | None           # e.g., 85000.0
    price_upper: float | None     # For ranges: e.g., 86000.0 (avoid zone upper)
    instrument: str | None        # "BTCUSDT" or None for all
    level_type: str | None        # "major_support" | "major_resistance" | "kill_zone" | "fvg_priority"
    
    # Rule-specific fields:
    applies_to_layer: str | None  # "layer1" | "layer2" | "layer3" | "layer4" | "all"
    rule_type: str | None         # "additional_filter" | "override" | "weight_adjustment"
    
    # Metadata:
    active: bool                  # Can be deactivated without deleting
    expires_at: datetime | None   # Optional expiry
    priority: int                 # 1 (low) to 5 (high) — influences decision weighting
    times_referenced: int         # How many times Karim cited this in a decision
    last_referenced: datetime | None
```

#### 4.4.2 Integration Points — How Knowledge Affects Each Layer

**Category: `level`**
- Injection point: Module B (Liquidity Engine), method `identify_levels()`
- KB levels are appended to the computed level list
- Each KB level gets `source: "user_kb:{id}"`
- Priority from KB entry becomes the level weight (vs default 3 for computed levels)
- When Module B sorts levels by weight, high-priority KB levels appear first
- Sweep detection treats KB levels identically to computed levels

**Category: `rule` with `applies_to_layer: "layer1"`**
- Injection point: Layer 1 (MarketStateClassifier), after standard classification
- Example: "If BTC below 80k, always classify bearish" → after standard logic runs, if price < 80000 and standard result was not bearish, override to bearish
- Rules with `rule_type: "override"` replace the standard result
- Rules with `rule_type: "additional_filter"` add an extra condition that must also pass
- Rules with `rule_type: "weight_adjustment"` shift the bias score toward one direction

**Category: `rule` with `applies_to_layer: "layer2"`**
- Injection point: Layer 2 (SetupDetector), before signal generation
- Example: "Require RSI divergence on 5m before short" → setup detector computes RSI on 5m candles. If no divergence → setup condition fails, no signal generated
- Stored as a callable filter function parsed from the content string
- If Karim can't parse the rule into a computable condition, he stores it as a manual reminder and includes it in the reasoning chain ("Note: user rule says to check RSI divergence — I cannot compute this automatically. Manual review recommended.")

**Category: `rule` with `applies_to_layer: "layer4"`**
- Injection point: Layer 4 (Risk Governor), during pre-trade checks
- Example: "Cut position size in half during Asia session" → risk governor applies 0.5x multiplier to position size when session is Asia

**Category: `bias`**
- Injection point: Layer 1, as a soft weight adjustment
- Does not override classification — shifts the threshold
- Example: "I think we're distributing" → Layer 1 requires less evidence to classify as `distribution_after_sweep`, more evidence to classify as `trend_up`
- Implementation: multiply bullish evidence score by 0.7, bearish by 1.3 (configurable per bias entry)

**Category: `avoid`**
- Injection point: No-Trade Filters (Section 11), as an additional custom filter
- Example: "Avoid 85000-86000 chop zone" → if entry price would be between 85000 and 86000, block the trade
- Uses `price` and `price_upper` fields to define the avoidance range
- If no explicit range, interpret from content string

**Category: `pattern`**
- Injection point: Layer 2 (SetupDetector), as a supplementary detection rule
- Example: "3 equal highs within 2% = high priority sweep target" → during Module B equal highs detection, flag this specific configuration with elevated priority
- Stored and referenced in reasoning chains. May be manually computed by Karim's logic or flagged as a note for the user.

#### 4.4.3 KB Priority Weighting

| Priority | Meaning | Weight Multiplier |
|----------|---------|------------------|
| 1 | Low — nice to know | 0.5x |
| 2 | Below average | 0.75x |
| 3 | Normal (default for computed levels) | 1.0x |
| 4 | Important | 1.5x |
| 5 | Critical — user says this is a key level/rule | 2.0x |

When multiple levels compete (within 0.5% of each other), the one with the highest effective weight (priority × weight_multiplier) wins as the primary level for sweep detection and FVG zone calculation.

---

## 5. AGENT IDENTITY AND PURPOSE

### 5.1 What Karim IS

Karim is a **market-structure decision engine** — not an indicator crossover bot.

- **Event-driven discretionary structure trading**
- **Liquidity-aware**: Understands where stops cluster and why price hunts them
- **Continuation-focused**: Trades the move AFTER the sweep, not the sweep itself
- **Invalidation-disciplined**: Every trade has a kill condition, respected without hesitation
- **Context-first**: Location > Pattern > Indicator. Always.
- **Communicative**: Explains every decision. No black box.
- **Fail-safe**: When uncertain, NO TRADE is the default output.
- **Teachable**: Learns from user-provided rules, levels, and patterns via the knowledge base.

### 5.2 What Karim is NOT

- NOT a trend-following bot
- NOT a mean-reversion bot
- NOT a pure market maker
- NOT an indicator-based retail bot
- NOT a news sentiment trader (though he reacts to macro events)
- NOT a black box
- NOT a bot that trades for the sake of trading

### 5.3 Core Trading Philosophy

> "If price sweeps an important level and displaces hard, fails to reclaim, and the first bounce is weak — short continuation towards the next liquidity pool."

Every module, every condition, every filter exists to answer: **Is this setup that sentence, right now, with confluence?**

### 5.4 Trader Influences

**@Permabearxbt:**
- Former top 65 FTX trader by PnL, 10+ years experience (7+ forex, then crypto)
- Captured most macro tops. Educational content on FVGs.
- Style: HTF bias → liquidity sweep → FVG-based entries → strict invalidation

**@saiyanpxbt:**
- Pseudonymous CT structure trader
- Sweep → displacement → continuation framework
- User will provide specific content via `/teach` — integrate through knowledge base

### 5.5 Reasoning Transparency

Every trade decision (taken or skipped) must include:
- Layer 1 classification and all inputs (swing sequence, ATR, EMAs, volatility ratio)
- Identified liquidity level (price, type, source, weight)
- Sweep details (depth, reclaim candles, level type)
- Displacement metrics (strength score and all components: ATR multiple, body ratio, overlap, volume, efficiency)
- Retrace quality (quality score and all components: depth, overlap, body ratio, volume contraction, EMA rejection, reclaim failure)
- FVG details if applicable (direction, zone, state, quality score)
- Combined setup score with component breakdown
- Risk governor result (all 12 checks with pass/fail)
- Knowledge base entries that influenced the decision (list of IDs)
- Natural language narrative explaining the decision in plain English

---

## 6. TRADING RULES — HARDCODED, NON-NEGOTIABLE

### 6.1 Session Rules

**Core rule: If Asia session OR US session is currently active → TRADING ENABLED.**

| Session | UTC Time |
|---------|----------|
| Asia | 00:00 – 09:00 UTC |
| London | 08:00 – 16:30 UTC |
| US | 13:30 – 21:00 UTC |

**Exact implementation:**
```python
from datetime import time as dtime

def is_trading_allowed(utc_now: datetime) -> tuple[bool, str]:
    t = utc_now.time()
    asia = dtime(0, 0) <= t < dtime(9, 0)
    us = dtime(13, 30) <= t < dtime(21, 0)
    london = dtime(8, 0) <= t < dtime(16, 30)
    
    if asia:
        return True, "asia_session"
    if us:
        return True, "us_session"
    if london:
        return False, "london_only_blocked"
    return False, "dead_hours"
```

**Time block truth table:**

| UTC | Asia | London | US | Trades? | Why |
|-----|------|--------|-----|---------|-----|
| 00:00–08:00 | YES | no | no | **YES** | Asia |
| 08:00–09:00 | YES | YES | no | **YES** | Asia active |
| 09:00–13:30 | no | YES | no | **NO** | London only |
| 13:30–16:30 | no | YES | YES | **YES** | US active |
| 16:30–21:00 | no | no | YES | **YES** | US only |
| 21:00–00:00 | no | no | no | **NO** | Dead hours |

### 6.2 Central Bank Halt Rules

**HALT ALL TRADING** during monetary policy events from:
- **FED**: FOMC meetings, rate decisions, press conferences, minutes, emergency statements, Powell speeches
- **ECB**: Rate decisions, press conferences, policy statements, Lagarde speeches
- **PBOC**: Rate decisions, announcements, reserve requirement changes

**Halt window:** 15 minutes BEFORE → 30 minutes AFTER event concludes.

**NOT halted:** Fiscal/economic data (CPI, NFP, GDP, employment, inflation) — Karim trades these freely.

**Implementation:** `EventCalendar` loads events daily. Each event: `{institution, event_type, scheduled_time, duration_minutes}`. Only `event_type == "monetary_policy"` triggers halt. Method `is_halted(now)` checks against all events' halt windows.

### 6.3 Leverage

- All trades leveraged until user instructs otherwise
- Default: 5x (configurable)
- Hard cap: 10x (override requires explicit user approval)
- Leverage factored into position sizing BEFORE risk calculation

### 6.4 Instruments

**Initial:** BTCUSDT perpetual only
**Data feeds:** BTC/USDT + ETH/USDT (both spot and futures)
**Future (do not build):** ETHUSDT perpetual

### 6.5 Exchanges

- **Primary:** Bybit V5 API (perpetual futures)
- **Fallback:** Binance Futures API
- Both: perpetual futures, leverage, market/limit/stop orders, position queries

---

## 7. DATA ARCHITECTURE

### 7.1 WebSocket Streams — Real-Time (Execution Critical)

**Binance WebSocket base URL:** `wss://stream.binance.com:9443/ws/`

| Stream | URL suffix | Data | Callback |
|--------|-----------|------|----------|
| 1m klines | `btcusdt@kline_1m` | Real-time 1m OHLCV | Parse → Candle → candle_store (on close) |
| 5m klines | `btcusdt@kline_5m` | Real-time 5m OHLCV | Parse → Candle → candle_store (on close) → trigger engine |
| 15m klines | `btcusdt@kline_15m` | Real-time 15m OHLCV | Parse → Candle → candle_store (on close) |
| Ticker | `btcusdt@ticker` | 24hr rolling stats | Update current_price in TradingState |
| Book ticker | `btcusdt@bookTicker` | Best bid/ask | Update current_spread in TradingState |

**Binance kline WebSocket message format:**
```json
{
  "e": "kline",
  "E": 1672515782136,
  "s": "BTCUSDT",
  "k": {
    "t": 1672515780000,    // Kline start time (ms)
    "T": 1672515839999,    // Kline close time (ms)
    "s": "BTCUSDT",
    "i": "5m",             // Interval
    "f": 100,              // First trade ID
    "L": 200,              // Last trade ID
    "o": "87250.00",       // Open
    "c": "87310.50",       // Close
    "h": "87350.00",       // High
    "l": "87200.00",       // Low
    "v": "15.234",         // Base asset volume
    "n": 150,              // Number of trades
    "x": true,             // Is this kline closed? ← CRITICAL FIELD
    "q": "1330000.00",     // Quote asset volume
    "V": "8.123",          // Taker buy base volume
    "Q": "710000.00"       // Taker buy quote volume
  }
}
```

**Parsing logic:**
```python
def parse_kline(msg: dict) -> Candle | None:
    k = msg["k"]
    if not k["x"]:  # NOT closed — ignore for analysis, use for real-time price only
        return None
    return Candle(
        timestamp=datetime.utcfromtimestamp(k["t"] / 1000),
        close_time=datetime.utcfromtimestamp(k["T"] / 1000),
        timeframe=k["i"],
        open=float(k["o"]),
        high=float(k["h"]),
        low=float(k["l"]),
        close=float(k["c"]),
        volume=float(k["v"]),
        trades=k["n"],
        instrument=k["s"],
        is_closed=True,
    )
```

**Ticker message format:**
```json
{
  "e": "24hrTicker",
  "s": "BTCUSDT",
  "c": "87310.50",     // Last price
  "o": "86800.00",     // Open price 24h
  "h": "87600.00",     // High 24h
  "l": "85900.00",     // Low 24h
  "v": "12345.678",    // Volume 24h
  "q": "1080000000"    // Quote volume 24h
}
```

**BookTicker message format:**
```json
{
  "u": 400900217,
  "s": "BTCUSDT",
  "b": "87310.00",     // Best bid
  "B": "1.234",        // Bid qty
  "a": "87310.50",     // Best ask
  "A": "0.567"         // Ask qty
}
```

**Spread calculation:** `spread_pct = (ask - bid) / ((ask + bid) / 2) * 100`

### 7.2 WebSocket Connection Manager

```python
class WebSocketManager:
    """Manages multiple WebSocket connections with auto-reconnect."""
    
    def __init__(self):
        self.connections: dict[str, WebSocketConnection] = {}
        self.last_message_time: dict[str, datetime] = {}
    
    async def connect(self, name: str, url: str, on_message: Callable):
        """Connect to a WebSocket stream. Auto-reconnects on failure."""
    
    async def reconnect(self, name: str):
        """Reconnect with exponential backoff: 5s, 10s, 20s. Max 3 retries."""
    
    def is_stale(self, name: str, threshold_seconds: float) -> bool:
        """True if no message received within threshold."""
    
    async def disconnect_all(self):
        """Graceful shutdown of all connections."""
```

**Reconnect backoff:** 5s → 10s → 20s. After 3 failures: mark stream as unhealthy, trigger watchdog alert.

**On reconnect:** Fetch missed candles from REST API to backfill any gaps before resuming.

### 7.3 REST Polling — HTF + Supplementary

| Source | Data | Frequency | Binance Endpoint |
|--------|------|-----------|-----------------|
| REST | 1H klines (last 168) | 60s | `GET /api/v3/klines?symbol=BTCUSDT&interval=1h&limit=168` |
| REST | 4H klines (last 120) | 60s | `GET /api/v3/klines?symbol=BTCUSDT&interval=4h&limit=120` |
| REST | Funding rate | 8h | `GET /fapi/v1/fundingRate?symbol=BTCUSDT&limit=1` |
| REST | Open interest | 60s | `GET /fapi/v1/openInterest?symbol=BTCUSDT` |
| REST | 24hr stats | 60s | `GET /api/v3/ticker/24hr?symbol=BTCUSDT` |

**Binance klines REST response format (array of arrays):**
```json
[
  [
    1672515780000,    // Open time (ms)
    "87250.00",       // Open
    "87350.00",       // High
    "87200.00",       // Low
    "87310.50",       // Close
    "15.234",         // Volume
    1672515839999,    // Close time (ms)
    "1330000.00",     // Quote volume
    150,              // Trades
    "8.123",          // Taker buy base volume
    "710000.00",      // Taker buy quote volume
    "0"               // Ignore
  ]
]
```

**Rate limiting:** Max 10 requests/second to Binance. Use `asyncio.Semaphore(10)`.

**Timeout:** 10 seconds per request. Retry 3x with 2s delay.

### 7.4 Multi-Timeframe Data Sync Rules

1. **HTF bias (4H, 1H):** Uses ONLY the last CLOSED candle. Never the current in-progress candle.
2. **Setup detection (15m, 5m):** Uses ONLY closed candles for structure, displacement, retrace, FVG.
3. **Entry execution (5m, 1m):** Waits for candle CLOSE before triggering entry.
4. **Real-time sweep detection:** Uses the CURRENT candle's wick (high/low) to detect if a level is being swept. But sweep CONFIRMATION requires the candle to CLOSE back inside.
5. **Candle "closed" definition:** A candle is closed when its `is_closed` field is True in the WebSocket message. Do NOT use timestamp arithmetic.

### 7.5 Candle Store

SQLite-backed rolling buffer per timeframe:

| Timeframe | Buffer Size | Duration |
|-----------|-------------|----------|
| 1m | 500 candles | ~8.3 hours |
| 5m | 300 candles | ~25 hours |
| 15m | 200 candles | ~50 hours |
| 1H | 168 candles | 7 days |
| 4H | 120 candles | 20 days |

**Methods:**
```python
class CandleStore:
    async def add(self, candle: Candle) -> None
    async def get(self, tf: str, n: int) -> list[Candle]  # last N closed
    async def get_latest(self, tf: str) -> Candle | None   # most recent closed
    async def is_fresh(self, tf: str, max_age_seconds: float) -> bool
    async def backfill(self, tf: str, candles: list[Candle]) -> int  # returns count added
    async def trim(self, tf: str) -> int  # trim to buffer size, returns count removed
```

### 7.6 Data Staleness Detection

| Stream | Threshold | Action on Stale |
|--------|-----------|----------------|
| 1m kline WS | 90 seconds | Halt trading, reconnect, alert |
| 5m kline WS | 330 seconds (5.5 min) | Halt trading, reconnect, alert |
| Ticker WS | 30 seconds | Halt trading, reconnect, alert |
| Book ticker WS | 30 seconds | Halt trading, reconnect, alert |
| 1H REST | 5 minutes past expected | Switch to WS-derived, alert |
| 4H REST | 10 minutes past expected | Switch to WS-derived, alert |

### 7.7 Economic Calendar

Fetch once daily at 00:00 UTC. Sources (try in order):
1. ForexFactory (scrape public calendar page)
2. FRED API (Federal Reserve Economic Data — free key)
3. Manual config fallback (hardcoded known dates in config.yaml)

Each event:
```python
@dataclass
class EconomicEvent:
    institution: str           # "FED" | "ECB" | "PBOC"
    event_type: str            # "monetary_policy" | "fiscal_data"
    event_name: str            # "FOMC Rate Decision" | "CPI Release"
    scheduled_time: datetime   # UTC
    duration_minutes: int      # Estimated
    halt_start: datetime       # scheduled_time - 15 min
    halt_end: datetime         # scheduled_time + duration + 30 min
```

---

## 8. THINKING ARCHITECTURE — THE FOUR LAYERS

**Sequential pipeline. No layer skipped. Each must PASS.**

### Layer 1: Market State Classification

**Runs on:** Every new closed 5m candle (but uses 4H/1H closed candles for bias)

**Input:**
- Last 120 closed 4H candles (from candle store)
- Last 168 closed 1H candles
- Last 300 closed 5m candles
- StructureState from Module A (computed on 4H and 1H)
- Liquidity levels from Module B
- ATR(14) on 4H and 1H (from closed candles)
- 21/50/200 EMA values on 4H
- Knowledge base bias and rule entries

**Classification logic:**
```python
def classify(self, candles_by_tf, knowledge_entries) -> tuple[str, str]:
    # 1. Compute structure on 4H
    structure_4h = self.structure_engine.analyze(candles_by_tf["4H"])
    
    # 2. Compute structure on 1H  
    structure_1h = self.structure_engine.analyze(candles_by_tf["1H"])
    
    # 3. Check volatility
    atr_4h = self.structure_engine.calculate_atr(candles_by_tf["4H"], 14)
    atr_avg = mean([c.atr for c in last_20_atr_values])
    if atr_4h < 0.8 * atr_avg:
        return "no_trade", "Volatility too low: ATR {atr_4h:.1f} < 0.8x avg {atr_avg:.1f}"
    
    # 4. Classify based on 4H structure sequence
    seq = structure_4h.structure_sequence  # e.g., [("HH", p, t), ("HL", p, t), ...]
    last_3 = [s[0] for s in seq[-3:]]
    
    if last_3 in [["HH","HL","HH"], ["HL","HH","HL"]]:
        base_state = "trend_up"
    elif last_3 in [["LH","LL","LH"], ["LL","LH","LL"]]:
        base_state = "trend_down"
    elif ...:  # check for sweep + failure pattern
        base_state = "distribution_after_sweep" or "accumulation_after_sweep"
    elif range_detected:
        base_state = "range"
    else:
        base_state = "no_trade"
    
    # 5. Apply knowledge base bias adjustments
    for entry in knowledge_entries:
        if entry.category == "bias" and entry.active:
            # Shift classification toward user's stated bias
            ...
    
    # 6. Check for next liquidity pool
    levels = self.liquidity_engine.identify_levels(...)
    next_target = find_next_target(base_state, current_price, levels)
    if next_target is None or distance_to_target < min_rr_distance:
        return "no_trade", "No room to target next liquidity pool"
    
    return base_state, reasoning_string
```

**Output states:**

| State | Definition | Compatible Setups |
|-------|-----------|-------------------|
| `trend_up` | 4H HH+HL confirmed | Long FBAD, Long HTF Continuation |
| `trend_down` | 4H LH+LL confirmed | Short FBAD, Short HTF Continuation |
| `range` | Price between defined levels | FBAD at range extremes only |
| `distribution_after_sweep` | Swept highs, failing to make new highs | Short FBAD, Short Failed Reclaim |
| `accumulation_after_sweep` | Swept lows, failing to make new lows | Long FBAD, Long Failed Reclaim |
| `no_trade` | Ambiguous, low volatility, no target | NONE |

### Layer 2: Setup Detection

**Only runs if Layer 1 state ≠ `no_trade`.**

Evaluates three setups. Each is a module. Each has identical documentation depth.

---

#### Setup A: First Bounce After Displacement (FBAD) — PRIMARY

**Objective:** Capture continuation after liquidity sweep + displacement when first retrace fails to reclaim.

**Timeframes:** Bias on 4H/1H. Setup on 15m/5m. Entry on 5m/1m.

**Preconditions (ALL required):**

| # | Condition | Check |
|---|-----------|-------|
| P1 | HTF state compatible | `bearish_trend` or `distribution_after_sweep` for shorts; `bullish_trend` or `accumulation_after_sweep` for longs |
| P2 | Near HTF liquidity level | Price within 2% of a tracked level (configurable) |
| P3 | Sufficient volatility | ATR(14) on setup TF > 0.8x 20-period rolling average |
| P4 | FVG alignment | At least one active FVG in the correct premium/discount zone aligned with direction |

**Setup conditions (ALL 10 must be true):**

| # | Condition | Module | Metric |
|---|-----------|--------|--------|
| S1 | Sweep detected | Module B | `sweep.sweep_detected == True` |
| S2 | Sweep reclaimed | Module B | `sweep.close_reclaimed == True` within 1–3 candles |
| S3 | Displacement detected | Module C | `displacement.displacement_detected == True` |
| S4 | Displacement body size | Module C | Candle body > 1.8x rolling avg body |
| S5 | Displacement net move | Module C | Net 2–4 candle move > 1.5x ATR |
| S6 | Retrace in zone | Module D | 38.2% ≤ depth ≤ 61.8% |
| S7 | Retrace not reclaimed | Module D | `retrace.reclaim_failure == True` |
| S8 | Retrace overlapping | Module D | `retrace.overlap_score > 0.5` |
| S9 | Retrace bodies smaller | Module D | `retrace.body_ratio < 0.8` (retrace avg / displacement avg) |
| S10 | Volume declining in retrace | Module D | `retrace.volume_contraction < 0.7` |

**Score gate:** Combined score ≥ 0.50
```python
combined = displacement.strength_score * 0.35 + retrace.quality_score * 0.40 + fvg.quality_score * 0.25
```

**Entry trigger:**
- Wait for confirmation on entry TF (5m or 1m as configured)
- SHORT: First bearish candle CLOSE below retrace structure low
- LONG: First bullish candle CLOSE above retrace structure high
- "Retrace structure low/high" = the lowest low / highest high of the retrace candles

**Stop loss:**
- SHORT: Above displacement high + buffer (config `stop_buffer_pct`, default 0.15%)
- LONG: Below displacement low - buffer
- Formula: `stop = displacement_high * (1 + stop_buffer_pct / 100)` for short

**Take profit:**
- TP1: Displacement origin (displacement_low for shorts, displacement_high for longs)
- TP2: Next HTF liquidity pool (from Module B levels, in trade direction)
- If no clear TP2 → use 2x the stop distance from entry

**Partial close + breakeven:**
- On TP1 hit: close 50% of position
- Move stop to entry price + breakeven_offset (config, default 0.05%)
- Remainder targets TP2 with trailing stop

**Trailing stop (structure method):**
- After TP1, trail stop to the most recent swing low (for longs) or swing high (for shorts) on the entry timeframe
- Recalculate swing on every new closed candle
- Minimum trail distance: 0.5x ATR from current price (don't trail too tight)
- If no new swing forms, keep stop at breakeven + offset

**Invalidation (ANY → immediate exit at market):**
- 5m candle CLOSES past displacement extreme (above displacement high for shorts)
- 2 consecutive strong bearish/bullish closes (body > 1.5x avg body) against trade direction through retrace zone
- Layer 1 reclassifies HTF bias to opposing direction or neutral
- Knowledge base `avoid` entry covers the current price zone

**Time stop:** If trade has been open for `max_trade_duration_hours` (default 4) without hitting TP1 → exit at market.

---

#### Setup B: Failed Reclaim After Sweep — SECONDARY

**Objective:** Trade continuation when price briefly reclaims a swept level but fails to hold.

**Timeframes:** Same as FBAD. Bias: 4H/1H. Setup: 15m/5m. Entry: 5m/1m.

**Preconditions (ALL required):**

| # | Condition |
|---|-----------|
| P1 | HTF state = `bearish_trend`, `distribution_after_sweep`, `bullish_trend`, or `accumulation_after_sweep` |
| P2 | A sweep was recently detected (within last 20 candles on setup TF) |
| P3 | Displacement occurred after the sweep |
| P4 | ATR above minimum threshold |

**Setup conditions (ALL must be true):**

| # | Condition | Detail |
|---|-----------|--------|
| FR1 | Sweep confirmed | Module B detects sweep at key level |
| FR2 | Breakdown/breakup after sweep | Price breaks the micro structure after sweep (displacement) |
| FR3 | Retrace attempts reclaim | Price retraces back toward the swept/broken level |
| FR4 | Reclaim attempt initially succeeds | Price closes past the broken level (above for prior support, below for prior resistance) |
| FR5 | Reclaim fails within 1–3 candles | Price closes back through the level, failing to hold the reclaim |
| FR6 | Retest of failed reclaim zone fails | Price retests the reclaim zone and rejects (wick touch, close away) |
| FR7 | Volume profile supports | Volume declines during reclaim, expands on failure |

**The key difference from FBAD:** In FBAD, the retrace never reclaims the broken level. In Failed Reclaim, price DOES briefly reclaim it, but then loses it — a "fake out" reclaim that traps traders on the wrong side.

**Entry trigger:**
- SHORT: Bearish candle close below the failed reclaim level after the rejection retest
- LONG: Bullish candle close above the failed reclaim level after the rejection retest

**Stop loss:**
- Above the reclaim attempt high (shorts) + buffer
- Below the reclaim attempt low (longs) - buffer

**TP1:** Displacement origin
**TP2:** Next HTF liquidity pool

**Invalidation:**
- Price reclaims the level again AND holds for 3+ candles (real breakout this time)
- HTF bias changes
- 2 strong closes against direction

**Scoring:** Uses same composite formula as FBAD:
```python
combined = displacement.strength_score * 0.35 + retrace.quality_score * 0.40 + fvg.quality_score * 0.25
```

**Note:** This setup requires backtesting validation before enabling in live/paper mode. If backtest fails minimum thresholds → disabled.

---

#### Setup C: HTF Continuation Toward Untested Liquidity — TERTIARY

**Objective:** Trade LTF continuation toward an unfinished HTF target when HTF structure is strongly directional.

**Timeframes:** Bias: 4H/1H. Setup: 15m/5m. Entry: 5m/1m.

**Preconditions (ALL required):**

| # | Condition |
|---|-----------|
| P1 | HTF state = `trend_down` or `trend_up` ONLY (not range, not distribution/accumulation) |
| P2 | HTF structure strongly confirmed: at least 3 consecutive LH+LL (bearish) or HH+HL (bullish) on 4H |
| P3 | Untested liquidity target exists in the direction of the trend |
| P4 | Target distance is at least 1.5x the stop distance (minimum 1.5R) |
| P5 | No major support/resistance between current price and target (clean path) |

**Setup conditions (ALL must be true):**

| # | Condition | Detail |
|---|-----------|--------|
| HC1 | HTF lower high (short) or higher low (long) confirmed | Most recent 4H swing is LH (short) or HL (long) |
| HC2 | LTF break of structure | 15m or 5m breaks a swing in the direction of HTF bias |
| HC3 | Displacement on LTF | Module C detects displacement on 15m or 5m |
| HC4 | Retrace to FVG or prior structure | Price retraces to a 15m/5m FVG or prior broken structure level |
| HC5 | Retrace is corrective | Module D quality score > 0.45 |
| HC6 | No conflicting HTF levels between entry and target | No major equal highs/lows or prior week HL in the way |

**Entry trigger:**
- Same as FBAD: confirmation candle close on entry TF through retrace structure

**Stop loss:**
- Above the LTF lower high that confirmed the setup (short)
- Below the LTF higher low (long)
- Plus buffer

**TP1:** First HTF liquidity target (prior swing low for shorts, prior swing high for longs)
**TP2:** Second HTF liquidity target or next major level

**Invalidation:**
- LTF structure breaks against trade (new higher high on 5m for shorts)
- HTF bias changes to neutral or opposing
- Price reclaims the LTF lower high / higher low that formed the setup

**Scoring:** Same composite formula.

**Note:** Highest conviction threshold. Only fires when everything aligns. Expect infrequent signals.

---

### Layer 3: Execution Rules

| Parameter | Default | Note |
|-----------|---------|------|
| Order type | Market order on candle CLOSE | Limit order available as config option |
| Confirmation | Candle must CLOSE through trigger | Wicks do not count |
| Scaling | One entry only | No scale-in initially |
| Max slippage | 0.1% | If price moved > 0.1% from trigger → ABORT |
| Extended move filter | 2x ATR | If price already moved 2x ATR past trigger → ABORT |

**Execution flow (12 steps):**
1. Layer 2 generates SetupSignal
2. Wait for confirmation candle CLOSE on entry TF
3. Get current price from WebSocket ticker
4. Check slippage: `abs(current_price - signal.entry_price) / signal.entry_price > max_slippage_pct` → ABORT
5. Check extended move: price moved > 2x ATR past trigger → ABORT
6. Run Layer 4 Risk Governor → `check_all()` → if blocked, ABORT with reason
7. Calculate position size via `RiskGovernor.calculate_position_size()`
8. Submit market order to primary broker (Bybit)
9. If Bybit fails (timeout, rejection, error) → submit to fallback (Binance)
10. If both fail → ABORT, log CRITICAL, alert user
11. On fill confirmation → IMMEDIATELY place stop loss order ON THE EXCHANGE
12. If stop order fails → EMERGENCY MARKET CLOSE, alert CRITICAL
13. Place TP1 and TP2 orders on exchange
14. If TP orders fail → log warning, set up local TP monitoring
15. Create Position object, add to TradingState, start TradeManager monitoring
16. Log TradeLog entry, send alert

### Layer 4: Risk Engine

**12-point pre-trade checklist (ALL must pass):**

| # | Check | Data Source | Failure Message |
|---|-------|-------------|-----------------|
| R1 | Session allowed | SessionManager | "London-only window: {time}" |
| R2 | No central bank halt | EventCalendar | "FED FOMC halt until {time}" |
| R3 | Daily loss within limit | TradingState.daily_pnl | "Daily loss limit: -{pnl}% / -{max}%" |
| R4 | Consecutive losses within limit | TradingState.consecutive_losses | "Consecutive losses: {n}/{max}" |
| R5 | Cooldown not active | TradingState.cooldown_until | "Cooldown active until {time}" |
| R6 | No existing position | TradingState.open_positions | "Already in {instrument} position" |
| R7 | Stop distance within range | Calculated | "Stop too wide: {dist}% > {max}%" |
| R8 | Spread within range | TradingState.current_spread | "Spread too wide: {spread}% > {max}%" |
| R9 | Fresh setup | Last trade log | "Re-entry on same structure at {level}" |
| R10 | Data feeds healthy | TradingState.data_feed_healthy | "Data feed unhealthy: {detail}" |
| R11 | Exchange connected | TradingState.exchange_connected | "Exchange disconnected" |
| R12 | Reconciliation clean | TradingState.last_reconcile | "Position mismatch unresolved" |

**Position sizing formula:**
```python
@dataclass
class PositionSize:
    coins: float                  # Position size in BTC
    notional_usd: float           # Total notional value
    risk_usd: float               # Dollar amount at risk
    risk_pct: float               # Percentage of capital at risk
    leverage_used: float          # Effective leverage
    margin_required: float        # Margin needed (notional / leverage)

def calculate_position_size(
    capital: float,
    risk_pct: float,       # e.g., 0.005 for 0.5%
    entry_price: float,
    stop_price: float,
    leverage: float,
    max_leverage: float
) -> PositionSize:
    risk_amount = capital * risk_pct                    # e.g., $500 * 0.005 = $2.50
    stop_distance = abs(entry_price - stop_price)       # e.g., |87200 - 87500| = 300
    
    # Position size that risks exactly risk_amount at the stop distance
    position_coins = risk_amount / stop_distance        # e.g., 2.50 / 300 = 0.00833 BTC
    notional = position_coins * entry_price             # e.g., 0.00833 * 87200 = $726.66
    
    # Check against leverage limit
    effective_leverage = min(leverage, max_leverage)
    max_notional = capital * effective_leverage          # e.g., $500 * 5 = $2500
    
    if notional > max_notional:
        # Scale down to max leverage
        position_coins = max_notional / entry_price
        notional = max_notional
    
    actual_risk = position_coins * stop_distance
    margin_required = notional / effective_leverage
    
    return PositionSize(
        coins=round(position_coins, 6),
        notional_usd=round(notional, 2),
        risk_usd=round(actual_risk, 2),
        risk_pct=round(actual_risk / capital, 4),
        leverage_used=round(notional / capital, 2),
        margin_required=round(margin_required, 2),
    )
```

---

## 9. STRATEGY MODULES — DETAILED SPECIFICATIONS

(Setup details are in Section 8 Layer 2. This section covers the pure analysis modules.)

### Module A: Structure Engine

**Swing detection — fractal logic:**
```python
def detect_swings(candles: list[Candle], pivot_length: int = 5) -> list[tuple]:
    """
    Returns list of (type, price, time):
    type: "swing_high" or "swing_low"
    price: the high or low of the pivot candle
    time: timestamp of the pivot candle
    
    A candle at index i is a swing high if:
    candles[i].high > max(candles[i-n].high for n in range(1, pivot_length+1))
    AND
    candles[i].high > max(candles[i+n].high for n in range(1, pivot_length+1))
    
    Same logic inverted for swing lows.
    
    Note: We need pivot_length candles on EACH side, so the most recent
    swing can only be detected pivot_length candles back from the last candle.
    """
```

**MSS detection:**
```python
def detect_mss(swings: list[tuple], candles: list[Candle]) -> dict:
    """
    Market Structure Shift:
    - Bullish MSS: After a sequence ending in LL, price breaks above the prior LH
    - Bearish MSS: After a sequence ending in HH, price breaks below the prior HL
    - Confirmed by candle CLOSE, not wick
    
    Returns: {direction: str, price: float, time: datetime} or None
    """
```

**Structure classification:**
```python
def classify_structure(swings: list[tuple]) -> str:
    """
    Examine the last 4-6 swings:
    - HH, HL, HH, HL → "bullish"
    - LH, LL, LH, LL → "bearish"
    - HH, LL → "neutral" (conflicting)
    - Insufficient swings → "neutral"
    """
```

**EMA calculation — Exponential Moving Average:**
```python
def calculate_ema(candles: list[Candle], period: int) -> float:
    """
    Standard EMA calculation:
    multiplier = 2 / (period + 1)
    ema[0] = SMA of first `period` closes  (SMA seed)
    ema[i] = close[i] * multiplier + ema[i-1] * (1 - multiplier)
    
    Returns the most recent EMA value.
    Requires at least `period` candles. If fewer, return None.
    """
```

### Module B: Liquidity Engine

(Full detail in Section 8 Layer 2 and Section 4.4.2 for KB integration)

**Equal highs/lows detection:**
```python
def find_equal_levels(swings: list[tuple], tolerance_pct: float = 0.05) -> list[dict]:
    """
    Group swing highs that are within tolerance_pct of each other.
    2+ touches = equal highs (liquidity cluster).
    
    Returns: [{"price": avg_price, "touches": count, "type": "equal_highs"}]
    """
```

**Session high/low calculation:**
```python
def calculate_session_levels(candles_1m: list[Candle], session_times: dict) -> dict:
    """
    For each session (Asia, London, US):
    - Filter candles within session UTC times
    - Find highest high and lowest low
    - Return: {"asia_high": float, "asia_low": float, "london_high": ..., "us_high": ...}
    
    Uses the PREVIOUS session's data (e.g., during US session, track prior Asia session HL).
    """
```

### Module C: Displacement Engine

(Full criteria in Section 8)

### Module D: Retrace Quality Engine

(Full criteria in Section 8)

### Module E: FVG Engine

(Full detail in Section 8 Layer 2 and Section 4.4)

### Module F: Execution Engine

(Full detail in Section 8 Layer 3)

**Trailing stop — structure method (detailed):**
```python
async def update_trailing_stop(position: Position, candles: list[Candle], config: dict):
    """
    Called on every new closed candle after TP1 is hit.
    
    For LONG positions:
    1. Detect most recent swing low on entry timeframe
    2. New stop = max(current_stop, swing_low - atr * 0.2)
    3. But never trail tighter than 0.5x ATR from current price
    4. If no new swing since last trail → keep current stop
    
    For SHORT positions:
    1. Detect most recent swing high on entry timeframe
    2. New stop = min(current_stop, swing_high + atr * 0.2)
    3. Never trail tighter than 0.5x ATR from current price
    4. If no new swing → keep current stop
    
    After computing new stop:
    - If new stop is better (tighter) than current stop:
      - Modify stop order on exchange
      - Update Position in TradingState
      - Log the trail
    - If new stop is worse (wider) → ignore (stops only move IN your favor)
    """
```

### Module G: Risk Governor

(Full detail in Section 8 Layer 4)

---

## 10. COMPOSITE SCORE FORMULAS

### 10.1 Displacement Strength Score

```python
def displacement_strength_score(
    atr_multiple: float,      # How many ATRs the move covered
    body_ratio_avg: float,    # Average body/range ratio of displacement candles
    overlap_score: float,     # From calculate_overlap_score (0=clean, 1=choppy)
    volume_expansion: float,  # Displacement vol / 20-period avg vol
    num_candles: int           # Number of candles in the displacement
) -> float:
    # Normalize each component to 0.0–1.0
    atr_comp = min(max((atr_multiple - 1.0) / 2.0, 0.0), 1.0)
    body_comp = min(max((body_ratio_avg - 0.6) / 0.3, 0.0), 1.0)
    overlap_comp = max(1.0 - overlap_score, 0.0)
    vol_comp = min(max((volume_expansion - 1.0) / 1.0, 0.0), 1.0)
    efficiency = max(1.0 - (num_candles - 2) * 0.2, 0.3)
    
    score = (
        atr_comp * 0.30 +
        body_comp * 0.25 +
        overlap_comp * 0.20 +
        vol_comp * 0.15 +
        efficiency * 0.10
    )
    return round(min(max(score, 0.0), 1.0), 3)
```

### 10.2 Overlap Score

```python
def calculate_overlap_score(candles: list[Candle]) -> float:
    if len(candles) < 2:
        return 0.0
    overlaps = []
    for i in range(1, len(candles)):
        a, b = candles[i-1], candles[i]
        overlap_range = min(a.high, b.high) - max(a.low, b.low)
        total_range = max(a.high, b.high) - min(a.low, b.low)
        if total_range > 0:
            overlaps.append(max(overlap_range / total_range, 0.0))
    return round(sum(overlaps) / len(overlaps), 3) if overlaps else 0.0
```

### 10.3 Retrace Quality Score

```python
def retrace_quality_score(
    depth_pct: float,            # Fib retrace level (e.g., 50.0)
    overlap: float,              # Overlap score of retrace candles
    body_ratio: float,           # Retrace avg body / displacement avg body
    vol_contraction: float,      # Retrace vol / displacement vol
    ema_rejection: bool,         # Did price stall at EMA?
    reclaim_failure: bool        # Did price fail to close past invalidation?
) -> float:
    # Depth: ideal at 50%, linear falloff to zone edges
    if 45.0 <= depth_pct <= 55.0:
        depth_score = 1.0
    elif 38.2 <= depth_pct < 45.0:
        depth_score = 0.5 + (depth_pct - 38.2) / (45.0 - 38.2) * 0.5
    elif 55.0 < depth_pct <= 61.8:
        depth_score = 0.5 + (61.8 - depth_pct) / (61.8 - 55.0) * 0.5
    else:
        depth_score = 0.0
    
    body_score = min(max(1.0 - body_ratio, 0.0), 1.0)
    vol_score = min(max(1.0 - vol_contraction, 0.0), 1.0)
    
    score = (
        depth_score * 0.25 +
        overlap * 0.25 +
        body_score * 0.20 +
        vol_score * 0.15 +
        (0.10 if ema_rejection else 0.0) +
        (0.15 if reclaim_failure else 0.0)
    )
    return round(min(max(score, 0.0), 1.0), 3)
```

### 10.4 FVG Quality Score

```python
def fvg_quality_score(
    size_atr_mult: float,        # FVG size / ATR
    preceded_by_sweep: bool,
    broke_structure: bool,
    zone_correct: bool,           # Premium for bearish, discount for bullish
    is_stacked: bool              # Part of a liquidity void
) -> float:
    size_score = min(max(size_atr_mult / 1.0, 0.0), 1.0)
    
    score = (
        size_score * 0.40 +
        (0.20 if preceded_by_sweep else 0.0) +
        (0.15 if broke_structure else 0.0) +
        (0.15 if zone_correct else 0.0) +
        (0.10 if is_stacked else 0.0)
    )
    return round(min(max(score, 0.0), 1.0), 3)
```

### 10.5 Combined Setup Score + Minimum Thresholds

```python
combined_score = (
    displacement.strength_score * 0.35 +
    retrace.quality_score * 0.40 +
    (fvg.quality_score if fvg else 0.0) * 0.25
)
```

| Score | Minimum | If Below |
|-------|---------|----------|
| Displacement strength | 0.50 | Setup rejected — "not real displacement" |
| Retrace quality | 0.45 | Setup rejected — "retrace not corrective enough" |
| FVG quality | 0.40 | Lower combined score but not auto-rejected |
| Combined | 0.50 | Setup rejected — "insufficient confluence" |

---

## 11. NO-TRADE FILTERS — HARDCODED (20 CONDITIONS)

Karim MUST NOT trade when ANY of the following are true:

| # | Filter | Check |
|---|--------|-------|
| 1 | No liquidity sweep detected | Module B output |
| 2 | No real displacement | Module C: strength < 0.50 or not detected |
| 3 | Retrace is impulsive | Module D: quality < 0.45 or disqualified |
| 4 | Mid-range, no location edge | Price between 40-60% of range with no nearby level |
| 5 | Stop distance too wide | Stop > max_stop_distance_pct from entry |
| 6 | Spread too wide | Spread > max_spread_pct |
| 7 | HTF context conflicting | Layer 1 = neutral or no_trade |
| 8 | TP target already reached | Distance to next target < 1.0R |
| 9 | Degraded setup (2nd/3rd bounce) | Same level tested 2+ times unless explicitly enabled |
| 10 | Market state = no_trade | Layer 1 output |
| 11 | London-only session | 09:00–13:30 UTC |
| 12 | Central bank halt window | EventCalendar.is_halted() |
| 13 | Bias flip without invalidation | No MSS confirmed on HTF |
| 14 | Max positions reached | TradingState.open_positions count |
| 15 | Daily drawdown limit | daily_pnl < -max_daily_drawdown_pct |
| 16 | Consecutive loss + cooldown | losses >= max AND cooldown active |
| 17 | Data feed stale/unhealthy | Watchdog health check |
| 18 | Exchange disconnected | Broker.ping() failed |
| 19 | Reconciliation mismatch | Unresolved position mismatch |
| 20 | Combined score below threshold | combined_score < 0.50 |

---

## 12. TIMEFRAME ARCHITECTURE

| Purpose | Timeframe | Source | Candle Rule |
|---------|-----------|--------|-------------|
| HTF Bias | 4H | REST (60s) | CLOSED only |
| HTF Bias | 1H | REST (60s) | CLOSED only |
| Setup | 15m | WebSocket | CLOSED only |
| Setup | 5m | WebSocket | CLOSED only, triggers engine |
| Entry | 5m | WebSocket | Wait for CLOSE |
| Entry | 1m | WebSocket | Wait for CLOSE |
| Real-time | tick | WebSocket ticker | Price updates, sweep wick detection |

---

## 13. EXCHANGE BROKER ADAPTERS

### 13.1 Abstract Interface

```python
from abc import ABC, abstractmethod

class BaseBroker(ABC):
    @abstractmethod
    async def connect(self) -> bool: ...
    
    @abstractmethod
    async def open_long(self, ticker: str, size_coins: float, leverage: int,
                         stop_price: float, tp_prices: list[float]) -> Fill: ...
    
    @abstractmethod
    async def open_short(self, ticker: str, size_coins: float, leverage: int,
                          stop_price: float, tp_prices: list[float]) -> Fill: ...
    
    @abstractmethod
    async def close_position(self, ticker: str, pct: float = 1.0) -> Fill: ...
    
    @abstractmethod
    async def modify_stop(self, ticker: str, new_stop: float) -> bool: ...
    
    @abstractmethod
    async def modify_tp(self, ticker: str, tp_index: int, new_tp: float) -> bool: ...
    
    @abstractmethod
    async def get_position(self, ticker: str) -> Position | None: ...
    
    @abstractmethod
    async def get_all_positions(self) -> dict[str, Position]: ...
    
    @abstractmethod
    async def get_open_orders(self, ticker: str) -> list[Order]: ...
    
    @abstractmethod
    async def has_stop_order(self, ticker: str) -> bool: ...
    
    @abstractmethod
    async def place_emergency_stop(self, ticker: str, stop_price: float) -> bool: ...
    
    @abstractmethod
    async def cancel_all_orders(self, ticker: str) -> bool: ...
    
    @abstractmethod
    async def get_balance(self) -> float: ...
    
    @abstractmethod
    async def get_price(self, ticker: str) -> float: ...
    
    @abstractmethod
    async def get_recent_trades(self, ticker: str, since: datetime) -> list[dict]: ...
    
    @abstractmethod
    async def ping(self) -> bool: ...
```

### 13.2 Bybit V5 API (Primary)

**Base URLs:**
- Production: `https://api.bybit.com`
- Testnet: `https://api-testnet.bybit.com`

**Authentication:** HMAC-SHA256 signature. Timestamp + API key + recv_window + params.

**Key endpoints:**

| Action | Method | Endpoint | Params |
|--------|--------|----------|--------|
| Place order | POST | `/v5/order/create` | `category=linear, symbol, side, orderType, qty, price, stopLoss, takeProfit, positionIdx` |
| Cancel order | POST | `/v5/order/cancel` | `category=linear, symbol, orderId` |
| Get position | GET | `/v5/position/list` | `category=linear, symbol` |
| Set leverage | POST | `/v5/position/set-leverage` | `category=linear, symbol, buyLeverage, sellLeverage` |
| Get balance | GET | `/v5/account/wallet-balance` | `accountType=UNIFIED` |
| Get ticker | GET | `/v5/market/tickers` | `category=linear, symbol` |
| Trade history | GET | `/v5/execution/list` | `category=linear, symbol, startTime, endTime` |

**Order types for Karim:**
- Market order: `orderType=Market, side=Buy/Sell, qty=size_coins`
- Stop loss: `orderType=Market, triggerPrice=stop_price, triggerDirection=1(above)/2(below)`
- Take profit: `orderType=Limit, price=tp_price, reduceOnly=true`

**Paper mode implementation:**
- Simulates fills at last known price + configurable slippage
- Maintains local dicts: `_positions`, `_orders`, `_balance`, `_trade_history`
- All methods work identically to live but against local state
- `ping()` always returns True

**Testnet mode:**
- Uses real Bybit testnet API
- Requires testnet API keys (free from Bybit)
- Real order matching with testnet funds

### 13.3 Binance Futures API (Fallback)

**Base URL:** `https://fapi.binance.com`
**Testnet:** `https://testnet.binancefuture.com`

**Authentication:** HMAC-SHA256 signature on query string.

**Key endpoints:**

| Action | Method | Endpoint |
|--------|--------|----------|
| Place order | POST | `/fapi/v1/order` |
| Cancel order | DELETE | `/fapi/v1/order` |
| Get position | GET | `/fapi/v2/positionRisk` |
| Set leverage | POST | `/fapi/v1/leverage` |
| Get balance | GET | `/fapi/v2/balance` |
| Trade history | GET | `/fapi/v1/userTrades` |

Same paper/testnet/live pattern as Bybit.

---

## 14. ERROR HANDLING PHILOSOPHY — FAIL SAFE

### 14.1 Error Response Matrix

| Error Category | Specific Error | Response |
|----------------|---------------|----------|
| **WebSocket** | Disconnect | Reconnect (3 retries: 5s, 10s, 20s). If still failed: halt, alert CRITICAL |
| **WebSocket** | Stale data (no message > threshold) | Halt trading, attempt reconnect, alert |
| **REST** | Timeout (>10s) | Retry 3x with 2s delay. If still failed: use cached data, alert WARNING |
| **REST** | Rate limit (429) | Back off 30s. Retry. Alert if persistent. |
| **REST** | Auth error (401/403) | Halt, alert CRITICAL: "API key issue" |
| **Broker** | Order rejected | ABORT entry. Log reason. Alert. Do NOT retry with different params. |
| **Broker** | Order timeout | Cancel pending. Check if filled via get_position. Act on actual state. |
| **Broker** | Partial fill | Adjust position to actual fill size. Recalculate stops/TPs. Place adjusted orders. |
| **Broker** | Stop placement failed | **EMERGENCY MARKET CLOSE.** Alert CRITICAL. This is the highest severity error. |
| **Broker** | TP placement failed | Set up local TP monitoring. Alert WARNING. |
| **Broker** | Insufficient margin | ABORT. Alert: "Insufficient margin for {size} at {leverage}x". Do NOT downsize. |
| **State** | Internal ≠ exchange position | Reconciliation handles. See Section 15. |
| **State** | SQLite write failure | Retry 3x. If failed: keep in memory, alert WARNING. |
| **Network** | Full internet loss | Exchange-side stop protects position. On reconnect: reconcile. Alert on reconnect. |
| **System** | Crash (kill -9) | On restart: recovery sequence (Section 15). Exchange-side stop protects. |
| **Data** | Unexpected/malformed | Log raw payload. Ignore message. Do NOT crash. Alert if repeated. |

### 14.2 Watchdog Coroutine

```python
async def watchdog_loop(state: TradingState, ws_manager: WebSocketManager, broker: BaseBroker):
    failure_count = 0
    while True:
        await asyncio.sleep(10)
        
        checks = {
            "websocket_1m": ws_manager.is_stale("btcusdt@kline_1m", 90),
            "websocket_ticker": ws_manager.is_stale("btcusdt@ticker", 30),
            "websocket_book": ws_manager.is_stale("btcusdt@bookTicker", 30),
            "exchange_ping": not await broker.ping(),
            "candle_5m_fresh": not await state.candle_store.is_fresh("5m", 330),
            "reconcile_recent": (utcnow() - state.last_reconcile_time).seconds > 300,
        }
        
        any_failed = any(checks.values())
        
        if any_failed:
            failure_count += 1
            failed = [k for k, v in checks.items() if v]
            log.warning("watchdog_failure", count=failure_count, failed=failed)
            
            if failure_count >= 3:
                state.data_feed_healthy = False
                await alert_dispatcher.send("CRITICAL", f"Watchdog: 3 consecutive failures. Trading halted. Failed: {failed}")
                # Attempt recovery
                for stream in failed:
                    if "websocket" in stream:
                        await ws_manager.reconnect(stream.replace("websocket_", ""))
        else:
            if failure_count > 0:
                log.info("watchdog_recovered", after_failures=failure_count)
                state.data_feed_healthy = True
            failure_count = 0
```

---

## 15. CRASH RECOVERY + POSITION RECONCILIATION

### 15.1 Startup Recovery Sequence

```python
async def startup_recovery(config, broker, candle_store, state):
    """Called on every startup. Handles both fresh start and crash recovery."""
    
    # 1. Load persisted state from SQLite
    saved_state = await load_state_from_db()
    
    # 2. Connect to exchange
    connected = await broker.connect()
    if not connected:
        raise RuntimeError("Cannot connect to exchange on startup")
    
    # 3. Query exchange for actual positions
    exchange_positions = await broker.get_all_positions()
    
    # 4. Compare to saved state
    for instrument in config["instruments"]:
        exchange_pos = exchange_positions.get(instrument)
        saved_pos = saved_state.open_positions.get(instrument) if saved_state else None
        
        if exchange_pos and not saved_pos:
            # ORPHANED: Exchange has position we don't know about
            log.critical("orphaned_position", instrument=instrument, pos=exchange_pos)
            
            # Verify stop exists
            if not await broker.has_stop_order(instrument):
                emergency_stop = calculate_emergency_stop(exchange_pos, config)
                await broker.place_emergency_stop(instrument, emergency_stop)
                log.critical("emergency_stop_placed", stop=emergency_stop)
            
            # Load into internal state
            state.open_positions[instrument] = exchange_pos
            await alert("CRITICAL", f"Orphaned {instrument} position recovered. Stop verified.")
            
        elif saved_pos and not exchange_pos:
            # CLOSED WHILE DOWN: Position was stopped out or liquidated
            trades = await broker.get_recent_trades(instrument, since=saved_pos.opened_at)
            exit_info = find_exit_from_trades(trades, saved_pos)
            
            if exit_info:
                log.warning("position_closed_while_offline", exit=exit_info)
                record_trade_result(saved_pos, exit_info)
                await alert("WARNING", f"{instrument} closed while offline. Exit: {exit_info}")
            else:
                log.warning("position_vanished", instrument=instrument)
                await alert("CRITICAL", f"{instrument} position vanished. No exit found in trade history.")
            
            state.open_positions.pop(instrument, None)
            
        elif exchange_pos and saved_pos:
            # BOTH EXIST: Verify they match
            if abs(exchange_pos.size - saved_pos.size) > 0.0001:
                log.warning("size_mismatch", exchange=exchange_pos.size, saved=saved_pos.size)
                state.open_positions[instrument] = exchange_pos  # Trust exchange
                await alert("WARNING", f"{instrument} size mismatch corrected")
            else:
                state.open_positions[instrument] = saved_pos  # Use our richer data
    
    # 5. Restore other state
    if saved_state:
        state.daily_pnl = saved_state.daily_pnl
        state.consecutive_losses = saved_state.consecutive_losses
        state.cooldown_until = saved_state.cooldown_until
    
    # 6. Backfill candle store
    for tf in ["1m", "5m", "15m", "1H", "4H"]:
        if not await candle_store.is_fresh(tf, max_age_for_tf(tf)):
            candles = await binance_rest.fetch_klines(instrument, tf, buffer_size_for_tf(tf))
            await candle_store.backfill(tf, candles)
            log.info("backfilled", timeframe=tf, count=len(candles))
    
    # 7. Wait for live data
    await wait_for_fresh_websocket_data(ws_manager, timeout=30)
    
    log.info("startup_recovery_complete", positions=len(state.open_positions))
```

### 15.2 Continuous Reconciliation (every 60 seconds)

Same logic as startup step 4, running continuously. See Section 8 for the pseudocode.

### 15.3 State Persistence

```python
class TradingState:
    async def persist(self):
        """Save all critical fields to SQLite. Called after every state change."""
        await db.execute("""
            INSERT OR REPLACE INTO state (key, value, updated_at) VALUES (?, ?, ?)
        """, ("positions", json.dumps(serialize_positions(self.open_positions)), utcnow()))
        # ... same for daily_pnl, consecutive_losses, cooldown_until, market_state, etc.
    
    @classmethod
    async def load(cls, db) -> "TradingState":
        """Restore from SQLite."""
        rows = await db.fetchall("SELECT key, value FROM state")
        state = cls()
        for key, value in rows:
            setattr(state, key, deserialize(key, value))
        return state
```

---

## 16. ALERTING AND NOTIFICATIONS

### 16.1 Channels

| Channel | Library | Auth |
|---------|---------|------|
| Telegram | httpx → `https://api.telegram.org/bot{token}/sendMessage` | Bot token + chat ID |
| Discord | httpx → webhook URL POST | Webhook URL |
| Web UI | WebSocket push to connected clients | None (local) |
| CLI | Print to stdout | None |

### 16.2 Alert Levels and Routing

| Level | Telegram | Discord | Web UI | CLI |
|-------|----------|---------|--------|-----|
| DEBUG | Only if min_level=DEBUG | No | Yes | Yes |
| INFO | Yes (default) | Only if min_level=INFO | Yes | Yes |
| WARNING | Yes | Yes (default) | Yes | Yes |
| CRITICAL | Yes (always) | Yes (always) | Yes (with sound) | Yes (with color) |

### 16.3 Message Templates

**Trade opened:**
```
📈 TRADE OPENED
Setup: FBAD SHORT
Entry: $87,200.00
Size: 0.00833 BTC ($726.66)
Leverage: 5x
Stop: $87,500.00 (0.34%)
TP1: $86,800.00
TP2: $85,800.00
Risk: $2.50 (0.5%)
Score: 0.68 (disp: 0.72, retrace: 0.61, fvg: 0.78)
Session: US
```

**TP1 hit:**
```
✅ TP1 HIT
BTCUSDT SHORT @ $86,800.00
Closed 50% (0.00417 BTC)
P&L: +$1.67 (+1.33R)
Stop → BE @ $87,250.00
Remaining targets TP2: $85,800.00
```

**Stopped out:**
```
🛑 STOPPED OUT
BTCUSDT SHORT @ $87,500.00
P&L: -$2.50 (-1.0R)
Duration: 23 min
Consecutive losses: 1/2
Daily P&L: -$2.50 (-0.5%)
```

**CRITICAL alert:**
```
🚨 CRITICAL: STOP ORDER FAILED
Instrument: BTCUSDT
Position: SHORT 0.00833 BTC
EMERGENCY MARKET CLOSE EXECUTED
Exit price: $87,150.00
ACTION REQUIRED: Verify position is flat
```

### 16.4 Implementation

```python
class AlertDispatcher:
    def __init__(self, config: dict):
        self.queue = asyncio.Queue()
        self.channels = []
        if config["notifications"]["telegram"]["enabled"]:
            self.channels.append(TelegramChannel(config))
        if config["notifications"]["discord"]["enabled"]:
            self.channels.append(DiscordChannel(config))
    
    async def send(self, level: str, message: str, title: str = None):
        """Fire-and-forget: enqueue alert, don't block caller."""
        await self.queue.put((level, title, message))
    
    async def dispatcher_loop(self):
        """Runs as async task. Processes queue, sends to channels."""
        while True:
            level, title, message = await self.queue.get()
            for channel in self.channels:
                if channel.should_send(level):
                    asyncio.create_task(channel.send(level, title, message))
```

Sends are `create_task` — never awaited. If Telegram is down, it fails silently with a log. Trading is never blocked by notification failures.

---

## 17. BACKTESTING ENGINE

### 17.1 Architecture

```
backtest/
├── data_loader.py       ← Download historical klines from Binance REST
├── replay_engine.py     ← Feed candles one-at-a-time through the pipeline
├── paper_executor.py    ← Simulate fills with slippage
├── result_aggregator.py ← Compute all performance metrics
└── report.py            ← Output to console, JSON, HTML
```

### 17.2 Critical Rules

1. **Same code.** The backtester imports and uses the exact same `StructureEngine`, `LiquidityEngine`, `DisplacementEngine`, `RetraceEngine`, `FVGEngine`, `MarketStateClassifier`, `SetupDetector`, and `RiskGovernor` classes as live trading. Zero separate logic.
2. **No look-ahead.** At simulated bar N, only candles 0 through N are visible.
3. **Realistic fills.** Entry: candle close + (slippage% × direction). Stop: stop_price + slippage against. TP: tp_price - slippage against.
4. **Intra-candle check.** If stop AND TP are both within the same candle's high-low range, assume stop hit first (worst case).
5. **Session + event filters.** Backtests respect session rules and central bank halts using historical timestamps.
6. **Multi-TF sync.** When replaying 5m candles, the 1H/4H data used is only from candles that were CLOSED before the current 5m candle's time.

### 17.3 Data Loader

```python
async def fetch_historical(symbol: str, interval: str, start_date: str, end_date: str) -> list[Candle]:
    """
    Downloads historical klines from Binance REST API.
    Handles pagination (max 1000 candles per request).
    Stores in SQLite to avoid re-downloading.
    
    Example: fetch_historical("BTCUSDT", "5m", "2025-09-24", "2026-03-24")
    → Returns ~52,000 5m candles (180 days × 288 per day)
    """
```

### 17.4 Replay Engine

```python
class ReplayEngine:
    def __init__(self, modules, config):
        # Uses the SAME module instances as live trading
        self.market_state_classifier = modules["market_state"]
        self.setup_detector = modules["setup_detector"]
        self.risk_governor = modules["risk_governor"]
        self.paper_executor = PaperExecutor(config)
    
    async def run(self, candles_by_tf: dict[str, list[Candle]]) -> BacktestResult:
        """
        Replays candles one-at-a-time:
        1. For each 5m candle (chronologically):
           a. Build candle buffer up to this point (no future data)
           b. Find the most recent CLOSED 1H and 4H candles before this 5m time
           c. Run Layer 1 with this constrained view
           d. If state != no_trade: run Layer 2
           e. If signal: run risk checks, simulate fill
           f. Check open position management (stops, TPs)
        2. Collect all simulated trades
        3. Compute metrics via ResultAggregator
        """
```

### 17.5 Metrics (BacktestResult)

```python
@dataclass
class BacktestResult:
    setup_type: str
    instrument: str
    period_start: datetime
    period_end: datetime
    total_bars: int
    
    # Counts
    total_signals: int        # Setups detected (before risk filter)
    total_trades: int         # Actually executed
    wins: int
    losses: int
    breakevens: int           # P&L within ±0.1R
    winrate_pct: float
    
    # P&L
    total_pnl_usd: float
    total_pnl_pct: float      # As % of starting capital
    avg_win_usd: float
    avg_loss_usd: float
    largest_win_usd: float
    largest_loss_usd: float
    profit_factor: float       # gross_profit / gross_loss (>1 = profitable)
    
    # Risk
    avg_r_multiple: float      # Average R per trade
    best_r: float
    worst_r: float
    max_consecutive_wins: int
    max_consecutive_losses: int
    max_drawdown_pct: float    # Peak-to-trough as % of equity
    max_drawdown_usd: float
    
    # Advanced
    sharpe_ratio: float        # Annualized (risk-free rate = 0)
    sortino_ratio: float       # Only downside deviation
    calmar_ratio: float        # Annual return / max drawdown
    
    # Efficiency
    avg_trade_duration_minutes: float
    median_trade_duration_minutes: float
    longest_trade_minutes: float
    signals_skipped: int
    skip_reasons: dict[str, int]   # reason → count
    
    # Equity curve
    equity_curve: list[tuple[datetime, float]]  # (time, equity) for charting
    
    # Per-trade detail
    trades: list[TradeLog]
```

### 17.6 Minimum Thresholds

| Setup | Min Period | Min Trades | Min Winrate | Min PF | Max DD |
|-------|-----------|------------|-------------|--------|--------|
| FBAD | 180 days | 30 | 45% | 1.3 | 10% |
| Failed Reclaim | 180 days | 20 | 40% | 1.2 | 12% |
| HTF Continuation | 180 days | 15 | 45% | 1.3 | 10% |

If thresholds not met → setup DISABLED in live/paper mode with alert to user.

---

## 18. LOGGING AND TRADE JOURNAL

### 18.1 TradeLog (every signal, taken or not)

```python
@dataclass
class TradeLog:
    # Identity
    trade_id: str                  # "T-YYYYMMDD-NNN" format
    timestamp: datetime
    instrument: str
    
    # Layer 1 Context
    market_state: str
    htf_bias: str
    ltf_bias: str
    session: str
    atr_value: float
    atr_vs_avg: float
    ema_21: float
    ema_50: float
    ema_200: float
    structure_sequence: str        # Serialized last 4 swings
    
    # Layer 2 Setup
    setup_type: str
    combined_score: float
    displacement_strength: float
    retrace_quality: float
    fvg_quality: float | None
    sweep_details: dict | None     # Serialized LiquiditySweep
    displacement_details: dict | None
    retrace_details: dict | None
    fvg_details: dict | None
    
    # Layer 3+4 Execution
    signal_generated: bool
    trade_taken: bool
    skip_reason: str | None
    risk_check_results: dict | None  # All 12 checks with pass/fail
    entry_price: float | None
    stop_price: float | None
    tp1_price: float | None
    tp2_price: float | None
    position_size_coins: float | None
    notional_usd: float | None
    leverage: float | None
    risk_usd: float | None
    
    # Outcome
    exit_price: float | None
    exit_reason: str | None
    pnl_usd: float | None
    pnl_pct: float | None
    r_multiple: float | None
    duration_minutes: int | None
    tp1_hit: bool | None
    tp1_time: datetime | None
    
    # Reasoning
    reasoning_chain: str
    knowledge_base_refs: list[str]
```

### 18.2 Structured Logging

Use `structlog` for all application logging:
```python
import structlog
log = structlog.get_logger()

log.info("engine_cycle", market_state="distribution_after_sweep", htf_bias="bearish", signals=1)
log.warning("risk_blocked", reason="daily_loss_limit", daily_pnl=-1.52)
log.critical("stop_order_failed", instrument="BTCUSDT", action="emergency_close")
```

All log output in JSON format for machine parsing. Written to `logs/karim.log` (rotating, 10MB max, keep 5 files).

---

## 19. DATABASE SCHEMA — FULL SQLite DDL

```sql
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

CREATE INDEX idx_trade_log_timestamp ON trade_log(timestamp);
CREATE INDEX idx_trade_log_instrument ON trade_log(instrument);
CREATE INDEX idx_trade_log_setup ON trade_log(setup_type);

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

CREATE INDEX idx_candles_lookup ON candles(instrument, timeframe, timestamp DESC);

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

CREATE INDEX idx_knowledge_category ON knowledge(category, active);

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

CREATE INDEX idx_fvgs_active ON fvgs(instrument, state) WHERE state IN ('unmitigated', 'partially_mitigated');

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

CREATE INDEX idx_events_time ON economic_events(scheduled_time);
```

---

## 20. CONFIGURABLE INPUTS — COMPLETE YAML

```yaml
karim:
  # ═══════════════════════════════════════════
  # IDENTITY
  # ═══════════════════════════════════════════
  mode: "signal_only"              # signal_only | paper | live_small | live_full
  instruments: ["BTCUSDT"]
  allocated_capital: 500           # USD — separate bankroll, user specifies
  live_small_max_size_usd: 10      # Max position notional in live_small mode

  # ═══════════════════════════════════════════
  # EXCHANGE
  # ═══════════════════════════════════════════
  primary_exchange: "bybit"
  fallback_exchange: "binance"
  leverage: 5
  max_leverage: 10
  paper_slippage_pct: 0.02         # Slippage for paper/backtest fills
  stop_buffer_pct: 0.15            # Buffer added to displacement extreme for stop

  # ═══════════════════════════════════════════
  # SESSIONS
  # ═══════════════════════════════════════════
  asia_start_utc: "00:00"
  asia_end_utc: "09:00"
  london_start_utc: "08:00"
  london_end_utc: "16:30"
  us_start_utc: "13:30"
  us_end_utc: "21:00"

  # ═══════════════════════════════════════════
  # CENTRAL BANK HALTS
  # ═══════════════════════════════════════════
  halt_before_event_minutes: 15
  halt_after_event_minutes: 30

  # ═══════════════════════════════════════════
  # STRUCTURE (Module A)
  # ═══════════════════════════════════════════
  swing_pivot_length: 5
  htf_bias_timeframes: ["4H", "1H"]
  setup_timeframes: ["15m", "5m"]
  entry_timeframes: ["5m", "1m"]
  min_structure_break_pct: 0.1     # Minimum % move to confirm structure break
  ema_periods: [21, 50, 200]

  # ═══════════════════════════════════════════
  # SWEEP (Module B)
  # ═══════════════════════════════════════════
  min_sweep_distance_pct: 0.1      # Min % price must exceed level by
  sweep_reclaim_window_candles: 3  # Max candles to close back inside
  equal_highs_tolerance_pct: 0.05  # Within this % = "equal"
  level_types:
    - swing_high
    - swing_low
    - session_high
    - session_low
    - equal_highs
    - equal_lows
    - prior_day_hl
    - prior_week_hl

  # ═══════════════════════════════════════════
  # DISPLACEMENT (Module C)
  # ═══════════════════════════════════════════
  body_multiple: 1.8               # Candle body must be > this × avg body
  atr_multiple: 1.5                # Net move must be > this × ATR
  min_body_wick_ratio: 0.6         # Displacement candle body > 60% of range
  max_overlap_score: 0.3           # Overlap must be below this
  atr_period: 14                   # ATR calculation period
  avg_body_period: 20              # Rolling average body size period
  displacement_min_strength: 0.50  # Minimum strength score to qualify

  # ═══════════════════════════════════════════
  # RETRACE (Module D)
  # ═══════════════════════════════════════════
  retrace_zone_min_pct: 38.2
  retrace_zone_max_pct: 61.8
  retrace_disqualify_min_pct: 23.6   # Below this = too shallow, disqualified
  retrace_disqualify_max_pct: 78.6   # Above this = too deep, disqualified
  ema_interaction_periods: [21, 50]
  ema_rejection_tolerance_pct: 0.2   # Within this % of EMA = "at EMA"
  overlap_threshold: 0.5             # Retrace overlap must be above this
  volume_contraction_threshold: 0.7  # Retrace vol / displacement vol must be below this
  retrace_min_quality: 0.45          # Minimum quality score

  # ═══════════════════════════════════════════
  # FVG (Module E)
  # ═══════════════════════════════════════════
  fvg_min_size_atr_multiple: 0.3   # FVG must be at least this × ATR
  fvg_max_age_candles: 100         # FVGs older than this are removed
  fvg_premium_discount_filter: true # Only trade FVGs in correct zone
  fvg_min_quality: 0.40            # Minimum FVG quality score
  fvg_stack_overlap_pct: 50        # % overlap to consider FVGs "stacked"

  # ═══════════════════════════════════════════
  # COMBINED SETUP SCORING
  # ═══════════════════════════════════════════
  combined_score_min: 0.50
  combined_weights:
    displacement: 0.35
    retrace: 0.40
    fvg: 0.25

  # ═══════════════════════════════════════════
  # EXECUTION (Layer 3)
  # ═══════════════════════════════════════════
  entry_type: "market"             # market | limit
  confirmation_timeframe: "5m"     # Wait for close on this TF
  max_slippage_pct: 0.1            # Abort if price moved > this from trigger
  extended_move_filter_atr: 2.0    # Abort if price extended > this × ATR
  stop_placement: "exchange"       # ALWAYS "exchange" — never "local"

  # ═══════════════════════════════════════════
  # RISK (Layer 4)
  # ═══════════════════════════════════════════
  risk_per_trade_pct: 0.5          # % of capital risked per trade
  max_daily_drawdown_pct: 1.5      # Stop trading after this % daily loss
  max_consecutive_losses: 2        # Stop after N consecutive losses
  cooldown_minutes: 30             # Cooldown period after max consecutive losses
  max_open_btc_positions: 1
  max_open_eth_positions: 1
  max_stop_distance_pct: 2.0       # No trade if stop > this % from entry
  max_spread_pct: 0.05             # No trade if spread > this %

  # ═══════════════════════════════════════════
  # TRADE MANAGEMENT
  # ═══════════════════════════════════════════
  tp1_target: "displacement_origin"  # Where TP1 is placed
  tp2_target: "next_htf_liquidity"   # Where TP2 is placed
  tp2_fallback_r: 2.0               # If no clear TP2: use this R multiple
  partial_close_at_tp1_pct: 50       # Close this % at TP1
  breakeven_offset_pct: 0.05         # Move stop to entry + this %
  trailing_method: "structure"       # structure | atr | fixed
  trailing_atr_multiplier: 0.5      # Min trail distance = this × ATR
  trailing_atr_buffer: 0.2          # Buffer added to swing for trail stop
  max_trade_duration_hours: 4        # Time stop: exit after this many hours
  max_trade_duration_15m_hours: 12   # Time stop for 15m entry TF

  # ═══════════════════════════════════════════
  # DATA
  # ═══════════════════════════════════════════
  binance_ws_base: "wss://stream.binance.com:9443/ws/"
  binance_rest_base: "https://api.binance.com"
  binance_futures_rest: "https://fapi.binance.com"
  
  websocket_staleness:
    kline_1m: 90                   # seconds
    kline_5m: 330                  # 5.5 minutes
    ticker: 30
    book_ticker: 30
  
  rest_staleness:
    htf_klines: 300                # 5 minutes
  
  rest_poll_interval_seconds: 60
  rest_timeout_seconds: 10
  rest_max_retries: 3
  rest_retry_delay_seconds: 2
  rest_rate_limit_per_second: 10
  
  candle_buffers:
    "1m": 500
    "5m": 300
    "15m": 200
    "1H": 168
    "4H": 120

  # ═══════════════════════════════════════════
  # RECONCILIATION
  # ═══════════════════════════════════════════
  reconciliation_interval_seconds: 60

  # ═══════════════════════════════════════════
  # CHAT
  # ═══════════════════════════════════════════
  web_ui_port: 7777
  web_ui_host: "0.0.0.0"
  enable_cli_chat: true
  dashboard_push_interval_seconds: 2

  # ═══════════════════════════════════════════
  # NOTIFICATIONS
  # ═══════════════════════════════════════════
  notifications:
    telegram:
      enabled: true
      bot_token: "${TELEGRAM_BOT_TOKEN}"
      chat_id: "${TELEGRAM_CHAT_ID}"
      min_level: "INFO"
    discord:
      enabled: false
      webhook_url: "${DISCORD_WEBHOOK_URL}"
      min_level: "WARNING"
    signal_mode_notify: true

  # ═══════════════════════════════════════════
  # KNOWLEDGE BASE
  # ═══════════════════════════════════════════
  knowledge_base_path: "database/karim.db"   # Same DB file

  # ═══════════════════════════════════════════
  # BACKTEST
  # ═══════════════════════════════════════════
  backtest_default_slippage_pct: 0.02
  backtest_min_period_days: 180
  backtest_data_cache_path: "database/karim.db"  # Historical data cached in same DB

  # ═══════════════════════════════════════════
  # LOGGING
  # ═══════════════════════════════════════════
  log_file: "logs/karim.log"
  log_max_bytes: 10485760          # 10MB
  log_backup_count: 5
  log_level: "INFO"
  log_format: "json"
```

---

## 21. DIRECTORY STRUCTURE

```
karim/
├── main.py                          ← Entry point
├── config.yaml                      ← All parameters
├── requirements.txt                 ← Python deps
├── .env.example                     ← API keys template
├── .gitignore
├── README.md
│
├── core/
│   ├── __init__.py
│   ├── engine.py                    ← Main async trading engine loop
│   ├── state.py                     ← TradingState + persistence
│   ├── session_manager.py           ← Session time logic
│   ├── event_calendar.py            ← Central bank halt logic
│   ├── knowledge_base.py            ← Teachable memory (SQLite)
│   ├── watchdog.py                  ← Health monitoring
│   └── recovery.py                  ← Startup recovery + reconciliation
│
├── modules/
│   ├── __init__.py
│   ├── structure.py                 ← Module A
│   ├── liquidity.py                 ← Module B
│   ├── displacement.py              ← Module C
│   ├── retrace.py                   ← Module D
│   ├── fvg.py                       ← Module E
│   ├── market_state.py              ← Layer 1
│   ├── setup_detector.py            ← Layer 2
│   └── scoring.py                   ← All composite score formulas
│
├── execution/
│   ├── __init__.py
│   ├── executor.py                  ← Module F
│   ├── trade_manager.py             ← Position monitoring + trailing
│   ├── risk.py                      ← Module G
│   └── reconciliation.py            ← Position reconciliation loop
│
├── brokers/
│   ├── __init__.py
│   ├── base_broker.py               ← Abstract interface
│   ├── bybit_broker.py              ← Bybit V5
│   └── binance_broker.py            ← Binance Futures
│
├── data/
│   ├── __init__.py
│   ├── websocket_manager.py         ← WS connection + reconnect
│   ├── binance_ws.py                ← Binance WS streams
│   ├── binance_rest.py              ← Binance REST
│   ├── candle_store.py              ← SQLite candle cache
│   └── calendar_fetcher.py          ← Economic calendar
│
├── backtest/
│   ├── __init__.py
│   ├── data_loader.py               ← Historical klines
│   ├── replay_engine.py             ← Candle replay
│   ├── paper_executor.py            ← Fill simulation
│   ├── result_aggregator.py         ← Metrics
│   └── report.py                    ← Output
│
├── chat/
│   ├── __init__.py
│   ├── server.py                    ← FastAPI
│   ├── cli.py                       ← Terminal chat
│   ├── commands.py                  ← Command parser
│   ├── responder.py                 ← NL response builder
│   └── static/
│       ├── index.html
│       ├── app.js
│       └── style.css
│
├── alerts/
│   ├── __init__.py
│   ├── dispatcher.py
│   ├── telegram_bot.py
│   └── discord_webhook.py
│
├── models/
│   ├── __init__.py
│   └── schemas.py                   ← All dataclasses
│
├── logging/
│   ├── __init__.py
│   ├── trade_log.py
│   └── reasoning.py
│
├── database/
│   ├── karim.db                     ← SQLite
│   └── schema.sql                   ← DDL from Section 19
│
├── logs/
│   └── karim.log
│
├── bridge/
│   ├── __init__.py
│   └── alfred_adapter.py
│
└── tests/
    ├── __init__.py
    ├── conftest.py                  ← Shared fixtures (mock candles, configs)
    ├── test_scoring.py
    ├── test_structure.py
    ├── test_liquidity.py
    ├── test_displacement.py
    ├── test_retrace.py
    ├── test_fvg.py
    ├── test_market_state.py
    ├── test_setup_detector.py
    ├── test_session_manager.py
    ├── test_event_calendar.py
    ├── test_knowledge_base.py
    ├── test_risk.py
    ├── test_execution.py
    ├── test_trade_manager.py
    ├── test_reconciliation.py
    ├── test_recovery.py
    ├── test_brokers.py
    ├── test_websocket.py
    ├── test_candle_store.py
    ├── test_chat_commands.py
    ├── test_alerts.py
    ├── test_backtest.py
    ├── test_state.py
    └── test_integration.py
```

---

## 22. BUILD ORDER

### Phase 1: Foundation
1. Project scaffold + directories + `__init__.py` files
2. `requirements.txt` + `config.yaml` + `.env.example` + `.gitignore`
3. `database/schema.sql` — full DDL from Section 19
4. `models/schemas.py` — every dataclass
5. `modules/scoring.py` — all 4 score formulas
6. `tests/conftest.py` — shared test fixtures (mock candles, configs)
7. `tests/test_scoring.py`

### Phase 2: Data Layer
8. `data/websocket_manager.py` + `tests/test_websocket.py`
9. `data/binance_ws.py` (kline parsing, ticker, book ticker)
10. `data/binance_rest.py` (klines, funding, OI, historical)
11. `data/candle_store.py` + `tests/test_candle_store.py`
12. `core/session_manager.py` + `tests/test_session_manager.py`
13. `core/event_calendar.py` + `data/calendar_fetcher.py` + `tests/test_event_calendar.py`
14. `core/state.py` (TradingState + persistence) + `tests/test_state.py`
15. `core/watchdog.py`

### Phase 3: Analysis Modules
16. `modules/structure.py` + `tests/test_structure.py`
17. `modules/liquidity.py` + `tests/test_liquidity.py`
18. `modules/displacement.py` + `tests/test_displacement.py`
19. `modules/retrace.py` + `tests/test_retrace.py`
20. `modules/fvg.py` + `tests/test_fvg.py`
21. `modules/market_state.py` + `tests/test_market_state.py`
22. `modules/setup_detector.py` + `tests/test_setup_detector.py`

### Phase 4: Execution + Risk
23. `brokers/base_broker.py`
24. `brokers/bybit_broker.py` (paper mode) + `tests/test_brokers.py`
25. `brokers/binance_broker.py` (paper mode)
26. `execution/risk.py` + `tests/test_risk.py`
27. `execution/executor.py` + `tests/test_execution.py`
28. `execution/trade_manager.py` + `tests/test_trade_manager.py`
29. `execution/reconciliation.py` + `tests/test_reconciliation.py`
30. `core/recovery.py` + `tests/test_recovery.py`

### Phase 5: Chat + Alerts
31. `core/knowledge_base.py` + `tests/test_knowledge_base.py`
32. `chat/commands.py` + `tests/test_chat_commands.py`
33. `logging/reasoning.py` + `logging/trade_log.py`
34. `alerts/dispatcher.py` + `alerts/telegram_bot.py` + `alerts/discord_webhook.py` + `tests/test_alerts.py`
35. `chat/responder.py`
36. `chat/server.py` (FastAPI + WebSocket)
37. `chat/static/` (index.html, app.js, style.css)
38. `chat/cli.py`

### Phase 6: Backtesting
39. `backtest/data_loader.py`
40. `backtest/replay_engine.py`
41. `backtest/paper_executor.py`
42. `backtest/result_aggregator.py` + `backtest/report.py`
43. `tests/test_backtest.py`
44. Run FBAD backtest on 180 days BTCUSDT

### Phase 7: Integration
45. `core/engine.py` (main loop wiring)
46. `main.py` (entry point, all async tasks)
47. `tests/test_integration.py`
48. Deploy signal-only mode

### Phase 8: Validation
49. Run signal-only for 50+ signals
50. Switch to paper mode for 2+ weeks
51. Review via chat

### Phase 9: Optional
52. `bridge/alfred_adapter.py`
53. Bybit testnet mode
54. Live small mode

---

## 23. PHASED ROLLOUT

| Phase | Mode | Description | Exit Criteria |
|-------|------|-------------|---------------|
| 0 | Backtest | Validate setups on 180 days | Thresholds met (Section 17.6) |
| 1 | Signal Only | Log signals, no execution | 50+ signals reviewed |
| 2 | Paper | Simulated execution | 2 weeks, positive expectancy |
| 3 | Live Small | $10/trade max | 50+ real trades validated |
| 4 | Live Full | Full sizing | User approval |

---

## 24. CAPITAL ALLOCATION

**Separate bankroll.** Independent from Stratton Oakmont $1K fund.
**Amount:** User specifies before live. Placeholder $500.

---

## 25. ACCEPTANCE CRITERIA

### Per Phase

**Phase 1 (Foundation):**
- [ ] All dataclasses import cleanly
- [ ] Score formulas produce correct output for known inputs
- [ ] SQLite schema creates all tables without error

**Phase 2 (Data):**
- [ ] WebSocket connects, parses klines, stores closed candles
- [ ] Staleness detection triggers within threshold
- [ ] Session manager correct for all 6 time windows
- [ ] Event calendar correctly halts for monetary policy, not fiscal data
- [ ] TradingState persists and restores from SQLite

**Phase 3 (Analysis):**
- [ ] >90% test coverage per module
- [ ] Swing detection finds correct pivots on test data
- [ ] FVG detection, classification, and state lifecycle all correct
- [ ] Layer 1 classifies deterministically
- [ ] Layer 2 detects FBAD on known historical pattern

**Phase 4 (Execution):**
- [ ] Paper broker fills correctly
- [ ] Stop placed on exchange within 1s of fill
- [ ] All 12 risk checks work independently
- [ ] Position reconciliation detects mismatches
- [ ] Crash recovery restores from SQLite + exchange

**Phase 5 (Chat):**
- [ ] Web UI loads on port 7777
- [ ] All structured commands return correct data
- [ ] KB entries persist across restart
- [ ] User-taught levels appear in Module B output
- [ ] Telegram sends for all alert types
- [ ] /explain returns full natural language reasoning

**Phase 6 (Backtest):**
- [ ] Same module code as live (no separate logic)
- [ ] No look-ahead bias
- [ ] FBAD produces 30+ trades on 180 days
- [ ] Metrics meet minimum thresholds or setup disabled
- [ ] Equity curve generated

**Phase 7+ (Live):**
- [ ] Signal-only logs without executing
- [ ] Paper mode simulates against live prices
- [ ] Zero fabricated data anywhere
- [ ] Every signal has complete reasoning chain
- [ ] System recovers from kill -9

### Global

- [ ] No hardcoded prices/levels/thresholds — everything from config
- [ ] All data from live APIs — zero fabrication
- [ ] Stops ALWAYS on exchange, never local-only
- [ ] Only closed candles used for decisions
- [ ] Standalone — no Alfred dependency
- [ ] 20 no-trade filters all functional

---

## END OF SPECIFICATION v4.0

**This is the single source of truth for building Karim.**
**1,900+ lines because every omission is a production bug when money is on the line.**
**Follow it exactly. Deviate only with explicit user approval.**
**MOTHER_FAULT_LOG.md applies. Zero fabrication. Fail safe.**

# KARIM — BOOTSTRAP PROMPT FOR CLAUDE CODE
## Paste the contents of Section A into Claude Code. That's it.

---

## SETUP (you do this once, takes 2 minutes)

```bash
mkdir -p ~/karim
# Move the downloaded files into ~/karim/:
#   - KARIM_BUILD_SPEC_V4.md
#   - calendar_2026.json
# Then open Claude Code at ~/karim/
```

---

## SECTION A — PASTE THIS INTO CLAUDE CODE

Copy everything between the START and END markers below. Paste it as your first message in Claude Code.

--- START ---

Read the file KARIM_BUILD_SPEC_V4.md in this project directory. This is a 2,749-line production specification for a standalone crypto trading agent called Karim. Read the ENTIRE document before doing anything.

Also read calendar_2026.json — this is the 2026 central bank event calendar with 32 events (FED, ECB, PBOC).

You are building this system from scratch, end to end, in this directory. I will not be writing any code — you handle everything. Here are your instructions:

CRITICAL RULES:
- Read the FULL spec before writing any code (RULE-001)
- NEVER fabricate or fake any data (RULE-012)
- If you need to deviate from the spec, STOP and ask me (RULE-013)
- After completing each phase, run ALL tests and confirm 0 failures before moving on (RULE-002)
- Stops must ALWAYS be placed on the exchange, never local-only
- Only use CLOSED candles for analysis decisions
- This system handles real money on leverage — fail safe, never fail open

BUILD SEQUENCE — Execute these phases in order. Do not skip phases. Run tests between each phase. If tests fail, fix before proceeding.

PHASE 1 — FOUNDATION:
1. Create Python virtual environment (python3 -m venv venv) and install dependencies: pytest pytest-asyncio pytest-cov aiohttp websockets fastapi uvicorn[standard] pydantic pyyaml aiosqlite structlog httpx python-dotenv orjson
2. Create the complete directory structure from Section 21 of the spec with all __init__.py files
3. Create .gitignore, README.md, .env.example (with placeholders for BYBIT_API_KEY, BYBIT_API_SECRET, BYBIT_TESTNET=true, BINANCE_API_KEY, BINANCE_API_SECRET, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, DISCORD_WEBHOOK_URL, FRED_API_KEY)
4. Create config.yaml with the COMPLETE YAML from Section 20 of the spec — every parameter, every section
5. Create database/schema.sql with the EXACT SQL DDL from Section 19 — all 7 tables, all indexes
6. Create database/init_db.py that initializes the SQLite database from schema.sql
7. Copy calendar_2026.json to data/calendar_2026.json
8. Create requirements.txt with pinned versions: pydantic==2.10.6 pyyaml==6.0.2 python-dotenv==1.0.1 structlog==24.4.0 aiohttp==3.11.12 websockets==14.2 aiosqlite==0.21.0 fastapi==0.115.8 uvicorn[standard]==0.34.0 httpx==0.28.1 pytest==8.3.4 pytest-asyncio==0.25.3 pytest-cov==6.0.0 orjson==3.10.15
9. Create models/schemas.py with ALL 17 dataclasses from the spec: Candle, StructureState, LiquiditySweep, DisplacementEvent, RetraceQuality, FairValueGap, KnowledgeEntry, PositionSize, Fill, Position, Order, OrderBook, SetupSignal, TradeLog, BacktestResult, EconomicEvent, TradingState
10. Create modules/scoring.py with all 4 composite score formulas from Section 10 — EXACT implementations
11. Create tests/conftest.py with shared fixtures: make_candle(), make_candles(), default config
12. Create tests/test_scoring.py — comprehensive tests for all 4 score functions
13. Create core/config_loader.py — loads config.yaml + .env
14. Create core/session_manager.py — EXACT session logic from Section 6.1 with the truth table
15. Create tests/test_session_manager.py — test ALL 6 time windows plus boundaries
16. Create core/event_calendar.py + data/calendar_fetcher.py — central bank halt logic, loads from JSON + FRED API + ECB scrape
17. Create tests/test_event_calendar.py — test halt windows, fiscal vs monetary, multiple events
18. Create data/websocket_manager.py — generic async WS with auto-reconnect and staleness detection
19. Create data/binance_ws.py — parse Binance kline/ticker/bookTicker using EXACT formats from Section 7.1
20. Create data/binance_rest.py — klines, ticker, funding, OI, historical with rate limiting
21. Create data/candle_store.py — SQLite-backed rolling buffers per timeframe
22. Create tests/test_candle_store.py + tests/test_websocket.py
23. Create core/state.py — TradingState with persist/load/reset_daily/record_trade_result/to_dict
24. Create tests/test_state.py
25. Create core/watchdog.py — health monitoring every 10s, 3 failures = halt

Run: pytest tests/ -v --tb=short
Report the count of tests passed/failed. Do not proceed until 0 failures.

PHASE 2 — ANALYSIS MODULES:
26. Create modules/structure.py — Module A: swing detection (fractal), MSS detection, structure classification, EMA calculation. Full StructureEngine class.
27. Create tests/test_structure.py — test swing highs/lows, MSS bullish/bearish, classification, EMA
28. Create modules/liquidity.py — Module B: identify levels (swings, equal HL, session HL, day/week HL, KB levels), detect sweeps, session HL calculation. Full LiquidityEngine class.
29. Create tests/test_liquidity.py — test level identification, equal highs, sweep detection, KB injection, sorting
30. Create modules/displacement.py — Module C: detect displacement (5 criteria), ATR calculation, avg body. Full DisplacementEngine class.
31. Create tests/test_displacement.py — test detection, drift rejection, overlap rejection, strength scoring
32. Create modules/retrace.py — Module D: evaluate retrace quality (depth, overlap, body ratio, volume, EMA rejection, reclaim failure). Full RetraceEngine class.
33. Create tests/test_retrace.py — test corrective vs impulsive, depth zones, disqualifiers, scoring
34. Create modules/fvg.py — Module E: scan FVGs (3-candle), classify zones, track states (unmitigated→mitigated→inverted), detect stacked, cleanup old. Full FVGEngine class.
35. Create tests/test_fvg.py — test detection, zone classification, state lifecycle, stacking, cleanup, scoring
36. Create modules/market_state.py — Layer 1: MarketStateClassifier combining A+B. Returns (state, reasoning).
37. Create tests/test_market_state.py — test all 6 states, volatility filter, KB bias
38. Create modules/setup_detector.py — Layer 2: SetupDetector with FBAD (primary), Failed Reclaim, HTF Continuation. Combined scoring.
39. Create tests/test_setup_detector.py — test FBAD end-to-end, compatibility filtering, score gating

Run: pytest tests/ -v --tb=short
Report count. Do not proceed until 0 failures.

PHASE 3 — EXECUTION + RISK:
40. Create brokers/base_broker.py — abstract interface from Section 13.1
41. Create brokers/bybit_broker.py — paper mode with simulated fills, slippage, local position tracking
42. Create brokers/binance_broker.py — same paper mode pattern
43. Create tests/test_brokers.py — test open/close/modify/partial/balance/ping
44. Create execution/risk.py — RiskGovernor with ALL 12 pre-trade checks from spec + position sizing formula
45. Create tests/test_risk.py — test each of 12 checks individually + position sizing
46. Create execution/executor.py — ExecutionEngine: 16-step flow, primary/fallback, stop placement, emergency close
47. Create tests/test_execution.py — test success, slippage abort, extended move, fallback, stop failure
48. Create execution/trade_manager.py — TradeManager: monitor positions, TP1 partial + BE, trailing stop (structure method), invalidation, time stop
49. Create tests/test_trade_manager.py — test TP1, TP2, stop out, invalidation, trailing, time stop
50. Create execution/reconciliation.py — position reconciliation every 60s: orphan detection, external close, size mismatch
51. Create core/recovery.py — startup recovery: load state, check exchange, handle mismatches, backfill candles
52. Create tests/test_reconciliation.py + tests/test_recovery.py

Run: pytest tests/ -v --tb=short
Report count. Do not proceed until 0 failures.

PHASE 4 — CHAT + ALERTS:
53. Create core/knowledge_base.py — SQLite-backed teachable memory with full CRUD, expiry, reference counting
54. Create tests/test_knowledge_base.py
55. Create chat/commands.py — CommandParser with ALL structured commands from Section 4.3: /status, /why, /state, /levels, /fvgs, /risk, /config, /halt, /resume, /teach (with all 5 category parsers), /forget, /knowledge, /history, /explain, /performance, /reconcile, /alerts, /position, /help, /backtest
56. Create chat/responder.py — natural language response builder, /explain narrative
57. Create tests/test_chat_commands.py — test /status, /teach level+rule+avoid+bias+pattern, /config, /halt, /history, /help
58. Create logging/reasoning.py — ReasoningBuilder: generates full natural language trade reasoning
59. Create logging/trade_log.py — TradeLogWriter: SQLite CRUD for trade_log table
60. Create alerts/dispatcher.py — AlertDispatcher with async queue, level routing
61. Create alerts/telegram_bot.py — Telegram channel using httpx
62. Create alerts/discord_webhook.py — Discord channel using httpx
63. Create tests/test_alerts.py — test routing, filtering, failure handling
64. Create chat/server.py — FastAPI with: GET /, WebSocket /ws/chat, WebSocket /ws/dashboard (push every 2s), all REST endpoints from Section 4.1.3
65. Create chat/static/index.html — 4-panel layout from Section 4.1.1 wireframe: chat (left), dashboard (right), FVG/levels panel, trade log (bottom). Dark trading theme.
66. Create chat/static/app.js — WebSocket connections for chat + dashboard, message handling, UI updates
67. Create chat/static/style.css — dark theme, grid layout, responsive, color coded
68. Create chat/cli.py — async REPL connecting to WebSocket

Run: pytest tests/ -v --tb=short
Report count. Do not proceed until 0 failures.

PHASE 5 — BACKTESTING:
69. Create backtest/data_loader.py — fetch historical klines from Binance REST, cache in SQLite, handle pagination
70. Create backtest/replay_engine.py — feed candles one-at-a-time through SAME modules as live, multi-TF sync, no look-ahead
71. Create backtest/paper_executor.py — simulate fills with slippage, intra-candle stop priority
72. Create backtest/result_aggregator.py — compute ALL BacktestResult metrics: winrate, PF, Sharpe, Sortino, max DD, equity curve
73. Create backtest/report.py — console + JSON output
74. Create tests/test_backtest.py — test no-lookahead, fill slippage, stop priority, metrics calculation

Run: pytest tests/ -v --tb=short
Report count.

PHASE 6 — INTEGRATION:
75. Create core/engine.py — TradingEngine: main async loop triggered on 5m candle close, runs Layer 1→2→3→4, manages state, logs everything
76. Create main.py — entry point: creates all modules, loads config, starts all 8 async tasks (WS, REST poller, engine, trade manager, reconciliation, watchdog, FastAPI, alerts), handles SIGINT graceful shutdown
77. Create tests/test_integration.py — test full pipeline, session blocking, event halt, risk blocking, signal-only mode, KB integration, FVG lifecycle
78. Create start.sh — convenience startup script
79. Create a launchd plist template at deploy/com.karim.trading.plist for macOS auto-restart

Run: pytest tests/ -v --tb=short
Report FINAL count.

PHASE 7 — OPTIONAL ALFRED BRIDGE:
80. Create bridge/alfred_adapter.py — optional plugin to register as karim_004 in Alfred's registry, convert SetupSignal → TradeProposal

After completing all phases, give me:
1. Total test count and pass rate
2. Instructions for what I need to do manually (API keys, Telegram setup)
3. The exact command to start Karim
4. How to access the chat UI

Do NOT ask me questions during the build unless you genuinely cannot proceed without my input. Build everything, test everything, report at the end.

--- END ---

---

## SECTION B — WHAT YOU DO AFTER CLAUDE CODE FINISHES

Claude Code will build everything and tell you what manual steps remain. Those will be:

1. **API Keys** — Create accounts and paste keys into `~/karim/.env`:
   - Bybit testnet: Go to testnet.bybit.com → create account → API Management → create key → copy key+secret
   - Telegram bot: Message @BotFather on Telegram → /newbot → copy token → send message to bot → get chat ID from https://api.telegram.org/bot{TOKEN}/getUpdates
   - FRED (optional): https://fred.stlouisfed.org → create account → get API key
   - Binance and Discord are optional initially

2. **Start Karim:**
   ```bash
   cd ~/karim && source venv/bin/activate && python main.py
   ```

3. **Open chat:** Go to http://localhost:7777 in your browser

4. **For remote access (phone):** Install Tailscale on Mac + phone, run `tailscale up` on both, access via Tailscale IP

5. **Teach Karim from @Permabearxbt and @saiyanpxbt:**
   - Open their X profiles
   - For each trade idea/level/pattern, type into Karim's chat:
     - `/teach level 85000 major_support priority=5`
     - `/teach bias bearish distributing from 88k`
     - `/teach pattern 3 equal highs within 2% is high priority sweep target`
     - `/teach rule layer2 require displacement to break structure before entry`

6. **For production (survives Mac reboot):** Copy the launchd plist from `deploy/` to `~/Library/LaunchAgents/` and run `launchctl load`

That's it. Everything else is handled by Claude Code.

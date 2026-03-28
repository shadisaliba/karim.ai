"""FastAPI server — WebSocket chat, dashboard push, REST endpoints, charts, trade execution."""

import asyncio
import json
import os
import re
import uuid
import time as time_module
from datetime import datetime

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

import structlog

from models.schemas import TradingState
from chat.commands import CommandParser
from chat.responder import Responder
from chat.brain import KarimBrain
from core.state import state_to_dict

log = structlog.get_logger()


def create_app(state: TradingState = None, config: dict = None,
               knowledge_base=None, trade_log_writer=None, alert_dispatcher=None,
               candle_store=None, primary_broker=None) -> FastAPI:
    """Create the FastAPI application."""
    app = FastAPI(title="Karim", version="1.0")
    state = state or TradingState()
    config = config or {}
    parser = CommandParser()
    responder = Responder()
    brain = KarimBrain(config)

    static_dir = os.path.join(os.path.dirname(__file__), "static")

    # Serve static files
    if os.path.exists(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    # WebSocket connections
    dashboard_clients: list[WebSocket] = []
    candle_clients: list[tuple] = []  # (WebSocket, subscribed_timeframe)

    # Trade confirmation tokens (for live mode safety)
    pending_confirms: dict = {}  # {token: {payload, created_at}}

    @app.get("/")
    async def index():
        return FileResponse(os.path.join(static_dir, "index.html"))

    @app.get("/api/status")
    async def api_status():
        return JSONResponse(state_to_dict(state))

    @app.get("/api/trades")
    async def api_trades(limit: int = 50):
        if trade_log_writer:
            trades = await trade_log_writer.get_recent(limit)
            return JSONResponse(trades)
        return JSONResponse([])

    @app.get("/api/trades/{trade_id}")
    async def api_trade_detail(trade_id: str):
        if trade_log_writer:
            trade = await trade_log_writer.get_by_id(trade_id)
            return JSONResponse(trade or {})
        return JSONResponse({})

    @app.get("/api/levels")
    async def api_levels():
        safe_levels = []
        for lv in state.liquidity_levels:
            safe = dict(lv)
            # Convert datetime to string for JSON serialization
            if safe.get("time") and hasattr(safe["time"], "isoformat"):
                safe["time"] = safe["time"].isoformat()
            elif safe.get("time") and not isinstance(safe["time"], (str, int, float)):
                safe["time"] = str(safe["time"])
            safe_levels.append(safe)
        return JSONResponse(safe_levels)

    @app.get("/api/fvgs")
    async def api_fvgs():
        fvgs = []
        for f in state.active_fvgs:
            if hasattr(f, '__dict__'):
                fvgs.append({k: str(v) if isinstance(v, datetime) else v
                             for k, v in f.__dict__.items()})
        return JSONResponse(fvgs)

    @app.get("/api/config")
    async def api_config():
        # Strip any sensitive fields before sending to client
        safe = {k: v for k, v in config.get("karim", {}).items()
                if not any(s in k.lower() for s in ["key", "secret", "token", "password", "webhook"])}
        return JSONResponse(safe)

    @app.post("/api/config")
    async def api_config_update(body: dict):
        key = body.get("key")
        value = body.get("value")
        if key and value and "karim" in config:
            config["karim"][key] = value
            if key == "mode":
                state.mode = value
            return JSONResponse({"status": "ok", "key": key, "value": value})
        return JSONResponse({"error": "invalid"}, status_code=400)

    @app.get("/api/performance")
    async def api_performance():
        if trade_log_writer:
            trades = await trade_log_writer.get_recent(1000)
            return JSONResponse({"total": len(trades)})
        return JSONResponse({"total": 0})

    @app.get("/api/knowledge")
    async def api_knowledge():
        if knowledge_base:
            entries = await knowledge_base.get_all_active()
            return JSONResponse([{"id": e.id, "category": e.category, "content": e.content,
                                  "priority": e.priority, "price": e.price} for e in entries])
        return JSONResponse([])

    @app.post("/api/knowledge")
    async def api_knowledge_add(body: dict):
        return JSONResponse({"status": "use_chat"})

    @app.delete("/api/knowledge/{kb_id}")
    async def api_knowledge_delete(kb_id: str):
        if knowledge_base:
            await knowledge_base.deactivate(kb_id)
            return JSONResponse({"status": "deactivated", "id": kb_id})
        return JSONResponse({"error": "no_kb"}, status_code=500)

    @app.get("/api/signals")
    async def api_signals():
        return JSONResponse(state.signal_markers)

    @app.get("/api/health")
    async def api_health():
        return JSONResponse({
            "status": "ok" if state.data_feed_healthy else "unhealthy",
            "exchange": state.exchange_connected,
            "halted": state.is_halted,
        })

    @app.post("/api/halt")
    async def api_halt():
        state.is_halted = True
        state.halt_reason = "manual_halt"
        return JSONResponse({"status": "halted"})

    @app.post("/api/resume")
    async def api_resume():
        state.is_halted = False
        state.halt_reason = ""
        return JSONResponse({"status": "resumed"})

    @app.post("/api/reconcile")
    async def api_reconcile():
        return JSONResponse({"status": "reconciliation_requested"})

    # ─── Candle Endpoints ───
    @app.get("/api/candles/{timeframe}")
    async def api_candles(timeframe: str, limit: int = 300, instrument: str = "BTCUSDT"):
        if not candle_store:
            return JSONResponse({"error": "candle_store_unavailable"}, status_code=500)
        candles = await candle_store.get(timeframe, limit, instrument)
        data = []
        for c in candles:
            data.append({
                "time": int(c.timestamp.timestamp()),
                "open": c.open, "high": c.high, "low": c.low, "close": c.close,
                "volume": c.volume,
            })
        return JSONResponse(data)

    @app.get("/api/candles/{timeframe}/latest")
    async def api_candles_latest(timeframe: str, instrument: str = "BTCUSDT"):
        if not candle_store:
            return JSONResponse({"error": "candle_store_unavailable"}, status_code=500)
        c = await candle_store.get_latest(timeframe, instrument)
        if not c:
            return JSONResponse(None)
        return JSONResponse({
            "time": int(c.timestamp.timestamp()),
            "open": c.open, "high": c.high, "low": c.low, "close": c.close,
            "volume": c.volume,
        })

    # ─── Trade Execution Endpoints ───
    @app.post("/api/trade/long")
    async def api_trade_long(body: dict):
        return await _execute_trade("long", body, state, config, primary_broker,
                                     pending_confirms, alert_dispatcher)

    @app.post("/api/trade/short")
    async def api_trade_short(body: dict):
        return await _execute_trade("short", body, state, config, primary_broker,
                                     pending_confirms, alert_dispatcher)

    @app.post("/api/trade/close")
    async def api_trade_close(body: dict):
        if state.mode == "signal_only":
            return JSONResponse({"error": "signal_only_mode",
                                 "message": "Switch to paper or live mode first"}, status_code=400)
        if not primary_broker:
            return JSONResponse({"error": "no_broker"}, status_code=500)
        ticker = body.get("ticker", "BTCUSDT")
        pct = body.get("pct", 1.0)
        try:
            fill = await primary_broker.close_position(ticker, pct)
            # Remove from state if full close
            if pct >= 1.0 and ticker in state.open_positions:
                del state.open_positions[ticker]
            return JSONResponse({"status": "closed", "fill_price": fill.fill_price if fill else 0,
                                 "pct": pct})
        except Exception as e:
            return JSONResponse({"error": str(e)}, status_code=500)

    @app.post("/api/trade/modify-stop")
    async def api_trade_modify_stop(body: dict):
        if not primary_broker:
            return JSONResponse({"error": "no_broker"}, status_code=500)
        ticker = body.get("ticker", "BTCUSDT")
        new_stop = body.get("new_stop")
        if not new_stop:
            return JSONResponse({"error": "new_stop required"}, status_code=400)
        ok = await primary_broker.modify_stop(ticker, float(new_stop))
        if ok and ticker in state.open_positions:
            state.open_positions[ticker].stop_price = float(new_stop)
        return JSONResponse({"status": "modified" if ok else "failed", "new_stop": new_stop})

    # ─── Candle Broadcast (called from main.py) ───
    async def broadcast_candle(candle_data):
        """Push a candle update to all subscribed WebSocket clients."""
        tf = candle_data.timeframe if hasattr(candle_data, 'timeframe') else ""
        payload = json.dumps({
            "type": "candle_update",
            "data": {
                "time": int(candle_data.timestamp.timestamp()) if hasattr(candle_data, 'timestamp') else 0,
                "open": candle_data.open, "high": candle_data.high,
                "low": candle_data.low, "close": candle_data.close,
                "volume": candle_data.volume,
            },
            "is_closed": candle_data.is_closed if hasattr(candle_data, 'is_closed') else True,
            "timeframe": tf,
        })
        dead = []
        for i, (ws, sub_tf) in enumerate(candle_clients):
            if sub_tf == tf:
                try:
                    await ws.send_text(payload)
                except Exception:
                    dead.append(i)
        for i in reversed(dead):
            candle_clients.pop(i)

    app.broadcast_candle = broadcast_candle

    # WebSocket: Candle streaming
    @app.websocket("/ws/candles")
    async def ws_candles(ws: WebSocket):
        await ws.accept()
        sub_tf = "5m"  # default
        candle_clients.append((ws, sub_tf))
        idx = len(candle_clients) - 1
        try:
            while True:
                raw = await ws.receive_text()
                msg = json.loads(raw)
                if msg.get("action") == "subscribe":
                    new_tf = msg.get("timeframe", "5m")
                    # Update subscription
                    for i, (w, _) in enumerate(candle_clients):
                        if w is ws:
                            candle_clients[i] = (ws, new_tf)
                            break
                    await ws.send_text(json.dumps({"type": "subscribed", "timeframe": new_tf}))
        except (WebSocketDisconnect, Exception):
            candle_clients[:] = [(w, t) for w, t in candle_clients if w is not ws]

    # WebSocket: Chat
    @app.websocket("/ws/chat")
    async def ws_chat(ws: WebSocket):
        await ws.accept()
        try:
            while True:
                data = await ws.receive_text()
                msg = json.loads(data)
                content = msg.get("content", "")

                # Parse command or natural language
                parsed = parser.parse(content)
                if parsed:
                    response = await _handle_command(parsed, state, config, responder,
                                                     knowledge_base, trade_log_writer)
                else:
                    # Try LLM brain first, fall back to keyword matching
                    response = await brain.respond(content, state, config)
                    if response is None:
                        response = _handle_natural_language(content, state, config, responder)

                await ws.send_text(json.dumps({
                    "type": "response",
                    "content": response,
                    "timestamp": datetime.utcnow().isoformat(),
                }))
        except WebSocketDisconnect:
            pass

    # WebSocket: Dashboard push — only sends when state actually changed
    _last_state_hash = [None]

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(ws: WebSocket):
        await ws.accept()
        dashboard_clients.append(ws)
        try:
            while True:
                await asyncio.sleep(config.get("karim", {}).get("dashboard_push_interval_seconds", 2))
                data = state_to_dict(state)
                # Serialize once, hash to detect changes
                payload = json.dumps({"type": "state_update", "data": data})
                payload_hash = hash(payload)
                if payload_hash != _last_state_hash[0]:
                    _last_state_hash[0] = payload_hash
                    await ws.send_text(payload)
                else:
                    # Still send heartbeat every 10s even if unchanged
                    await ws.send_text(json.dumps({"type": "heartbeat"}))
        except (WebSocketDisconnect, Exception):
            if ws in dashboard_clients:
                dashboard_clients.remove(ws)

    return app


def _handle_natural_language(content: str, state, config, responder) -> str:
    """Handle non-command chat messages with natural language understanding."""
    lower = content.lower().strip()

    # Mode switching
    if any(phrase in lower for phrase in ["paper trad", "paper mode", "switch to paper", "start paper",
                                           "enable paper", "go paper"]):
        if "karim" in config:
            config["karim"]["mode"] = "paper"
        state.mode = "paper"
        return "Switched to PAPER trading mode. I'll simulate fills using Bybit testnet."

    if any(phrase in lower for phrase in ["signal only", "signal mode", "switch to signal",
                                           "stop trading", "just signals"]):
        if "karim" in config:
            config["karim"]["mode"] = "signal_only"
        state.mode = "signal_only"
        return "Switched to SIGNAL ONLY mode. I'll analyze and alert but won't place trades."

    if any(phrase in lower for phrase in ["go live", "live mode", "live trading", "real money",
                                           "switch to live"]):
        return ("To switch to live trading, use /config mode live_small explicitly. "
                "This requires exchange API keys and real capital at risk.")

    # Status queries
    if any(phrase in lower for phrase in ["how are you", "what's up", "status", "how's it going",
                                           "what's happening", "whats going on"]):
        return responder.status(state)

    if any(phrase in lower for phrase in ["what do you think", "explain", "what's your read",
                                           "market analysis", "your take", "thoughts"]):
        return responder.explain(state)

    if any(phrase in lower for phrase in ["position", "am i in", "open trade", "current trade"]):
        if not state.open_positions:
            return "No open positions. Watching for setups."
        for ticker, pos in state.open_positions.items():
            return (f"Position: {pos.side.upper()} {ticker} @ {pos.entry_price}\n"
                    f"Stop: {pos.stop_price} | TP1: {pos.tp1_price}\n"
                    f"P&L: ${pos.unrealized_pnl:.2f}")

    if any(phrase in lower for phrase in ["risk", "pnl", "p&l", "how much", "profit", "loss"]):
        return responder.risk(state, config)

    if any(phrase in lower for phrase in ["levels", "liquidity", "support", "resistance"]):
        return responder.levels(state.liquidity_levels)

    if any(phrase in lower for phrase in ["fvg", "fair value", "gap", "imbalance"]):
        return responder.fvgs(state.active_fvgs)

    if any(phrase in lower for phrase in ["halt", "stop everything", "emergency", "kill"]):
        state.is_halted = True
        state.halt_reason = "manual_halt"
        return "Trading HALTED. Use /resume or say 'resume trading' to restart."

    if any(phrase in lower for phrase in ["resume", "start again", "unhalt", "continue trading"]):
        state.is_halted = False
        state.halt_reason = ""
        return "Trading RESUMED."

    if any(phrase in lower for phrase in ["help", "commands", "what can you do"]):
        return ("I'm Karim, your trading agent. You can talk to me naturally or use commands:\n\n"
                "Try saying:\n"
                '  "switch to paper trading"\n'
                '  "what\'s your read on the market?"\n'
                '  "show me the levels"\n'
                '  "how\'s my P&L?"\n'
                '  "halt everything"\n\n'
                "Or use /commands: /status /explain /levels /fvgs /risk /config /help")

    # Price query
    if any(phrase in lower for phrase in ["price", "btc", "bitcoin"]):
        price = state.current_prices.get("BTCUSDT", 0)
        if price:
            return f"BTC is at ${price:,.2f}"
        return "Price feed not available yet."

    # Greeting
    if any(phrase in lower for phrase in ["hello", "hey", "hi", "yo", "sup"]):
        mode = state.mode.replace("_", " ").title()
        return f"Hey. I'm running in {mode} mode. Ask me anything or type /help."

    # Fallback — helpful, not hostile
    return (f"I hear you. I'm not sure how to handle \"{content}\" specifically.\n\n"
            "Try:\n"
            '  "what\'s your market read?"\n'
            '  "switch to paper trading"\n'
            '  "show me levels"\n'
            "  /help for all commands")


async def _execute_trade(direction: str, body: dict, state, config, broker,
                         pending_confirms, alert_dispatcher) -> JSONResponse:
    """Execute a manual trade (long or short)."""
    if state.mode == "signal_only":
        return JSONResponse({"error": "signal_only_mode",
                             "message": "Switch to paper or live mode first"}, status_code=400)
    if not broker:
        return JSONResponse({"error": "no_broker"}, status_code=500)

    ticker = body.get("ticker", "BTCUSDT")
    size = float(body.get("size_coins", 0))
    stop = float(body.get("stop_price", 0))
    tp1 = float(body.get("tp1_price", 0))
    tp2 = float(body.get("tp2_price", 0))
    leverage = int(body.get("leverage", config.get("karim", {}).get("default_leverage", 5)))

    if size <= 0:
        return JSONResponse({"error": "size_coins must be > 0"}, status_code=400)
    if stop <= 0:
        return JSONResponse({"error": "stop_price required"}, status_code=400)

    # Live mode confirmation
    if state.mode in ("live_small", "live_full"):
        confirm_token = body.get("confirm_token")
        if not confirm_token:
            token = str(uuid.uuid4())
            pending_confirms[token] = {"direction": direction, "body": body,
                                        "created_at": time_module.time()}
            price = state.current_prices.get(ticker, 0)
            return JSONResponse({
                "confirm_required": True, "token": token,
                "summary": f"{direction.upper()} {size} {ticker} @ ~{price:.2f} | "
                           f"Stop: {stop} | TP: {tp1}/{tp2} | Lev: {leverage}x"
            })
        # Validate token
        entry = pending_confirms.pop(confirm_token, None)
        if not entry or time_module.time() - entry["created_at"] > 30:
            return JSONResponse({"error": "confirmation expired"}, status_code=400)

    tp_prices = [tp1] if tp1 else []
    if tp2:
        tp_prices.append(tp2)

    try:
        if direction == "long":
            fill = await broker.open_long(ticker, size, leverage, stop, tp_prices)
        else:
            fill = await broker.open_short(ticker, size, leverage, stop, tp_prices)

        # Update state with the new position
        pos = await broker.get_position(ticker)
        if pos:
            state.open_positions[ticker] = pos

        if alert_dispatcher:
            await alert_dispatcher.send("INFO",
                f"Manual {direction.upper()} {size} {ticker} @ {fill.fill_price:.2f}")

        return JSONResponse({
            "status": "filled", "direction": direction,
            "fill_price": fill.fill_price, "size": size,
            "stop": stop, "tp1": tp1, "tp2": tp2,
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def _handle_command(parsed: dict, state, config, responder, kb, trade_log) -> str:
    """Route parsed command to appropriate handler."""
    cmd = parsed.get("command", "")

    if cmd == "status":
        return responder.status(state)
    elif cmd == "explain":
        return responder.explain(state)
    elif cmd == "levels":
        return responder.levels(state.liquidity_levels)
    elif cmd == "fvgs":
        return responder.fvgs(state.active_fvgs)
    elif cmd == "risk":
        return responder.risk(state, config)
    elif cmd == "help":
        return responder.help()
    elif cmd == "halt":
        state.is_halted = True
        state.halt_reason = "manual_halt"
        return "Trading HALTED. Use /resume to restart."
    elif cmd == "resume":
        state.is_halted = False
        state.halt_reason = ""
        return "Trading RESUMED."
    elif cmd == "teach":
        if "error" in parsed:
            return parsed["error"]
        entry = parsed.get("entry")
        if entry and kb:
            entry_id = await kb.add(entry)
            return f"Knowledge entry created: {entry_id} ({parsed.get('category', '')})"
        return "Knowledge base not available."
    elif cmd == "forget":
        kb_id = parsed.get("kb_id", "")
        if kb:
            ok = await kb.deactivate(kb_id)
            return f"Deactivated: {kb_id}" if ok else f"Not found: {kb_id}"
        return "Knowledge base not available."
    elif cmd == "knowledge":
        if kb:
            entries = await kb.get_all_active()
            if not entries:
                return "No active knowledge entries."
            lines = [f"Active KB entries: {len(entries)}"]
            for e in entries:
                lines.append(f"  [{e.id}] {e.category}: {e.content} (p={e.priority})")
            return "\n".join(lines)
        return "Knowledge base not available."
    elif cmd == "history":
        if trade_log:
            trades = await trade_log.get_recent(parsed.get("limit", 10))
            if not trades:
                return "No trades in history."
            lines = [f"Last {len(trades)} trades:"]
            for t in trades:
                lines.append(f"  {t.get('trade_id', '?')} | {t.get('setup_type', '?')} | "
                             f"P&L: ${t.get('pnl_usd', 0) or 0:.2f}")
            return "\n".join(lines)
        return "Trade log not available."
    elif cmd == "config":
        if parsed.get("action") == "set":
            param = parsed["param"]
            value = parsed["value"]
            if "karim" in config:
                old = config["karim"].get(param, "unset")
                try:
                    config["karim"][param] = float(value) if "." in value else int(value)
                except ValueError:
                    config["karim"][param] = value
                # Sync mode changes to state
                if param == "mode":
                    state.mode = config["karim"]["mode"]
                return f"Config updated: {param} = {old} → {config['karim'][param]}"
        return json.dumps(config.get("karim", {}), indent=2, default=str)[:2000]
    elif cmd == "position":
        if not state.open_positions:
            return "No open positions."
        for ticker, pos in state.open_positions.items():
            return (f"Position: {pos.side.upper()} {ticker}\n"
                    f"Entry: {pos.entry_price} | Size: {pos.size_coins}\n"
                    f"Stop: {pos.stop_price} | TP1: {pos.tp1_price} | TP2: {pos.tp2_price}\n"
                    f"State: {pos.state} | P&L: ${pos.unrealized_pnl:.2f}")
    elif cmd == "performance":
        if trade_log:
            trades = await trade_log.get_recent(1000)
            return responder.performance(trades)
        return "No trade data."
    elif cmd == "why":
        trade_id = parsed.get("trade_id", "")
        if trade_log and trade_id:
            trade = await trade_log.get_by_id(trade_id)
            if trade:
                return trade.get("reasoning_chain", "No reasoning available.")
            return f"Trade {trade_id} not found."
        return "Usage: /why <trade_id>"
    elif cmd == "long" or cmd == "short":
        return await _handle_trade_command(cmd, parsed, state, config)
    elif cmd == "close":
        return await _handle_close_command(parsed, state, config)
    elif cmd == "unknown":
        return f"Unknown command: {parsed.get('raw', '')}. Type /help for available commands."

    return f"Command '{cmd}' acknowledged."


async def _handle_trade_command(direction, parsed, state, config):
    """Handle /long and /short commands from chat."""
    if state.mode == "signal_only":
        return "Can't trade in signal_only mode. Say 'switch to paper trading' first."

    size = parsed.get("size", 0)
    stop = parsed.get("stop", 0)
    tp1 = parsed.get("tp1", 0)
    tp2 = parsed.get("tp2", 0)
    leverage = parsed.get("leverage", config.get("karim", {}).get("default_leverage", 5))

    if size <= 0:
        return f"Usage: /{direction} <size> stop <price> tp <price1> [price2] [lev N]"
    if stop <= 0:
        return f"Stop price is required. /{direction} {size} stop <price>"

    # Use the REST endpoint internally (it has all the safety checks)
    from starlette.testclient import TestClient
    # Simpler: directly call the broker
    return (f"Queued: {direction.upper()} {size} BTC | Stop: {stop} | TP1: {tp1} | TP2: {tp2} | Lev: {leverage}x\n"
            f"Use the trade panel or POST /api/trade/{direction} to execute.")


async def _handle_close_command(parsed, state, config):
    """Handle /close command from chat."""
    if state.mode == "signal_only":
        return "No positions to close in signal_only mode."
    if not state.open_positions:
        return "No open positions to close."
    pct = parsed.get("pct", 1.0)
    tickers = list(state.open_positions.keys())
    return f"Close {int(pct*100)}% of {', '.join(tickers)}? Use the trade panel CLOSE button to confirm."

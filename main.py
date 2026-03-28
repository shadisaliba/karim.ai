"""Karim — Entry point. Creates all modules, loads config, starts all 8 async tasks.
Handles SIGINT graceful shutdown."""

import asyncio
import json
import os
import signal
import sys

import structlog
import uvicorn

from core.config_loader import load_config
from core.engine import TradingEngine
from core.event_calendar import EventCalendar
from core.knowledge_base import KnowledgeBase
from core.recovery import startup_recovery
from core.session_manager import SessionManager
from core.state import persist_state, load_state, reset_daily
from core.watchdog import Watchdog
from models.schemas import TradingState

from data.binance_rest import BinanceREST
from data.binance_ws import parse_ws_message, parse_kline_live
from data.candle_store import CandleStore
from data.websocket_manager import WebSocketManager

from brokers.bybit_broker import BybitBroker
from brokers.binance_broker import BinanceBroker

from execution.reconciliation import ReconciliationLoop
from execution.trade_manager import TradeManager

from alerts.dispatcher import AlertDispatcher
from alerts.telegram_bot import TelegramChannel
from alerts.discord_webhook import DiscordChannel

from trade_logging.trade_log import TradeLogWriter

from chat.server import create_app

log = structlog.get_logger()


async def main():
    """Main async entry point."""
    # Load config
    config = load_config()
    karim = config["karim"]
    log.info("karim_starting", mode=karim["mode"], instruments=karim["instruments"])

    # Initialize state
    state = TradingState()
    state.mode = karim["mode"]

    # Initialize components
    candle_store = CandleStore()
    binance_rest = BinanceREST(config)
    ws_manager = WebSocketManager()

    # Brokers
    primary_broker = BybitBroker(config)
    fallback_broker = BinanceBroker(config)

    # Alerts
    alert_dispatcher = AlertDispatcher(config)
    tg_config = karim.get("notifications", {}).get("telegram", {})
    if tg_config.get("enabled"):
        alert_dispatcher.add_channel(TelegramChannel(config))
    dc_config = karim.get("notifications", {}).get("discord", {})
    if dc_config.get("enabled"):
        alert_dispatcher.add_channel(DiscordChannel(config))

    # Knowledge base
    kb = KnowledgeBase()

    # Trade log writer
    trade_log = TradeLogWriter()

    # Startup recovery
    await startup_recovery(config, primary_broker, candle_store, state, binance_rest, alert_dispatcher)

    # Trading engine
    engine = TradingEngine(
        config, state, candle_store, primary_broker, fallback_broker,
        alert_dispatcher, kb,
    )
    engine.trade_log_writer = trade_log

    # Trade manager
    trade_manager = TradeManager(config, primary_broker)

    # Reconciliation
    recon = ReconciliationLoop(config, primary_broker, state, alert_dispatcher)

    # Watchdog
    watchdog = Watchdog(state, ws_manager, primary_broker, candle_store, alert_dispatcher)

    # FastAPI app
    app = create_app(state, config, kb, trade_log, alert_dispatcher,
                     candle_store=candle_store, primary_broker=primary_broker)

    # WebSocket message handler
    async def on_ws_message(name: str, raw_msg):
        raw_data = json.loads(raw_msg) if isinstance(raw_msg, str) else raw_msg
        msg_type, data = parse_ws_message(raw_msg)

        if msg_type == "kline":
            # Broadcast EVERY kline update (including unclosed) for live chart
            live_candle = parse_kline_live(raw_data)
            if live_candle and hasattr(app, 'broadcast_candle'):
                try:
                    await app.broadcast_candle(live_candle)
                except Exception:
                    pass

            # Only store closed candles for analysis
            if data is not None:
                await candle_store.add(data)
                if data.timeframe == "5m":
                    engine.notify_new_candle()
        elif msg_type == "ticker" and data:
            state.current_prices[data["instrument"]] = data["last_price"]
        elif msg_type == "book_ticker" and data:
            state.current_spread[data.instrument if hasattr(data, 'instrument') else "BTCUSDT"] = data.spread_pct

    # Graceful shutdown
    shutdown_event = asyncio.Event()

    def handle_signal(*args):
        log.info("shutdown_signal_received")
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, handle_signal)

    # Start all tasks
    tasks = []

    # Task 1: WebSocket streams
    ws_base = karim.get("binance_ws_base", "wss://stream.binance.com:9443/ws/")
    for stream in ["btcusdt@kline_1m", "btcusdt@kline_5m", "btcusdt@kline_15m",
                    "btcusdt@ticker", "btcusdt@bookTicker"]:
        await ws_manager.connect(stream, f"{ws_base}{stream}", on_ws_message)

    # Task 2: REST poller
    async def rest_poller():
        while not shutdown_event.is_set():
            try:
                # Fetch both timeframes in parallel instead of sequential
                results = await asyncio.gather(
                    binance_rest.fetch_klines("BTCUSDT", "1h", 168),
                    binance_rest.fetch_klines("BTCUSDT", "4h", 120),
                    return_exceptions=True,
                )
                for candles in results:
                    if isinstance(candles, Exception):
                        log.warning("rest_poll_partial_error", error=str(candles))
                        continue
                    if candles:
                        await candle_store.backfill(candles[0].timeframe, candles)
            except Exception as e:
                log.warning("rest_poll_error", error=str(e))
            await asyncio.sleep(karim.get("rest_poll_interval_seconds", 60))

    tasks.append(asyncio.create_task(rest_poller()))

    # Task 3: Trading engine
    tasks.append(asyncio.create_task(engine.run()))

    # Task 4: Trade manager
    tasks.append(asyncio.create_task(trade_manager.run(state, candle_store)))

    # Task 5: Reconciliation
    tasks.append(asyncio.create_task(recon.run()))

    # Task 6: Watchdog
    tasks.append(asyncio.create_task(watchdog.run()))

    # Task 7: FastAPI server
    server_config = uvicorn.Config(
        app, host=karim.get("web_ui_host", "0.0.0.0"),
        port=karim.get("web_ui_port", 7777),
        log_level="warning",
    )
    server = uvicorn.Server(server_config)
    tasks.append(asyncio.create_task(server.serve()))

    # Task 8: Alert dispatcher
    tasks.append(asyncio.create_task(alert_dispatcher.dispatcher_loop()))

    log.info("karim_all_tasks_started", task_count=len(tasks))

    if alert_dispatcher:
        await alert_dispatcher.send("INFO", f"Karim started in {state.mode} mode")

    # Wait for shutdown
    await shutdown_event.wait()
    log.info("karim_shutting_down")

    # Graceful cleanup
    engine.stop()
    trade_manager.stop()
    recon.stop()
    watchdog.stop()
    alert_dispatcher.stop()
    await ws_manager.disconnect_all()
    await persist_state(state)

    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    log.info("karim_shutdown_complete")


if __name__ == "__main__":
    asyncio.run(main())

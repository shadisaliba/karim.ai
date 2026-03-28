"""Health monitoring — every 10s, 3 failures = halt. Section 14.2."""

import asyncio
from datetime import datetime

import structlog

from models.schemas import TradingState

log = structlog.get_logger()


class Watchdog:
    def __init__(self, state: TradingState, ws_manager=None, broker=None, candle_store=None, alert_dispatcher=None):
        self.state = state
        self.ws_manager = ws_manager
        self.broker = broker
        self.candle_store = candle_store
        self.alert_dispatcher = alert_dispatcher
        self.failure_count = 0
        self._running = False

    async def run(self) -> None:
        """Main watchdog loop — runs every 10 seconds."""
        self._running = True
        # Mark feed healthy initially — watchdog will flip it if checks fail
        self.state.data_feed_healthy = True
        self.state.exchange_connected = True
        while self._running:
            await asyncio.sleep(10)
            await self.check_health()

    async def check_health(self) -> dict:
        """Run all health checks. Returns dict of check_name → failed(bool)."""
        checks = {}

        # WebSocket staleness
        if self.ws_manager:
            checks["websocket_1m"] = self.ws_manager.is_stale("btcusdt@kline_1m", 90)
            checks["websocket_ticker"] = self.ws_manager.is_stale("btcusdt@ticker", 30)
            checks["websocket_book"] = self.ws_manager.is_stale("btcusdt@bookTicker", 30)

        # Exchange ping
        if self.broker:
            try:
                ping_ok = await self.broker.ping()
                checks["exchange_ping"] = not ping_ok
            except Exception:
                checks["exchange_ping"] = True

        # Candle freshness
        if self.candle_store:
            try:
                checks["candle_5m_fresh"] = not await self.candle_store.is_fresh("5m", 330)
            except Exception:
                checks["candle_5m_fresh"] = True

        # Reconciliation recency
        if self.state.last_reconcile_time:
            age = (datetime.utcnow() - self.state.last_reconcile_time).total_seconds()
            checks["reconcile_recent"] = age > 300
        else:
            checks["reconcile_recent"] = False  # No reconciliation expected yet

        any_failed = any(checks.values())

        if any_failed:
            self.failure_count += 1
            failed = [k for k, v in checks.items() if v]
            log.warning("watchdog_failure", count=self.failure_count, failed=failed)

            if self.failure_count >= 3:
                self.state.data_feed_healthy = False
                msg = f"Watchdog: 3 consecutive failures. Trading halted. Failed: {failed}"
                log.critical("watchdog_halt", failed=failed)
                if self.alert_dispatcher:
                    await self.alert_dispatcher.send("CRITICAL", msg)

                # Attempt recovery
                if self.ws_manager:
                    for stream in failed:
                        if "websocket" in stream:
                            stream_name = stream.replace("websocket_", "")
                            await self.ws_manager.reconnect(stream_name)
        else:
            if self.failure_count > 0:
                log.info("watchdog_recovered", after_failures=self.failure_count)
                self.state.data_feed_healthy = True
            self.failure_count = 0

        return checks

    def stop(self) -> None:
        self._running = False

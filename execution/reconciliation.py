"""Position reconciliation — every 60s: compare exchange vs internal state.
Section 15.2."""

import asyncio
from datetime import datetime

import structlog

from models.schemas import TradingState
from brokers.base_broker import BaseBroker

log = structlog.get_logger()


class ReconciliationLoop:
    def __init__(self, config: dict, broker: BaseBroker, state: TradingState, alert_dispatcher=None):
        self.config = config
        karim = config.get("karim", {})
        self.broker = broker
        self.state = state
        self.alert_dispatcher = alert_dispatcher
        self.interval = karim.get("reconciliation_interval_seconds", 60)
        self._running = False

    async def run(self) -> None:
        """Run reconciliation loop."""
        self._running = True
        while self._running:
            await asyncio.sleep(self.interval)
            await self.reconcile()

    async def reconcile(self) -> dict:
        """Compare exchange state vs internal state. Returns report."""
        report = {"mismatches": [], "orphans": [], "closed_while_offline": []}

        try:
            exchange_positions = await self.broker.get_all_positions()
        except Exception as e:
            log.warning("reconciliation_exchange_error", error=str(e))
            return report

        instruments = set(list(self.state.open_positions.keys()) + list(exchange_positions.keys()))

        for instrument in instruments:
            exchange_pos = exchange_positions.get(instrument)
            internal_pos = self.state.open_positions.get(instrument)

            if exchange_pos and not internal_pos:
                # Orphaned: exchange has position we don't know about
                log.critical("orphaned_position", instrument=instrument)
                report["orphans"].append(instrument)

                # Ensure stop exists
                has_stop = await self.broker.has_stop_order(instrument)
                if not has_stop:
                    emergency_stop = exchange_pos.entry_price * 1.02  # 2% emergency
                    await self.broker.place_emergency_stop(instrument, emergency_stop)
                    log.critical("emergency_stop_placed_reconciliation", instrument=instrument)

                self.state.open_positions[instrument] = exchange_pos
                if self.alert_dispatcher:
                    await self.alert_dispatcher.send("CRITICAL", f"Orphaned {instrument} position recovered")

            elif internal_pos and not exchange_pos:
                # Closed while we weren't watching
                log.warning("position_closed_externally", instrument=instrument)
                report["closed_while_offline"].append(instrument)
                self.state.open_positions.pop(instrument, None)
                if self.alert_dispatcher:
                    await self.alert_dispatcher.send("WARNING", f"{instrument} closed externally")

            elif exchange_pos and internal_pos:
                # Both exist: verify sizes match
                if hasattr(exchange_pos, 'size_coins') and hasattr(internal_pos, 'size_coins'):
                    if abs(exchange_pos.size_coins - internal_pos.size_coins) > 0.0001:
                        log.warning("size_mismatch", instrument=instrument,
                                    exchange=exchange_pos.size_coins, internal=internal_pos.size_coins)
                        report["mismatches"].append(instrument)
                        # Trust exchange
                        self.state.open_positions[instrument] = exchange_pos

        self.state.last_reconcile_time = datetime.utcnow()
        return report

    def stop(self) -> None:
        self._running = False

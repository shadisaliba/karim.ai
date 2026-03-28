"""Module F: Execution Engine — 16-step flow, primary/fallback, stop placement.
Section 8 Layer 3."""

from datetime import datetime
from typing import Optional

import structlog

from models.schemas import SetupSignal, Fill, Position, TradingState
from execution.risk import RiskGovernor
from brokers.base_broker import BaseBroker

log = structlog.get_logger()


class ExecutionEngine:
    def __init__(self, config: dict, primary_broker: BaseBroker,
                 fallback_broker: BaseBroker = None, risk_governor: RiskGovernor = None):
        self.config = config
        karim = config.get("karim", {})
        self.primary = primary_broker
        self.fallback = fallback_broker
        self.risk = risk_governor
        self.max_slippage_pct = karim.get("max_slippage_pct", 0.1)
        self.extended_move_atr = karim.get("extended_move_filter_atr", 2.0)
        self.mode = karim.get("mode", "signal_only")

    async def execute(self, signal: SetupSignal, state: TradingState,
                      current_price: float, atr: float = None) -> Optional[Fill]:
        """Execute the 16-step flow from the spec."""
        # Step 1: Signal from Layer 2
        log.info("execution_start", setup=signal.setup_type, direction=signal.direction)

        # Step 2: Confirmation candle already closed (caller ensures this)

        # Step 3: Get current price
        if current_price <= 0:
            log.warning("execution_abort", reason="invalid_price")
            return None

        # Step 4: Check slippage
        if signal.entry_price > 0:
            slippage = abs(current_price - signal.entry_price) / signal.entry_price * 100
            if slippage > self.max_slippage_pct:
                log.warning("execution_abort_slippage", slippage=slippage, max=self.max_slippage_pct)
                return None

        # Step 5: Check extended move
        if atr and atr > 0:
            move_from_trigger = abs(current_price - signal.entry_price)
            if move_from_trigger > self.extended_move_atr * atr:
                log.warning("execution_abort_extended", move=move_from_trigger, limit=self.extended_move_atr * atr)
                return None

        # Step 6: Risk governor check
        if self.risk:
            approved, results = self.risk.check_all(state, signal)
            if not approved:
                failed = [k for k, v in results.items() if not v["pass"]]
                log.warning("execution_risk_blocked", failed=failed)
                return None

        # Step 7: Calculate position size
        if self.risk:
            pos_size = self.risk.calculate_position_size(signal.entry_price, signal.stop_price)
        else:
            return None

        if pos_size.coins <= 0:
            log.warning("execution_abort", reason="zero_position_size")
            return None

        # Signal-only mode: log but don't execute
        if self.mode == "signal_only":
            log.info("signal_only_skip", setup=signal.setup_type, entry=signal.entry_price)
            return None

        # Step 8-10: Submit order
        fill = await self._place_order(signal, pos_size.coins)
        if fill is None:
            log.critical("execution_both_brokers_failed", signal=signal.setup_type)
            return None

        # Step 11: Place stop on exchange
        stop_ok = await self._place_stop(signal, fill)
        if not stop_ok:
            # Step 12: EMERGENCY MARKET CLOSE
            log.critical("stop_order_failed_emergency_close", ticker=signal.direction)
            await self.primary.close_position("BTCUSDT", 1.0)
            return None

        # Steps 13-14: Place TP orders
        await self._place_tps(signal, pos_size.coins)

        # Step 15-16: Create position in state
        log.info("execution_complete", fill_price=fill.fill_price, size=fill.size_coins)
        return fill

    async def _place_order(self, signal: SetupSignal, size_coins: float) -> Optional[Fill]:
        """Try primary broker, then fallback."""
        tp_prices = [signal.tp1_price, signal.tp2_price]
        try:
            if signal.direction == "long":
                return await self.primary.open_long(
                    "BTCUSDT", size_coins, 5, signal.stop_price, tp_prices)
            else:
                return await self.primary.open_short(
                    "BTCUSDT", size_coins, 5, signal.stop_price, tp_prices)
        except Exception as e:
            log.warning("primary_broker_failed", error=str(e))

        if self.fallback:
            try:
                if signal.direction == "long":
                    return await self.fallback.open_long(
                        "BTCUSDT", size_coins, 5, signal.stop_price, tp_prices)
                else:
                    return await self.fallback.open_short(
                        "BTCUSDT", size_coins, 5, signal.stop_price, tp_prices)
            except Exception as e:
                log.critical("fallback_broker_failed", error=str(e))

        return None

    async def _place_stop(self, signal: SetupSignal, fill: Fill) -> bool:
        """Place stop loss on exchange. Returns True on success."""
        try:
            has_stop = await self.primary.has_stop_order("BTCUSDT")
            if has_stop:
                return True
            return await self.primary.place_emergency_stop("BTCUSDT", signal.stop_price)
        except Exception as e:
            log.critical("stop_placement_error", error=str(e))
            return False

    async def _place_tps(self, signal: SetupSignal, size_coins: float) -> None:
        """Place TP orders. Non-critical — log warning on failure."""
        try:
            await self.primary.modify_tp("BTCUSDT", 0, signal.tp1_price)
            await self.primary.modify_tp("BTCUSDT", 1, signal.tp2_price)
        except Exception as e:
            log.warning("tp_placement_failed", error=str(e))

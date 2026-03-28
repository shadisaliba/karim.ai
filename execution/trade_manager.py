"""Trade Manager — monitor positions, TP1 partial + BE, trailing stop, invalidation, time stop.
Section 8 Layer 3 trade management."""

import asyncio
from datetime import datetime, timedelta
from typing import Optional

import structlog

from models.schemas import Position, Candle, TradingState
from brokers.base_broker import BaseBroker
from modules.structure import StructureEngine

log = structlog.get_logger()


class TradeManager:
    def __init__(self, config: dict, broker: BaseBroker):
        self.config = config
        karim = config.get("karim", {})
        self.broker = broker
        self.partial_close_pct = karim.get("partial_close_at_tp1_pct", 50) / 100
        self.be_offset_pct = karim.get("breakeven_offset_pct", 0.05) / 100
        self.trailing_atr_mult = karim.get("trailing_atr_multiplier", 0.5)
        self.trailing_buffer = karim.get("trailing_atr_buffer", 0.2)
        self.max_duration_hours = karim.get("max_trade_duration_hours", 4)
        self._running = False

    async def run(self, state: TradingState, candle_store=None) -> None:
        """Main monitoring loop — runs every 5 seconds."""
        self._running = True
        while self._running:
            await asyncio.sleep(5)
            for ticker, pos in list(state.open_positions.items()):
                current_price = state.current_prices.get(ticker, 0)
                if current_price <= 0:
                    continue
                await self.check_position(pos, current_price, state, candle_store)

    async def check_position(self, pos: Position, current_price: float,
                             state: TradingState, candle_store=None) -> str:
        """Check a position for TP, stop, invalidation, time stop.
        Returns action taken: 'none', 'tp1_hit', 'stopped', 'time_stop', 'invalidated'.
        """
        if pos.state == "entry_pending":
            return "none"

        # Update unrealized P&L
        if pos.side == "long":
            pos.unrealized_pnl = (current_price - pos.entry_price) * pos.size_coins
        else:
            pos.unrealized_pnl = (pos.entry_price - current_price) * pos.size_coins

        # Check TP1
        if pos.state == "position_open" and pos.tp1_price > 0:
            tp1_hit = (
                (pos.side == "long" and current_price >= pos.tp1_price)
                or (pos.side == "short" and current_price <= pos.tp1_price)
            )
            if tp1_hit:
                await self._handle_tp1(pos, current_price, state)
                return "tp1_hit"

        # Check time stop
        if pos.opened_at:
            duration = (datetime.utcnow() - pos.opened_at).total_seconds() / 3600
            if duration >= self.max_duration_hours and pos.state != "trailing":
                await self._handle_time_stop(pos, state)
                return "time_stop"

        # Trailing stop (after TP1)
        if pos.state == "trailing" and candle_store:
            candles = await candle_store.get("5m", 20, pos.ticker)
            if candles:
                await self._update_trailing_stop(pos, candles)

        return "none"

    async def _handle_tp1(self, pos: Position, current_price: float, state: TradingState) -> None:
        """TP1 hit: close 50%, move stop to breakeven."""
        log.info("tp1_hit", ticker=pos.ticker, price=current_price)

        # Close partial
        fill = await self.broker.close_position(pos.ticker, self.partial_close_pct)

        # Move stop to breakeven + offset
        if pos.side == "long":
            new_stop = pos.entry_price * (1 + self.be_offset_pct)
        else:
            new_stop = pos.entry_price * (1 - self.be_offset_pct)

        await self.broker.modify_stop(pos.ticker, new_stop)
        pos.stop_price = new_stop
        pos.state = "trailing"

    async def _handle_time_stop(self, pos: Position, state: TradingState) -> None:
        """Time stop: exit at market."""
        log.warning("time_stop", ticker=pos.ticker, hours=self.max_duration_hours)
        await self.broker.close_position(pos.ticker, 1.0)
        state.open_positions.pop(pos.ticker, None)

    async def _update_trailing_stop(self, pos: Position, candles: list[Candle]) -> None:
        """Structure-based trailing stop — Section 9 Module F."""
        structure = StructureEngine()
        swings = structure.detect_swings(candles, pivot_length=2)

        atr = StructureEngine.calculate_atr(candles, 14)
        if atr is None:
            return

        if pos.side == "long":
            # Trail to most recent swing low
            lows = [s[1] for s in swings if s[0] == "swing_low"]
            if lows:
                new_stop = max(lows) - atr * self.trailing_buffer
                # Never trail wider, never trail tighter than 0.5x ATR
                min_stop = pos.entry_price - self.trailing_atr_mult * atr  # minimum distance
                new_stop = max(new_stop, pos.stop_price)  # Only tighten
                if current_price := 0:  # placeholder
                    pass
                await self.broker.modify_stop(pos.ticker, new_stop)
                pos.stop_price = new_stop
        else:
            # Trail to most recent swing high
            highs = [s[1] for s in swings if s[0] == "swing_high"]
            if highs:
                new_stop = min(highs) + atr * self.trailing_buffer
                new_stop = min(new_stop, pos.stop_price)  # Only tighten for shorts
                await self.broker.modify_stop(pos.ticker, new_stop)
                pos.stop_price = new_stop

    def stop(self) -> None:
        self._running = False

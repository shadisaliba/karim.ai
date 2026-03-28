"""Tests for Trade Manager."""

import pytest
from datetime import datetime, timedelta
from execution.trade_manager import TradeManager
from brokers.bybit_broker import BybitBroker
from models.schemas import Position, TradingState


@pytest.fixture
def tm():
    config = {"karim": {
        "partial_close_at_tp1_pct": 50, "breakeven_offset_pct": 0.05,
        "trailing_atr_multiplier": 0.5, "trailing_atr_buffer": 0.2,
        "max_trade_duration_hours": 4, "paper_slippage_pct": 0.02,
    }}
    broker = BybitBroker(config)
    return TradeManager(config, broker), broker


class TestTradeManager:
    async def test_tp1_hit_short(self, tm):
        """TP1 hit on short → partial close + stop to BE."""
        manager, broker = tm
        await broker.connect()
        pos = Position(
            ticker="BTCUSDT", side="short", size_coins=0.01,
            entry_price=87200, stop_price=87500, tp1_price=86800, tp2_price=85800,
            leverage=5, state="position_open", opened_at=datetime.utcnow(),
        )
        broker._positions["BTCUSDT"] = pos
        state = TradingState()
        state.open_positions["BTCUSDT"] = pos

        result = await manager.check_position(pos, 86700, state)
        assert result == "tp1_hit"
        assert pos.state == "trailing"
        # Stop should be near entry (breakeven)
        assert pos.stop_price < pos.entry_price  # For shorts, BE stop is below entry

    async def test_tp1_hit_long(self, tm):
        """TP1 hit on long → partial close + stop to BE."""
        manager, broker = tm
        await broker.connect()
        pos = Position(
            ticker="BTCUSDT", side="long", size_coins=0.01,
            entry_price=87000, stop_price=86500, tp1_price=87500, tp2_price=88000,
            leverage=5, state="position_open", opened_at=datetime.utcnow(),
        )
        broker._positions["BTCUSDT"] = pos
        state = TradingState()
        state.open_positions["BTCUSDT"] = pos

        result = await manager.check_position(pos, 87600, state)
        assert result == "tp1_hit"
        assert pos.state == "trailing"

    async def test_time_stop(self, tm):
        """Position open > 4 hours → time stop."""
        manager, broker = tm
        await broker.connect()
        pos = Position(
            ticker="BTCUSDT", side="short", size_coins=0.01,
            entry_price=87200, stop_price=87500, tp1_price=86800, tp2_price=85800,
            leverage=5, state="position_open",
            opened_at=datetime.utcnow() - timedelta(hours=5),
        )
        broker._positions["BTCUSDT"] = pos
        state = TradingState()
        state.open_positions["BTCUSDT"] = pos

        result = await manager.check_position(pos, 87100, state)
        assert result == "time_stop"

    async def test_no_action_when_flat(self, tm):
        """No position or entry_pending → no action."""
        manager, broker = tm
        pos = Position(ticker="BTCUSDT", state="entry_pending")
        state = TradingState()
        result = await manager.check_position(pos, 87000, state)
        assert result == "none"

    async def test_unrealized_pnl_long(self, tm):
        """Long position P&L calculation."""
        manager, broker = tm
        pos = Position(
            ticker="BTCUSDT", side="long", size_coins=0.01,
            entry_price=87000, stop_price=86500, tp1_price=88000,
            state="position_open", opened_at=datetime.utcnow(),
        )
        state = TradingState()
        await manager.check_position(pos, 87500, state)
        assert pos.unrealized_pnl > 0  # Price up for long = profit

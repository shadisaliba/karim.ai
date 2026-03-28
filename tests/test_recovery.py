"""Tests for startup recovery."""

import pytest
from datetime import datetime
from core.recovery import startup_recovery
from brokers.bybit_broker import BybitBroker
from data.candle_store import CandleStore
from models.schemas import TradingState, Position


class TestStartupRecovery:
    async def test_fresh_start(self):
        """Fresh start with no saved state."""
        config = {"karim": {"instruments": ["BTCUSDT"], "paper_slippage_pct": 0.02}}
        broker = BybitBroker(config)
        candle_store = CandleStore()
        state = TradingState()
        await startup_recovery(config, broker, candle_store, state)
        assert state.exchange_connected is True

    async def test_orphan_recovery(self):
        """Exchange has position on startup → recovered."""
        config = {"karim": {"instruments": ["BTCUSDT"], "paper_slippage_pct": 0.02}}
        broker = BybitBroker(config)
        # Pre-add position to broker
        broker._positions["BTCUSDT"] = Position(
            ticker="BTCUSDT", side="short", size_coins=0.01, entry_price=87000,
            stop_price=87500, state="position_open", opened_at=datetime.utcnow(),
        )
        candle_store = CandleStore()
        state = TradingState()
        await startup_recovery(config, broker, candle_store, state)
        assert "BTCUSDT" in state.open_positions

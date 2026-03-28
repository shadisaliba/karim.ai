"""Tests for reconciliation and recovery."""

import pytest
from datetime import datetime
from execution.reconciliation import ReconciliationLoop
from brokers.bybit_broker import BybitBroker
from models.schemas import TradingState, Position


@pytest.fixture
def recon():
    config = {"karim": {"reconciliation_interval_seconds": 60, "paper_slippage_pct": 0.02}}
    broker = BybitBroker(config)
    state = TradingState()
    return ReconciliationLoop(config, broker, state), broker, state


class TestReconciliation:
    async def test_clean_state(self, recon):
        """No positions on either side → clean."""
        loop, broker, state = recon
        await broker.connect()
        report = await loop.reconcile()
        assert report["mismatches"] == []
        assert report["orphans"] == []

    async def test_orphan_detected(self, recon):
        """Exchange has position, internal doesn't → orphan detected."""
        loop, broker, state = recon
        await broker.connect()
        # Manually add position to broker but not state
        broker._positions["BTCUSDT"] = Position(
            ticker="BTCUSDT", side="short", size_coins=0.01, entry_price=87000,
        )
        report = await loop.reconcile()
        assert "BTCUSDT" in report["orphans"]
        # Should be recovered into state
        assert "BTCUSDT" in state.open_positions

    async def test_external_close_detected(self, recon):
        """Internal has position, exchange doesn't → closed externally."""
        loop, broker, state = recon
        await broker.connect()
        state.open_positions["BTCUSDT"] = Position(
            ticker="BTCUSDT", side="long", size_coins=0.01, entry_price=87000,
        )
        report = await loop.reconcile()
        assert "BTCUSDT" in report["closed_while_offline"]
        assert "BTCUSDT" not in state.open_positions

    async def test_reconcile_time_updated(self, recon):
        """Reconciliation updates last_reconcile_time."""
        loop, broker, state = recon
        await broker.connect()
        assert state.last_reconcile_time is None
        await loop.reconcile()
        assert state.last_reconcile_time is not None

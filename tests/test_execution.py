"""Tests for Execution Engine."""

import pytest
from datetime import datetime
from execution.executor import ExecutionEngine
from execution.risk import RiskGovernor
from brokers.bybit_broker import BybitBroker
from models.schemas import SetupSignal, TradingState


@pytest.fixture
def setup():
    config = {"karim": {
        "mode": "paper", "max_slippage_pct": 0.1, "extended_move_filter_atr": 2.0,
        "risk_per_trade_pct": 0.5, "max_daily_drawdown_pct": 1.5,
        "max_consecutive_losses": 2, "max_stop_distance_pct": 2.0,
        "max_spread_pct": 0.05, "allocated_capital": 500, "leverage": 5,
        "max_leverage": 10, "paper_slippage_pct": 0.02,
    }}
    broker = BybitBroker(config)
    risk = RiskGovernor(config)
    engine = ExecutionEngine(config, broker, risk_governor=risk)
    state = TradingState()
    state.data_feed_healthy = True
    state.exchange_connected = True
    state.last_reconcile_time = datetime.utcnow()
    return engine, broker, state


class TestExecution:
    async def test_successful_execution(self, setup):
        engine, broker, state = setup
        await broker.connect()
        signal = SetupSignal(
            setup_type="FBAD", direction="short", entry_price=87200,
            stop_price=87500, tp1_price=86800, tp2_price=85800,
        )
        fill = await engine.execute(signal, state, current_price=87200, atr=300)
        assert fill is not None
        assert fill.side == "short"

    async def test_slippage_abort(self, setup):
        engine, broker, state = setup
        await broker.connect()
        signal = SetupSignal(
            setup_type="FBAD", direction="short", entry_price=87200,
            stop_price=87500, tp1_price=86800, tp2_price=85800,
        )
        # Price moved 0.5% from trigger → abort
        fill = await engine.execute(signal, state, current_price=87640, atr=300)
        assert fill is None

    async def test_extended_move_abort(self, setup):
        engine, broker, state = setup
        await broker.connect()
        signal = SetupSignal(
            setup_type="FBAD", direction="short", entry_price=87200,
            stop_price=87500, tp1_price=86800, tp2_price=85800,
        )
        # Price moved > 2x ATR from trigger
        fill = await engine.execute(signal, state, current_price=86500, atr=300)
        assert fill is None

    async def test_signal_only_mode(self, setup):
        engine, broker, state = setup
        engine.mode = "signal_only"
        await broker.connect()
        signal = SetupSignal(
            setup_type="FBAD", direction="short", entry_price=87200,
            stop_price=87500, tp1_price=86800, tp2_price=85800,
        )
        fill = await engine.execute(signal, state, current_price=87200, atr=300)
        assert fill is None  # Signal only — no execution

    async def test_invalid_price(self, setup):
        engine, broker, state = setup
        signal = SetupSignal(setup_type="FBAD", direction="short", entry_price=87200, stop_price=87500)
        fill = await engine.execute(signal, state, current_price=0, atr=300)
        assert fill is None

"""Tests for TradingState persistence and helpers."""

import asyncio
import os
import pytest
import pytest_asyncio
from datetime import datetime, timedelta

import aiosqlite

from models.schemas import TradingState, Position
from core.state import persist_state, load_state, reset_daily, record_trade_result, state_to_dict

TEST_DB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "test_state.db")


@pytest_asyncio.fixture
async def setup_db():
    """Create a fresh test DB with schema."""
    schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "schema.sql")
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    async with aiosqlite.connect(TEST_DB) as db:
        with open(schema_path) as f:
            await db.executescript(f.read())
        await db.commit()
    yield
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)


@pytest.mark.asyncio
async def test_persist_and_load(setup_db):
    """Persist state and load it back."""
    state = TradingState()
    state.daily_pnl = 23.40
    state.consecutive_losses = 1
    state.market_state = "distribution_after_sweep"
    state.mode = "signal_only"

    await persist_state(state, TEST_DB)
    loaded = await load_state(TEST_DB)

    assert loaded is not None
    assert loaded.daily_pnl == 23.40
    assert loaded.consecutive_losses == 1
    assert loaded.market_state == "distribution_after_sweep"


@pytest.mark.asyncio
async def test_persist_with_position(setup_db):
    """Persist state with open position."""
    state = TradingState()
    state.open_positions["BTCUSDT"] = Position(
        ticker="BTCUSDT", side="short", size_coins=0.00833,
        entry_price=87200, stop_price=87500, tp1_price=86800, tp2_price=85800,
        leverage=5, state="position_open", opened_at=datetime(2026, 3, 24, 14, 0),
    )

    await persist_state(state, TEST_DB)
    loaded = await load_state(TEST_DB)

    assert "BTCUSDT" in loaded.open_positions
    pos = loaded.open_positions["BTCUSDT"]
    assert pos.side == "short"
    assert pos.entry_price == 87200


@pytest.mark.asyncio
async def test_load_empty_db(setup_db):
    """Empty state table → returns None."""
    loaded = await load_state(TEST_DB)
    assert loaded is None


def test_reset_daily():
    """reset_daily zeros out daily counters."""
    state = TradingState()
    state.daily_pnl = -5.0
    state.daily_trades_won = 3
    state.daily_trades_lost = 2
    state.consecutive_losses = 2
    state.cooldown_until = datetime.utcnow()

    reset_daily(state)

    assert state.daily_pnl == 0.0
    assert state.daily_trades_won == 0
    assert state.daily_trades_lost == 0
    assert state.consecutive_losses == 0
    assert state.cooldown_until is None


def test_record_win():
    """Win resets consecutive losses."""
    state = TradingState()
    state.consecutive_losses = 2
    record_trade_result(state, 5.0)
    assert state.daily_pnl == 5.0
    assert state.daily_trades_won == 1
    assert state.consecutive_losses == 0


def test_record_loss_triggers_cooldown():
    """2 consecutive losses → cooldown triggered."""
    state = TradingState()
    config = {"karim": {"max_consecutive_losses": 2, "cooldown_minutes": 30}}
    record_trade_result(state, -2.5, config)
    assert state.consecutive_losses == 1
    assert state.cooldown_until is None

    record_trade_result(state, -2.5, config)
    assert state.consecutive_losses == 2
    assert state.cooldown_until is not None


def test_to_dict():
    """state_to_dict produces a JSON-serializable dict."""
    state = TradingState()
    state.daily_pnl = 10.5
    state.market_state = "trend_down"
    d = state_to_dict(state)
    assert d["daily_pnl"] == 10.5
    assert d["market_state"] == "trend_down"
    assert isinstance(d, dict)

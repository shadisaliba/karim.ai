"""Tests for broker adapters — paper mode."""

import pytest
from brokers.bybit_broker import BybitBroker
from brokers.binance_broker import BinanceBroker


@pytest.fixture
def bybit():
    return BybitBroker({"karim": {"allocated_capital": 500, "paper_slippage_pct": 0.02}})


@pytest.fixture
def binance():
    return BinanceBroker({"karim": {"allocated_capital": 500, "paper_slippage_pct": 0.02}})


class TestBybitBroker:
    async def test_connect(self, bybit):
        assert await bybit.connect() is True
        assert await bybit.ping() is True

    async def test_open_long(self, bybit):
        await bybit.connect()
        fill = await bybit.open_long("BTCUSDT", 0.01, 5, 85000, [87500, 88000])
        assert fill.side == "long"
        assert fill.size_coins == 0.01
        assert fill.paper is True

    async def test_open_short(self, bybit):
        await bybit.connect()
        fill = await bybit.open_short("BTCUSDT", 0.01, 5, 88000, [86000, 85000])
        assert fill.side == "short"
        assert fill.size_coins == 0.01

    async def test_close_position(self, bybit):
        await bybit.connect()
        await bybit.open_long("BTCUSDT", 0.01, 5, 85000, [87500])
        fill = await bybit.close_position("BTCUSDT")
        assert "close" in fill.side or fill.side != ""
        pos = await bybit.get_position("BTCUSDT")
        assert pos is None

    async def test_partial_close(self, bybit):
        await bybit.connect()
        await bybit.open_long("BTCUSDT", 0.01, 5, 85000, [87500])
        fill = await bybit.close_position("BTCUSDT", 0.5)
        pos = await bybit.get_position("BTCUSDT")
        assert pos is not None
        assert abs(pos.size_coins - 0.005) < 0.001

    async def test_modify_stop(self, bybit):
        await bybit.connect()
        await bybit.open_long("BTCUSDT", 0.01, 5, 85000, [87500])
        result = await bybit.modify_stop("BTCUSDT", 85500)
        assert result is True

    async def test_has_stop(self, bybit):
        await bybit.connect()
        await bybit.open_long("BTCUSDT", 0.01, 5, 85000, [87500])
        assert await bybit.has_stop_order("BTCUSDT") is True

    async def test_get_balance(self, bybit):
        balance = await bybit.get_balance()
        assert balance == 500.0

    async def test_ping(self, bybit):
        assert await bybit.ping() is False  # Not connected yet
        await bybit.connect()
        assert await bybit.ping() is True


class TestBinanceBroker:
    async def test_connect(self, binance):
        assert await binance.connect() is True

    async def test_open_close(self, binance):
        await binance.connect()
        fill = await binance.open_short("BTCUSDT", 0.005, 3, 89000, [86000])
        assert fill.side == "short"
        pos = await binance.get_position("BTCUSDT")
        assert pos is not None
        await binance.close_position("BTCUSDT")
        pos = await binance.get_position("BTCUSDT")
        assert pos is None

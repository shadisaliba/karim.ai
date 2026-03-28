"""Shared test fixtures for Karim."""

import os
import sys
from datetime import datetime, timedelta

import pytest
import yaml

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from models.schemas import Candle


def make_candle(
    open: float,
    high: float,
    low: float,
    close: float,
    volume: float = 100.0,
    timeframe: str = "5m",
    timestamp: datetime = None,
    trades: int = 50,
    instrument: str = "BTCUSDT",
) -> Candle:
    """Create a candle with sensible defaults for testing."""
    if timestamp is None:
        timestamp = datetime(2026, 1, 15, 12, 0, 0)
    close_time = timestamp + timedelta(minutes=5)
    return Candle(
        timestamp=timestamp,
        close_time=close_time,
        timeframe=timeframe,
        instrument=instrument,
        open=open,
        high=high,
        low=low,
        close=close,
        volume=volume,
        trades=trades,
        is_closed=True,
    )


def make_candles(ohlcv_list: list, timeframe: str = "5m", start_time: datetime = None) -> list:
    """Create multiple candles from [(o, h, l, c), ...] or [(o, h, l, c, v), ...] tuples."""
    if start_time is None:
        start_time = datetime(2026, 1, 15, 12, 0, 0)
    candles = []
    for i, item in enumerate(ohlcv_list):
        o, h, l, c = item[0], item[1], item[2], item[3]
        v = item[4] if len(item) > 4 else 100.0
        ts = start_time + timedelta(minutes=5 * i)
        candles.append(make_candle(o, h, l, c, volume=v, timeframe=timeframe, timestamp=ts))
    return candles


@pytest.fixture
def default_config():
    """Load config.yaml as a dict."""
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

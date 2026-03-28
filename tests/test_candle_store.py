"""Tests for CandleStore — SQLite candle cache."""

import asyncio
import os
import pytest
import pytest_asyncio
from datetime import datetime, timedelta

import aiosqlite

from data.candle_store import CandleStore
from tests.conftest import make_candle

TEST_DB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "test_candles.db")


@pytest_asyncio.fixture
async def store():
    """Create a fresh CandleStore with test DB."""
    schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "schema.sql")
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    async with aiosqlite.connect(TEST_DB) as db:
        with open(schema_path) as f:
            await db.executescript(f.read())
        await db.commit()
    s = CandleStore(db_path=TEST_DB)
    yield s
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)


@pytest.mark.asyncio
async def test_add_and_get(store):
    """Add candles and retrieve them."""
    c1 = make_candle(100, 110, 90, 105, timestamp=datetime(2026, 1, 1, 12, 0))
    c2 = make_candle(105, 115, 95, 110, timestamp=datetime(2026, 1, 1, 12, 5))
    await store.add(c1)
    await store.add(c2)
    candles = await store.get("5m", 10)
    assert len(candles) == 2
    assert candles[0].open == 100  # Oldest first
    assert candles[1].open == 105


@pytest.mark.asyncio
async def test_get_latest(store):
    """get_latest returns the most recent candle."""
    c1 = make_candle(100, 110, 90, 105, timestamp=datetime(2026, 1, 1, 12, 0))
    c2 = make_candle(105, 115, 95, 110, timestamp=datetime(2026, 1, 1, 12, 5))
    await store.add(c1)
    await store.add(c2)
    latest = await store.get_latest("5m")
    assert latest is not None
    assert latest.open == 105


@pytest.mark.asyncio
async def test_empty_store(store):
    """Empty store returns empty list and None."""
    candles = await store.get("5m", 10)
    assert candles == []
    latest = await store.get_latest("5m")
    assert latest is None


@pytest.mark.asyncio
async def test_backfill(store):
    """Backfill adds multiple candles."""
    candles = [
        make_candle(100 + i, 110 + i, 90 + i, 105 + i, timestamp=datetime(2026, 1, 1, 12, i * 5))
        for i in range(10)
    ]
    count = await store.backfill("5m", candles)
    assert count == 10
    stored = await store.get("5m", 20)
    assert len(stored) == 10


@pytest.mark.asyncio
async def test_trim(store):
    """Trim removes oldest candles beyond buffer size."""
    candles = [
        make_candle(100 + i, 110 + i, 90 + i, 105 + i, timestamp=datetime(2026, 1, 1, 12, 0) + timedelta(minutes=5 * i))
        for i in range(350)
    ]
    await store.backfill("5m", candles)
    removed = await store.trim("5m")
    assert removed == 50  # 350 - 300 buffer
    stored = await store.get("5m", 500)
    assert len(stored) == 300


@pytest.mark.asyncio
async def test_is_fresh(store):
    """is_fresh checks candle age."""
    c = make_candle(100, 110, 90, 105, timestamp=datetime.utcnow() - timedelta(seconds=10))
    c.close_time = datetime.utcnow() - timedelta(seconds=5)
    await store.add(c)
    assert await store.is_fresh("5m", 60) is True
    assert await store.is_fresh("5m", 1) is False


@pytest.mark.asyncio
async def test_dedup_on_backfill(store):
    """Duplicate timestamps should not create duplicate entries."""
    c1 = make_candle(100, 110, 90, 105, timestamp=datetime(2026, 1, 1, 12, 0))
    await store.add(c1)
    count = await store.backfill("5m", [c1])
    assert count == 1  # Counts the attempt
    stored = await store.get("5m", 10)
    assert len(stored) == 1  # No duplicate

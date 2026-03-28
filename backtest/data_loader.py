"""Fetch historical klines from Binance REST, cache in SQLite, handle pagination.
Section 17.3."""

import os
from datetime import datetime

import aiosqlite
import structlog

from data.binance_rest import BinanceREST
from data.candle_store import CandleStore
from models.schemas import Candle

log = structlog.get_logger()

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "karim.db")


class BacktestDataLoader:
    def __init__(self, config: dict = None, db_path: str = None):
        self.config = config or {}
        self.db_path = db_path or DB_PATH
        self.rest = BinanceREST(config)
        self.candle_store = CandleStore(self.db_path)

    async def load(self, symbol: str, interval: str, start_date: str, end_date: str) -> list[Candle]:
        """Load historical candles, fetching from Binance if not cached."""
        # Try cache first
        cached = await self._load_cached(symbol, interval, start_date, end_date)
        if cached:
            log.info("backtest_data_cached", symbol=symbol, interval=interval, count=len(cached))
            return cached

        # Fetch from Binance
        log.info("backtest_data_fetching", symbol=symbol, interval=interval,
                 start=start_date, end=end_date)
        candles = await self.rest.fetch_historical_klines(symbol, interval, start_date, end_date)

        # Cache
        if candles:
            await self.candle_store.backfill(interval, candles)
            log.info("backtest_data_cached_new", count=len(candles))

        return candles

    async def _load_cached(self, symbol: str, interval: str,
                           start_date: str, end_date: str) -> list[Candle]:
        """Try to load from SQLite cache."""
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """SELECT timestamp, close_time, timeframe, instrument,
                          open, high, low, close, volume, trades
                   FROM candles
                   WHERE instrument = ? AND timeframe = ?
                     AND timestamp >= ? AND timestamp <= ?
                   ORDER BY timestamp ASC""",
                (symbol, interval, start_dt.isoformat(), end_dt.isoformat()),
            )
            rows = await cursor.fetchall()

        if not rows:
            return []

        candles = []
        for row in rows:
            candles.append(Candle(
                timestamp=datetime.fromisoformat(row[0]),
                close_time=datetime.fromisoformat(row[1]),
                timeframe=row[2], instrument=row[3],
                open=row[4], high=row[5], low=row[6], close=row[7],
                volume=row[8], trades=row[9], is_closed=True,
            ))
        return candles

"""SQLite-backed rolling candle buffers per timeframe — Section 7.5.
Performance-optimized: persistent connection, batch inserts, ASC ordering."""

import os
from datetime import datetime, timedelta
from typing import Optional

import aiosqlite
import structlog

from models.schemas import Candle

log = structlog.get_logger()

BUFFER_SIZES = {
    "1m": 500,
    "5m": 300,
    "15m": 200,
    "1h": 168,
    "4h": 120,
}

TF_NORMALIZE = {"1M": "1m", "5M": "5m", "15M": "15m", "1H": "1h", "4H": "4h",
                "1m": "1m", "5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h"}


def _norm_tf(tf: str) -> str:
    return TF_NORMALIZE.get(tf, tf.lower())


def _candle_from_row(row) -> Candle:
    return Candle(
        timestamp=datetime.fromisoformat(row[0]),
        close_time=datetime.fromisoformat(row[1]),
        timeframe=row[2],
        instrument=row[3],
        open=row[4], high=row[5], low=row[6], close=row[7],
        volume=row[8], trades=row[9],
        is_closed=True,
    )


class CandleStore:
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "karim.db")
        self.db_path = db_path
        self._db: Optional[aiosqlite.Connection] = None

    async def _conn(self) -> aiosqlite.Connection:
        """Persistent connection — reuse instead of opening per query."""
        if self._db is None:
            self._db = await aiosqlite.connect(self.db_path)
            await self._db.execute("PRAGMA journal_mode=WAL")
            await self._db.execute("PRAGMA synchronous=NORMAL")
            await self._db.execute("PRAGMA cache_size=-8000")  # 8MB cache
        return self._db

    async def close(self):
        if self._db:
            await self._db.close()
            self._db = None

    async def add(self, candle: Candle) -> None:
        """Add a closed candle to the store."""
        tf = _norm_tf(candle.timeframe)
        db = await self._conn()
        await db.execute(
            """INSERT OR REPLACE INTO candles
               (instrument, timeframe, timestamp, close_time, open, high, low, close, volume, trades)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (candle.instrument, tf,
             candle.timestamp.isoformat(), candle.close_time.isoformat(),
             candle.open, candle.high, candle.low, candle.close,
             candle.volume, candle.trades),
        )
        await db.commit()

    async def get(self, tf: str, n: int, instrument: str = "BTCUSDT") -> list[Candle]:
        """Get last N closed candles ordered oldest first. Uses subquery to avoid in-memory reverse."""
        tf = _norm_tf(tf)
        db = await self._conn()
        cursor = await db.execute(
            """SELECT timestamp, close_time, timeframe, instrument, open, high, low, close, volume, trades
               FROM (
                   SELECT * FROM candles
                   WHERE instrument = ? AND timeframe = ?
                   ORDER BY timestamp DESC LIMIT ?
               ) ORDER BY timestamp ASC""",
            (instrument, tf, n),
        )
        rows = await cursor.fetchall()
        return [_candle_from_row(r) for r in rows]

    async def get_latest(self, tf: str, instrument: str = "BTCUSDT") -> Optional[Candle]:
        tf = _norm_tf(tf)
        db = await self._conn()
        cursor = await db.execute(
            """SELECT timestamp, close_time, timeframe, instrument, open, high, low, close, volume, trades
               FROM candles WHERE instrument = ? AND timeframe = ?
               ORDER BY timestamp DESC LIMIT 1""",
            (instrument, tf),
        )
        row = await cursor.fetchone()
        return _candle_from_row(row) if row else None

    async def is_fresh(self, tf: str, max_age_seconds: float, instrument: str = "BTCUSDT") -> bool:
        tf = _norm_tf(tf)
        latest = await self.get_latest(tf, instrument)
        if latest is None:
            return False
        age = (datetime.utcnow() - latest.close_time).total_seconds()
        return age <= max_age_seconds

    async def backfill(self, tf: str, candles: list[Candle]) -> int:
        """Bulk insert candles using executemany for 10-50x speedup."""
        tf = _norm_tf(tf)
        if not candles:
            return 0
        db = await self._conn()
        rows = [
            (c.instrument, tf, c.timestamp.isoformat(), c.close_time.isoformat(),
             c.open, c.high, c.low, c.close, c.volume, c.trades)
            for c in candles
        ]
        await db.executemany(
            """INSERT OR IGNORE INTO candles
               (instrument, timeframe, timestamp, close_time, open, high, low, close, volume, trades)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
        await db.commit()
        return len(rows)

    async def trim(self, tf: str, instrument: str = "BTCUSDT") -> int:
        """Trim to buffer size, returns count removed."""
        tf = _norm_tf(tf)
        max_size = BUFFER_SIZES.get(tf, 300)
        db = await self._conn()
        cursor = await db.execute(
            "SELECT COUNT(*) FROM candles WHERE instrument = ? AND timeframe = ?",
            (instrument, tf),
        )
        row = await cursor.fetchone()
        total = row[0] if row else 0

        if total <= max_size:
            return 0

        excess = total - max_size
        await db.execute(
            """DELETE FROM candles WHERE rowid IN (
                   SELECT rowid FROM candles
                   WHERE instrument = ? AND timeframe = ?
                   ORDER BY timestamp ASC LIMIT ?
               )""",
            (instrument, tf, excess),
        )
        await db.commit()
        return excess

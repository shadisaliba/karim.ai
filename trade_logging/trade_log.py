"""TradeLogWriter — SQLite CRUD for trade_log table."""

import json
import os
from datetime import datetime
from typing import Optional

import aiosqlite
import structlog

from models.schemas import TradeLog

log = structlog.get_logger()

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "karim.db")


class TradeLogWriter:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self._daily_count = 0
        self._current_date = ""

    def generate_id(self) -> str:
        """Generate trade ID in T-YYYYMMDD-NNN format."""
        today = datetime.utcnow().strftime("%Y%m%d")
        if today != self._current_date:
            self._current_date = today
            self._daily_count = 0
        self._daily_count += 1
        return f"T-{today}-{self._daily_count:03d}"

    async def write(self, entry: TradeLog) -> str:
        """Write a trade log entry. Returns trade_id."""
        if not entry.trade_id:
            entry.trade_id = self.generate_id()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT OR REPLACE INTO trade_log
                   (trade_id, timestamp, instrument, market_state, htf_bias, ltf_bias,
                    session, atr_value, atr_vs_avg, ema_21, ema_50, ema_200,
                    structure_sequence, setup_type, combined_score, displacement_strength,
                    retrace_quality, fvg_quality, sweep_details, displacement_details,
                    retrace_details, fvg_details, signal_generated, trade_taken,
                    skip_reason, risk_check_results, entry_price, stop_price, tp1_price,
                    tp2_price, position_size_coins, notional_usd, leverage, risk_usd,
                    exit_price, exit_reason, pnl_usd, pnl_pct, r_multiple,
                    duration_minutes, tp1_hit, tp1_time, reasoning_chain, knowledge_base_refs)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    entry.trade_id,
                    entry.timestamp.isoformat() if entry.timestamp else datetime.utcnow().isoformat(),
                    entry.instrument, entry.market_state, entry.htf_bias, entry.ltf_bias,
                    entry.session, entry.atr_value, entry.atr_vs_avg,
                    entry.ema_21, entry.ema_50, entry.ema_200,
                    entry.structure_sequence, entry.setup_type, entry.combined_score,
                    entry.displacement_strength, entry.retrace_quality, entry.fvg_quality,
                    json.dumps(entry.sweep_details) if entry.sweep_details else None,
                    json.dumps(entry.displacement_details) if entry.displacement_details else None,
                    json.dumps(entry.retrace_details) if entry.retrace_details else None,
                    json.dumps(entry.fvg_details) if entry.fvg_details else None,
                    1 if entry.signal_generated else 0,
                    1 if entry.trade_taken else 0,
                    entry.skip_reason,
                    json.dumps(entry.risk_check_results) if entry.risk_check_results else None,
                    entry.entry_price, entry.stop_price, entry.tp1_price, entry.tp2_price,
                    entry.position_size_coins, entry.notional_usd, entry.leverage, entry.risk_usd,
                    entry.exit_price, entry.exit_reason, entry.pnl_usd, entry.pnl_pct,
                    entry.r_multiple, entry.duration_minutes,
                    1 if entry.tp1_hit else 0 if entry.tp1_hit is not None else None,
                    entry.tp1_time.isoformat() if entry.tp1_time else None,
                    entry.reasoning_chain,
                    json.dumps(entry.knowledge_base_refs),
                ),
            )
            await db.commit()

        log.info("trade_logged", trade_id=entry.trade_id, taken=entry.trade_taken)
        return entry.trade_id

    async def get_recent(self, limit: int = 10) -> list[dict]:
        """Get recent trade log entries."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM trade_log ORDER BY timestamp DESC LIMIT ?", (limit,)
            )
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_by_id(self, trade_id: str) -> Optional[dict]:
        """Get a single trade log entry."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM trade_log WHERE trade_id = ?", (trade_id,))
            row = await cursor.fetchone()
        return dict(row) if row else None

"""TradingState with persist/load/reset_daily/record_trade_result/to_dict — Section 3.2."""

import json
import os
from datetime import datetime, timedelta
from typing import Optional

import aiosqlite
import structlog

from models.schemas import TradingState, Position

log = structlog.get_logger()


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "karim.db")


async def persist_state(state: TradingState, db_path: str = DB_PATH) -> None:
    """Save all critical fields to SQLite state table."""
    now = datetime.utcnow().isoformat()
    fields = {
        "daily_pnl": json.dumps(state.daily_pnl),
        "consecutive_losses": json.dumps(state.consecutive_losses),
        "cooldown_until": json.dumps(state.cooldown_until.isoformat() if state.cooldown_until else None),
        "market_state": json.dumps(state.market_state),
        "is_halted": json.dumps(state.is_halted),
        "mode": json.dumps(state.mode),
        "daily_trades_won": json.dumps(state.daily_trades_won),
        "daily_trades_lost": json.dumps(state.daily_trades_lost),
        "open_positions": json.dumps(_serialize_positions(state.open_positions)),
    }
    async with aiosqlite.connect(db_path) as db:
        for key, value in fields.items():
            await db.execute(
                "INSERT OR REPLACE INTO state (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, now),
            )
        await db.commit()


async def load_state(db_path: str = DB_PATH) -> Optional[TradingState]:
    """Restore TradingState from SQLite."""
    if not os.path.exists(db_path):
        return None
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute("SELECT key, value FROM state")
        rows = await cursor.fetchall()

    if not rows:
        return None

    state = TradingState()
    kv = {k: json.loads(v) for k, v in rows}

    state.daily_pnl = kv.get("daily_pnl", 0.0)
    state.consecutive_losses = kv.get("consecutive_losses", 0)
    state.market_state = kv.get("market_state", "unknown")
    state.is_halted = kv.get("is_halted", False)
    state.mode = kv.get("mode", "signal_only")
    state.daily_trades_won = kv.get("daily_trades_won", 0)
    state.daily_trades_lost = kv.get("daily_trades_lost", 0)

    cooldown = kv.get("cooldown_until")
    if cooldown:
        state.cooldown_until = datetime.fromisoformat(cooldown)

    positions_data = kv.get("open_positions", {})
    state.open_positions = _deserialize_positions(positions_data)

    return state


def reset_daily(state: TradingState) -> None:
    """Reset daily counters. Call at 00:00 UTC."""
    state.daily_pnl = 0.0
    state.daily_trades_won = 0
    state.daily_trades_lost = 0
    state.consecutive_losses = 0
    state.cooldown_until = None
    log.info("daily_reset")


def record_trade_result(state: TradingState, pnl_usd: float, config: dict = None) -> None:
    """Update state after a trade closes."""
    state.daily_pnl += pnl_usd

    if pnl_usd >= 0:
        state.daily_trades_won += 1
        state.consecutive_losses = 0
    else:
        state.daily_trades_lost += 1
        state.consecutive_losses += 1

    # Check cooldown trigger
    if config:
        karim = config.get("karim", {})
        max_consec = karim.get("max_consecutive_losses", 2)
        cooldown_min = karim.get("cooldown_minutes", 30)
        if state.consecutive_losses >= max_consec:
            state.cooldown_until = datetime.utcnow() + timedelta(minutes=cooldown_min)
            log.warning("cooldown_triggered", losses=state.consecutive_losses, until=state.cooldown_until)


def state_to_dict(state: TradingState) -> dict:
    """Serialize TradingState to a dict for JSON/dashboard."""
    return {
        "current_prices": state.current_prices,
        "current_spread": state.current_spread,
        "daily_pnl": state.daily_pnl,
        "consecutive_losses": state.consecutive_losses,
        "cooldown_until": state.cooldown_until.isoformat() if state.cooldown_until else None,
        "market_state": state.market_state,
        "market_state_reasoning": state.market_state_reasoning,
        "data_feed_healthy": state.data_feed_healthy,
        "exchange_connected": state.exchange_connected,
        "is_halted": state.is_halted,
        "halt_reason": state.halt_reason,
        "current_session": state.current_session,
        "mode": state.mode,
        "daily_trades_won": state.daily_trades_won,
        "daily_trades_lost": state.daily_trades_lost,
        "open_positions": _serialize_positions(state.open_positions),
        "active_fvgs_count": len(state.active_fvgs),
        "liquidity_levels_count": len(state.liquidity_levels),
        "signal_markers": state.signal_markers,
    }


def _serialize_positions(positions: dict) -> dict:
    """Convert Position objects to dicts."""
    result = {}
    for key, pos in positions.items():
        if isinstance(pos, Position):
            result[key] = {
                "ticker": pos.ticker, "side": pos.side, "size_coins": pos.size_coins,
                "entry_price": pos.entry_price, "stop_price": pos.stop_price,
                "tp1_price": pos.tp1_price, "tp2_price": pos.tp2_price,
                "leverage": pos.leverage, "state": pos.state,
                "opened_at": pos.opened_at.isoformat() if pos.opened_at else None,
                "unrealized_pnl": pos.unrealized_pnl,
            }
        else:
            result[key] = pos
    return result


def _deserialize_positions(data: dict) -> dict:
    """Convert dicts back to Position objects."""
    result = {}
    for key, d in data.items():
        if isinstance(d, dict):
            result[key] = Position(
                ticker=d.get("ticker", ""),
                side=d.get("side", ""),
                size_coins=d.get("size_coins", 0),
                entry_price=d.get("entry_price", 0),
                stop_price=d.get("stop_price", 0),
                tp1_price=d.get("tp1_price", 0),
                tp2_price=d.get("tp2_price", 0),
                leverage=d.get("leverage", 1),
                state=d.get("state", "entry_pending"),
                opened_at=datetime.fromisoformat(d["opened_at"]) if d.get("opened_at") else None,
                unrealized_pnl=d.get("unrealized_pnl", 0),
            )
    return result

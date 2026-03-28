"""Startup recovery — load state, check exchange, handle mismatches, backfill candles.
Section 15.1."""

from datetime import datetime

import structlog

from models.schemas import TradingState
from core.state import load_state, persist_state
from brokers.base_broker import BaseBroker
from data.candle_store import CandleStore

log = structlog.get_logger()

TF_MAX_AGE = {
    "1m": 120, "5m": 600, "15m": 1800, "1H": 7200, "4H": 28800,
}
TF_BUFFER = {
    "1m": 500, "5m": 300, "15m": 200, "1H": 168, "4H": 120,
}


async def startup_recovery(
    config: dict, broker: BaseBroker, candle_store: CandleStore,
    state: TradingState, binance_rest=None, alert_dispatcher=None,
) -> None:
    """Called on every startup. Handles both fresh start and crash recovery."""

    # 1. Load persisted state
    saved = await load_state()
    if saved:
        state.daily_pnl = saved.daily_pnl
        state.consecutive_losses = saved.consecutive_losses
        state.cooldown_until = saved.cooldown_until
        state.mode = saved.mode
        log.info("state_restored", daily_pnl=state.daily_pnl, losses=state.consecutive_losses)

    # 2. Connect to exchange
    connected = await broker.connect()
    if not connected:
        raise RuntimeError("Cannot connect to exchange on startup")
    state.exchange_connected = True

    # 3. Query exchange for actual positions
    exchange_positions = await broker.get_all_positions()

    # 4. Compare to saved state
    instruments = config.get("karim", {}).get("instruments", ["BTCUSDT"])
    for instrument in instruments:
        exchange_pos = exchange_positions.get(instrument)
        saved_pos = (saved.open_positions.get(instrument) if saved else None)

        if exchange_pos and not saved_pos:
            # ORPHANED
            log.critical("orphaned_position", instrument=instrument)
            if not await broker.has_stop_order(instrument):
                emergency_stop = exchange_pos.entry_price * 1.02
                await broker.place_emergency_stop(instrument, emergency_stop)
                log.critical("emergency_stop_placed", instrument=instrument)
            state.open_positions[instrument] = exchange_pos
            if alert_dispatcher:
                await alert_dispatcher.send("CRITICAL", f"Orphaned {instrument} position recovered")

        elif saved_pos and not exchange_pos:
            # CLOSED WHILE DOWN
            trades = await broker.get_recent_trades(instrument, since=saved_pos.opened_at or datetime.utcnow())
            log.warning("position_closed_while_offline", instrument=instrument, trades_found=len(trades))
            if alert_dispatcher:
                await alert_dispatcher.send("WARNING", f"{instrument} closed while offline")

        elif exchange_pos and saved_pos:
            # BOTH EXIST
            if hasattr(exchange_pos, 'size_coins') and hasattr(saved_pos, 'size_coins'):
                if abs(exchange_pos.size_coins - saved_pos.size_coins) > 0.0001:
                    log.warning("size_mismatch_startup", exchange=exchange_pos.size_coins, saved=saved_pos.size_coins)
                    state.open_positions[instrument] = exchange_pos
                else:
                    state.open_positions[instrument] = saved_pos

    # 5. Backfill candle store
    # Binance REST uses lowercase intervals (1h, 4h), our internal keys are 1H, 4H
    REST_INTERVAL = {"1m": "1m", "5m": "5m", "15m": "15m", "1H": "1h", "4H": "4h"}
    if binance_rest:
        for tf in ["1m", "5m", "15m", "1H", "4H"]:
            max_age = TF_MAX_AGE.get(tf, 600)
            if not await candle_store.is_fresh(tf, max_age):
                try:
                    rest_interval = REST_INTERVAL.get(tf, tf.lower())
                    candles = await binance_rest.fetch_klines("BTCUSDT", rest_interval, TF_BUFFER.get(tf, 300))
                    count = await candle_store.backfill(tf, candles)
                    log.info("backfilled", timeframe=tf, count=count)
                except Exception as e:
                    log.warning("backfill_failed", timeframe=tf, error=str(e))

    log.info("startup_recovery_complete", positions=len(state.open_positions))

"""Simulate fills with slippage, intra-candle stop priority. Section 17.2."""

from typing import Optional

from models.schemas import Candle, SetupSignal


class PaperExecutor:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.slippage_pct = karim.get("backtest_default_slippage_pct", 0.02) / 100
        self.risk_pct = karim.get("risk_per_trade_pct", 0.5) / 100
        self._open_trades: list[dict] = []

    def execute(self, signal: SetupSignal, candle: Candle, equity: float) -> Optional[dict]:
        """Simulate a fill for a signal. Returns trade dict or None."""
        if not signal or not signal.entry_price:
            return None

        # Apply slippage
        if signal.direction == "short":
            fill_price = signal.entry_price * (1 - self.slippage_pct)
        else:
            fill_price = signal.entry_price * (1 + self.slippage_pct)

        # Position sizing
        stop_dist = abs(fill_price - signal.stop_price)
        if stop_dist == 0:
            return None
        risk_usd = equity * self.risk_pct
        size_coins = risk_usd / stop_dist

        trade = {
            "setup_type": signal.setup_type,
            "direction": signal.direction,
            "entry_price": fill_price,
            "stop_price": signal.stop_price,
            "tp1_price": signal.tp1_price,
            "tp2_price": signal.tp2_price,
            "size_coins": size_coins,
            "risk_usd": risk_usd,
            "entry_time": candle.timestamp,
            "exit_price": None,
            "exit_time": None,
            "pnl_usd": None,
            "r_multiple": None,
            "duration_minutes": None,
            "exit_reason": None,
        }
        self._open_trades.append(trade)
        return None  # Trade opened, not yet closed

    def check_positions(self, candle: Candle, completed_trades: list) -> None:
        """Check open trades against current candle for stops/TPs.
        Rule: If both stop AND TP within candle range, stop hit first (worst case).
        """
        still_open = []
        for trade in self._open_trades:
            result = self._check_trade(trade, candle)
            if result:
                completed_trades.append(result)
            else:
                still_open.append(trade)
        self._open_trades = still_open

    def _check_trade(self, trade: dict, candle: Candle) -> Optional[dict]:
        """Check if a trade should be closed by this candle."""
        stop = trade["stop_price"]
        tp1 = trade["tp1_price"]
        entry = trade["entry_price"]
        risk = abs(entry - stop)

        if trade["direction"] == "short":
            stop_hit = candle.high >= stop
            tp_hit = candle.low <= tp1
        else:
            stop_hit = candle.low <= stop
            tp_hit = candle.high >= tp1

        # Worst case: if both hit, stop takes priority
        if stop_hit and tp_hit:
            return self._close_trade(trade, stop, candle, "stop_and_tp_same_candle")
        elif stop_hit:
            exit_price = stop + (stop * self.slippage_pct if trade["direction"] == "short" else -stop * self.slippage_pct)
            return self._close_trade(trade, exit_price, candle, "stopped_out")
        elif tp_hit:
            exit_price = tp1 - (tp1 * self.slippage_pct if trade["direction"] == "short" else tp1 * self.slippage_pct)
            return self._close_trade(trade, exit_price, candle, "tp1_hit")

        return None

    def _close_trade(self, trade: dict, exit_price: float, candle: Candle, reason: str) -> dict:
        """Close a trade and compute P&L."""
        entry = trade["entry_price"]
        size = trade["size_coins"]
        risk = trade["risk_usd"]

        if trade["direction"] == "short":
            pnl = (entry - exit_price) * size
        else:
            pnl = (exit_price - entry) * size

        r_multiple = pnl / risk if risk > 0 else 0
        duration = (candle.timestamp - trade["entry_time"]).total_seconds() / 60 if trade["entry_time"] else 0

        trade["exit_price"] = exit_price
        trade["exit_time"] = candle.timestamp
        trade["pnl_usd"] = round(pnl, 4)
        trade["r_multiple"] = round(r_multiple, 3)
        trade["duration_minutes"] = round(duration)
        trade["exit_reason"] = reason
        return trade

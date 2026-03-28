"""Feed candles one-at-a-time through SAME modules as live, multi-TF sync, no look-ahead.
Section 17.4."""

from datetime import datetime
from typing import Optional

import structlog

from models.schemas import Candle, BacktestResult, TradeLog, SetupSignal, TradingState
from modules.market_state import MarketStateClassifier
from modules.setup_detector import SetupDetector
from execution.risk import RiskGovernor
from backtest.paper_executor import PaperExecutor
from core.session_manager import SessionManager
from core.event_calendar import EventCalendar

log = structlog.get_logger()


class ReplayEngine:
    def __init__(self, config: dict):
        self.config = config
        self.market_state = MarketStateClassifier(config)
        self.setup_detector = SetupDetector(config)
        self.session_mgr = SessionManager(config)
        self.event_cal = EventCalendar(config)
        self.event_cal.load_from_json()
        self.paper_executor = PaperExecutor(config)

    async def run(self, candles_5m: list[Candle],
                  candles_1h: list[Candle] = None,
                  candles_4h: list[Candle] = None) -> BacktestResult:
        """Replay candles one-at-a-time through the pipeline.
        No look-ahead: at bar N, only candles 0..N are visible.
        """
        result = BacktestResult(
            setup_type="FBAD", instrument="BTCUSDT",
            period_start=candles_5m[0].timestamp if candles_5m else None,
            period_end=candles_5m[-1].timestamp if candles_5m else None,
            total_bars=len(candles_5m),
        )

        candles_1h = candles_1h or []
        candles_4h = candles_4h or []

        equity = self.config.get("karim", {}).get("allocated_capital", 500)
        peak_equity = equity
        max_dd = 0
        trades = []
        state = TradingState()
        state.data_feed_healthy = True
        state.exchange_connected = True
        state.last_reconcile_time = datetime.utcnow()

        for i in range(50, len(candles_5m)):
            bar_time = candles_5m[i].timestamp

            # No look-ahead: only use candles up to index i
            visible_5m = candles_5m[:i + 1]

            # HTF: only candles closed BEFORE current 5m bar
            visible_1h = [c for c in candles_1h if c.close_time < bar_time]
            visible_4h = [c for c in candles_4h if c.close_time < bar_time]

            candles_by_tf = {
                "5m": visible_5m[-300:],
                "1H": visible_1h[-168:] if visible_1h else [],
                "4H": visible_4h[-120:] if visible_4h else [],
            }

            # Session check
            allowed, session = self.session_mgr.is_trading_allowed(bar_time)
            if not allowed:
                continue

            # Event halt check
            halted, _ = self.event_cal.is_halted(bar_time)
            if halted:
                continue

            # Check open positions
            self.paper_executor.check_positions(candles_5m[i], trades)

            # Layer 1: Market state
            market_state_str, reasoning = self.market_state.classify(candles_by_tf)
            if market_state_str == "no_trade":
                continue

            # Layer 2: Setup detection
            signal = self.setup_detector.detect(market_state_str, candles_by_tf)
            if signal is None:
                continue

            result.total_signals += 1

            # Paper execution
            trade = self.paper_executor.execute(signal, candles_5m[i], equity)
            if trade:
                trades.append(trade)
                result.total_trades += 1

        # Compute metrics
        self._compute_metrics(result, trades, equity)
        result.trades = trades
        return result

    def _compute_metrics(self, result: BacktestResult, trades: list, starting_capital: float) -> None:
        """Compute all backtest metrics."""
        if not trades:
            return

        equity = starting_capital
        peak = equity
        max_dd = 0
        equity_curve = [(None, equity)]
        wins = []
        losses = []
        r_multiples = []
        consec_wins = 0
        consec_losses = 0
        max_cw = 0
        max_cl = 0
        durations = []

        for t in trades:
            pnl = t.get("pnl_usd", 0)
            equity += pnl
            peak = max(peak, equity)
            dd = (peak - equity) / peak * 100 if peak > 0 else 0
            max_dd = max(max_dd, dd)
            equity_curve.append((t.get("exit_time"), equity))

            r = t.get("r_multiple", 0)
            r_multiples.append(r)
            dur = t.get("duration_minutes", 0)
            if dur:
                durations.append(dur)

            if pnl > 0:
                wins.append(pnl)
                consec_wins += 1
                consec_losses = 0
                max_cw = max(max_cw, consec_wins)
            elif pnl < 0:
                losses.append(pnl)
                consec_losses += 1
                consec_wins = 0
                max_cl = max(max_cl, consec_losses)
            else:
                result.breakevens += 1

        result.wins = len(wins)
        result.losses = len(losses)
        result.winrate_pct = round(len(wins) / len(trades) * 100, 1) if trades else 0
        result.total_pnl_usd = round(equity - starting_capital, 2)
        result.total_pnl_pct = round(result.total_pnl_usd / starting_capital * 100, 2)
        result.avg_win_usd = round(sum(wins) / len(wins), 2) if wins else 0
        result.avg_loss_usd = round(sum(losses) / len(losses), 2) if losses else 0
        result.largest_win_usd = round(max(wins), 2) if wins else 0
        result.largest_loss_usd = round(min(losses), 2) if losses else 0

        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        result.profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else float('inf')

        result.avg_r_multiple = round(sum(r_multiples) / len(r_multiples), 3) if r_multiples else 0
        result.best_r = round(max(r_multiples), 3) if r_multiples else 0
        result.worst_r = round(min(r_multiples), 3) if r_multiples else 0
        result.max_consecutive_wins = max_cw
        result.max_consecutive_losses = max_cl
        result.max_drawdown_pct = round(max_dd, 2)
        result.max_drawdown_usd = round(peak - (equity - result.total_pnl_usd + max_dd / 100 * peak), 2) if peak > 0 else 0

        result.avg_trade_duration_minutes = round(sum(durations) / len(durations), 1) if durations else 0
        result.median_trade_duration_minutes = round(sorted(durations)[len(durations) // 2], 1) if durations else 0
        result.longest_trade_minutes = max(durations) if durations else 0
        result.equity_curve = equity_curve

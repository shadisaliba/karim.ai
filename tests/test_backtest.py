"""Tests for backtesting engine — no-lookahead, fill slippage, stop priority, metrics."""

from datetime import datetime, timedelta
from tests.conftest import make_candle, make_candles
from models.schemas import SetupSignal, BacktestResult
from backtest.paper_executor import PaperExecutor
from backtest.result_aggregator import compute_sharpe, compute_sortino, compute_calmar
from backtest.report import console_report, json_report


class TestPaperExecutor:
    def test_stop_priority_over_tp(self):
        """If both stop and TP within same candle, stop takes priority (worst case)."""
        pe = PaperExecutor({"karim": {"backtest_default_slippage_pct": 0, "risk_per_trade_pct": 0.5}})
        signal = SetupSignal(
            setup_type="FBAD", direction="short",
            entry_price=100, stop_price=102, tp1_price=97, tp2_price=95,
        )
        candle_entry = make_candle(100, 101, 99, 100)
        pe.execute(signal, candle_entry, 500)

        # This candle hits both stop (102) and TP (97)
        candle_both = make_candle(99, 103, 96, 98,
                                  timestamp=datetime(2026, 1, 15, 12, 5))
        trades = []
        pe.check_positions(candle_both, trades)
        assert len(trades) == 1
        assert trades[0]["exit_reason"] == "stop_and_tp_same_candle"
        assert trades[0]["pnl_usd"] < 0  # Stop = loss for short

    def test_slippage_applied(self):
        """Fill price should include slippage."""
        pe = PaperExecutor({"karim": {"backtest_default_slippage_pct": 1.0, "risk_per_trade_pct": 0.5}})
        signal = SetupSignal(
            setup_type="FBAD", direction="short",
            entry_price=100, stop_price=102, tp1_price=97,
        )
        candle = make_candle(100, 101, 99, 100)
        pe.execute(signal, candle, 500)
        # Short entry with 1% slippage = 100 * (1 - 0.01) = 99
        # The trade is stored internally
        assert len(pe._open_trades) == 1
        assert pe._open_trades[0]["entry_price"] == 99.0

    def test_tp_hit(self):
        """TP hit should close trade with positive P&L for short."""
        pe = PaperExecutor({"karim": {"backtest_default_slippage_pct": 0, "risk_per_trade_pct": 0.5}})
        signal = SetupSignal(
            setup_type="FBAD", direction="short",
            entry_price=100, stop_price=102, tp1_price=96,
        )
        candle_entry = make_candle(100, 101, 99, 100)
        pe.execute(signal, candle_entry, 500)

        candle_tp = make_candle(99, 100, 95, 96,
                                timestamp=datetime(2026, 1, 15, 12, 5))
        trades = []
        pe.check_positions(candle_tp, trades)
        assert len(trades) == 1
        assert trades[0]["pnl_usd"] > 0
        assert trades[0]["exit_reason"] == "tp1_hit"

    def test_stop_hit(self):
        """Stop hit should close trade with negative P&L for short."""
        pe = PaperExecutor({"karim": {"backtest_default_slippage_pct": 0, "risk_per_trade_pct": 0.5}})
        signal = SetupSignal(
            setup_type="FBAD", direction="short",
            entry_price=100, stop_price=102, tp1_price=96,
        )
        candle_entry = make_candle(100, 101, 99, 100)
        pe.execute(signal, candle_entry, 500)

        candle_stop = make_candle(101, 103, 100, 102,
                                  timestamp=datetime(2026, 1, 15, 12, 5))
        trades = []
        pe.check_positions(candle_stop, trades)
        assert len(trades) == 1
        assert trades[0]["pnl_usd"] < 0


class TestMetrics:
    def test_sharpe_positive(self):
        """Positive returns → positive Sharpe."""
        returns = [0.01, 0.02, -0.005, 0.015, 0.01, -0.003, 0.02]
        sharpe = compute_sharpe(returns)
        assert sharpe > 0

    def test_sharpe_negative(self):
        """Negative returns → negative Sharpe."""
        returns = [-0.01, -0.02, -0.005, -0.015]
        sharpe = compute_sharpe(returns)
        assert sharpe < 0

    def test_sharpe_single_return(self):
        """Single return → 0."""
        assert compute_sharpe([0.01]) == 0

    def test_sortino_no_downside(self):
        """All positive → inf."""
        returns = [0.01, 0.02, 0.03]
        sortino = compute_sortino(returns)
        assert sortino == float('inf')

    def test_calmar(self):
        """Standard Calmar calculation."""
        calmar = compute_calmar(20.0, 5.0, 180)
        assert calmar > 0


class TestReport:
    def test_console_report(self):
        """Console report should be formatted string."""
        result = BacktestResult(
            setup_type="FBAD", instrument="BTCUSDT", total_bars=1000,
            total_trades=30, wins=18, losses=12, winrate_pct=60.0,
            total_pnl_usd=45.0, profit_factor=1.5,
        )
        text = console_report(result)
        assert "FBAD" in text
        assert "60.0%" in text

    def test_json_report(self):
        """JSON report should be valid JSON."""
        import json
        result = BacktestResult(setup_type="FBAD", instrument="BTCUSDT")
        text = json_report(result)
        data = json.loads(text)
        assert data["setup_type"] == "FBAD"

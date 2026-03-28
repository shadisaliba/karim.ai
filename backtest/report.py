"""Console + JSON output for backtest results. Section 17."""

import json
from datetime import datetime

from models.schemas import BacktestResult


def console_report(result: BacktestResult) -> str:
    """Generate a formatted console report."""
    lines = [
        "=" * 60,
        f"BACKTEST REPORT — {result.setup_type} on {result.instrument}",
        "=" * 60,
        f"Period: {result.period_start} → {result.period_end}",
        f"Total bars: {result.total_bars}",
        "",
        "--- SIGNALS & TRADES ---",
        f"Signals detected: {result.total_signals}",
        f"Trades executed:  {result.total_trades}",
        f"Signals skipped:  {result.signals_skipped}",
        "",
        "--- RESULTS ---",
        f"Wins:     {result.wins}",
        f"Losses:   {result.losses}",
        f"BE:       {result.breakevens}",
        f"Winrate:  {result.winrate_pct:.1f}%",
        "",
        "--- P&L ---",
        f"Total P&L:     ${result.total_pnl_usd:.2f} ({result.total_pnl_pct:.2f}%)",
        f"Avg Win:       ${result.avg_win_usd:.2f}",
        f"Avg Loss:      ${result.avg_loss_usd:.2f}",
        f"Largest Win:   ${result.largest_win_usd:.2f}",
        f"Largest Loss:  ${result.largest_loss_usd:.2f}",
        f"Profit Factor: {result.profit_factor:.2f}",
        "",
        "--- RISK ---",
        f"Avg R:        {result.avg_r_multiple:.3f}",
        f"Best R:       {result.best_r:.3f}",
        f"Worst R:      {result.worst_r:.3f}",
        f"Max DD:       {result.max_drawdown_pct:.2f}%",
        f"Max Consec W: {result.max_consecutive_wins}",
        f"Max Consec L: {result.max_consecutive_losses}",
        "",
        "--- ADVANCED ---",
        f"Sharpe:  {result.sharpe_ratio:.3f}",
        f"Sortino: {result.sortino_ratio:.3f}",
        f"Calmar:  {result.calmar_ratio:.3f}",
        "",
        "--- DURATION ---",
        f"Avg Duration:    {result.avg_trade_duration_minutes:.1f} min",
        f"Median Duration: {result.median_trade_duration_minutes:.1f} min",
        f"Longest Trade:   {result.longest_trade_minutes:.1f} min",
        "=" * 60,
    ]
    return "\n".join(lines)


def json_report(result: BacktestResult) -> str:
    """Generate JSON report."""
    data = {
        "setup_type": result.setup_type,
        "instrument": result.instrument,
        "period_start": str(result.period_start),
        "period_end": str(result.period_end),
        "total_bars": result.total_bars,
        "total_signals": result.total_signals,
        "total_trades": result.total_trades,
        "wins": result.wins,
        "losses": result.losses,
        "winrate_pct": result.winrate_pct,
        "total_pnl_usd": result.total_pnl_usd,
        "total_pnl_pct": result.total_pnl_pct,
        "profit_factor": result.profit_factor,
        "avg_r_multiple": result.avg_r_multiple,
        "max_drawdown_pct": result.max_drawdown_pct,
        "sharpe_ratio": result.sharpe_ratio,
        "sortino_ratio": result.sortino_ratio,
    }
    return json.dumps(data, indent=2, default=str)

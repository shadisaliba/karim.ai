"""Compute ALL BacktestResult metrics. Section 17.5."""

import math
from models.schemas import BacktestResult


def compute_sharpe(returns: list[float], risk_free: float = 0.0) -> float:
    """Annualized Sharpe ratio."""
    if len(returns) < 2:
        return 0.0
    mean_r = sum(returns) / len(returns)
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1))
    if std_r == 0:
        return 0.0
    # Annualize: assume ~3 trades/day, 252 trading days
    annual_factor = math.sqrt(252 * 3)
    return round((mean_r - risk_free) / std_r * annual_factor, 3)


def compute_sortino(returns: list[float], risk_free: float = 0.0) -> float:
    """Sortino ratio — only downside deviation."""
    if len(returns) < 2:
        return 0.0
    mean_r = sum(returns) / len(returns)
    downside = [r for r in returns if r < risk_free]
    if not downside:
        return float('inf')
    downside_dev = math.sqrt(sum((r - risk_free) ** 2 for r in downside) / len(downside))
    if downside_dev == 0:
        return float('inf')
    annual_factor = math.sqrt(252 * 3)
    return round((mean_r - risk_free) / downside_dev * annual_factor, 3)


def compute_calmar(total_return_pct: float, max_dd_pct: float, period_days: int) -> float:
    """Calmar ratio: annualized return / max drawdown."""
    if max_dd_pct == 0 or period_days == 0:
        return 0.0
    annual_return = total_return_pct * (365 / period_days)
    return round(annual_return / max_dd_pct, 3)

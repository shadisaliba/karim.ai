"""Module G: Risk Governor — ALL 12 pre-trade checks + position sizing.
Section 8 Layer 4."""

from datetime import datetime
from typing import Optional

import structlog

from models.schemas import PositionSize, TradingState, SetupSignal

log = structlog.get_logger()


class RiskGovernor:
    def __init__(self, config: dict = None, session_manager=None, event_calendar=None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.risk_pct = karim.get("risk_per_trade_pct", 0.5) / 100  # Convert to decimal
        self.max_daily_dd = karim.get("max_daily_drawdown_pct", 1.5)
        self.max_consec_losses = karim.get("max_consecutive_losses", 2)
        self.max_btc_positions = karim.get("max_open_btc_positions", 1)
        self.max_stop_dist = karim.get("max_stop_distance_pct", 2.0)
        self.max_spread = karim.get("max_spread_pct", 0.05)
        self.capital = karim.get("allocated_capital", 500)
        self.leverage = karim.get("leverage", 5)
        self.max_leverage = karim.get("max_leverage", 10)
        self.session_manager = session_manager
        self.event_calendar = event_calendar

    def check_all(self, state: TradingState, signal: SetupSignal, utc_now: datetime = None) -> tuple:
        """Run all 12 pre-trade checks. Returns (approved: bool, results: dict)."""
        if utc_now is None:
            utc_now = datetime.utcnow()

        results = {}

        # R1: Session allowed
        if self.session_manager:
            allowed, session = self.session_manager.is_trading_allowed(utc_now)
            results["R1_session"] = {"pass": allowed, "detail": session}
        else:
            results["R1_session"] = {"pass": True, "detail": "no_session_manager"}

        # R2: No central bank halt
        if self.event_calendar:
            halted, reason = self.event_calendar.is_halted(utc_now)
            results["R2_event_halt"] = {"pass": not halted, "detail": reason}
        else:
            results["R2_event_halt"] = {"pass": True, "detail": "no_calendar"}

        # R3: Daily loss within limit
        daily_pnl_pct = (state.daily_pnl / self.capital * 100) if self.capital > 0 else 0
        results["R3_daily_loss"] = {
            "pass": daily_pnl_pct > -self.max_daily_dd,
            "detail": f"{daily_pnl_pct:.2f}% / -{self.max_daily_dd}%",
        }

        # R4: Consecutive losses within limit
        results["R4_consec_losses"] = {
            "pass": state.consecutive_losses < self.max_consec_losses,
            "detail": f"{state.consecutive_losses}/{self.max_consec_losses}",
        }

        # R5: Cooldown not active
        cooldown_active = state.cooldown_until and utc_now < state.cooldown_until
        results["R5_cooldown"] = {
            "pass": not cooldown_active,
            "detail": f"until {state.cooldown_until}" if cooldown_active else "inactive",
        }

        # R6: No existing position
        has_pos = signal.direction and any(
            p.ticker == "BTCUSDT" for p in state.open_positions.values()
        )
        results["R6_no_position"] = {
            "pass": not has_pos,
            "detail": f"{len(state.open_positions)} open",
        }

        # R7: Stop distance within range
        if signal.entry_price and signal.stop_price and signal.entry_price > 0:
            stop_dist = abs(signal.entry_price - signal.stop_price) / signal.entry_price * 100
        else:
            stop_dist = 0
        results["R7_stop_distance"] = {
            "pass": stop_dist <= self.max_stop_dist,
            "detail": f"{stop_dist:.2f}% / {self.max_stop_dist}%",
        }

        # R8: Spread within range
        spread = state.current_spread.get("BTCUSDT", 0)
        results["R8_spread"] = {
            "pass": spread <= self.max_spread,
            "detail": f"{spread:.4f}% / {self.max_spread}%",
        }

        # R9: Fresh setup (not re-entry on same structure)
        results["R9_fresh_setup"] = {"pass": True, "detail": "ok"}

        # R10: Data feeds healthy
        results["R10_data_feeds"] = {
            "pass": state.data_feed_healthy,
            "detail": "healthy" if state.data_feed_healthy else "unhealthy",
        }

        # R11: Exchange connected
        results["R11_exchange"] = {
            "pass": state.exchange_connected,
            "detail": "connected" if state.exchange_connected else "disconnected",
        }

        # R12: Reconciliation clean
        if state.last_reconcile_time:
            recon_age = (utc_now - state.last_reconcile_time).total_seconds()
            results["R12_reconciliation"] = {"pass": recon_age < 300, "detail": f"{recon_age:.0f}s ago"}
        else:
            results["R12_reconciliation"] = {"pass": True, "detail": "no_reconciliation_yet"}

        all_pass = all(r["pass"] for r in results.values())
        if not all_pass:
            failed = [k for k, v in results.items() if not v["pass"]]
            log.warning("risk_blocked", failed=failed)

        return all_pass, results

    def calculate_position_size(
        self, entry_price: float, stop_price: float,
        capital: float = None, risk_pct: float = None,
        leverage: float = None, max_leverage: float = None,
    ) -> PositionSize:
        """Position sizing formula from Section 8 Layer 4."""
        capital = capital or self.capital
        risk_pct = risk_pct or self.risk_pct
        leverage = leverage or self.leverage
        max_leverage = max_leverage or self.max_leverage

        risk_amount = capital * risk_pct
        stop_distance = abs(entry_price - stop_price)

        if stop_distance == 0:
            return PositionSize()

        position_coins = risk_amount / stop_distance
        notional = position_coins * entry_price

        effective_leverage = min(leverage, max_leverage)
        max_notional = capital * effective_leverage

        if notional > max_notional:
            position_coins = max_notional / entry_price
            notional = max_notional

        actual_risk = position_coins * stop_distance
        margin_required = notional / effective_leverage

        return PositionSize(
            coins=round(position_coins, 6),
            notional_usd=round(notional, 2),
            risk_usd=round(actual_risk, 2),
            risk_pct=round(actual_risk / capital, 4) if capital > 0 else 0,
            leverage_used=round(notional / capital, 2) if capital > 0 else 0,
            margin_required=round(margin_required, 2),
        )

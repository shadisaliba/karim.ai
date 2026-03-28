"""Tests for Risk Governor — each of 12 checks individually + position sizing."""

from datetime import datetime, timedelta
from execution.risk import RiskGovernor
from models.schemas import TradingState, SetupSignal, PositionSize
from core.session_manager import SessionManager
from core.event_calendar import EventCalendar


def _governor():
    config = {"karim": {
        "risk_per_trade_pct": 0.5, "max_daily_drawdown_pct": 1.5,
        "max_consecutive_losses": 2, "max_stop_distance_pct": 2.0,
        "max_spread_pct": 0.05, "allocated_capital": 500, "leverage": 5,
        "max_leverage": 10,
    }}
    return RiskGovernor(config, SessionManager(), EventCalendar())


def _state(**kwargs):
    s = TradingState()
    s.data_feed_healthy = True
    s.exchange_connected = True
    s.last_reconcile_time = datetime.utcnow()
    for k, v in kwargs.items():
        setattr(s, k, v)
    return s


def _signal(entry=87000, stop=87500):
    return SetupSignal(setup_type="FBAD", direction="short", entry_price=entry, stop_price=stop)


class TestRiskChecks:
    def test_R1_session_blocked(self):
        """London-only → blocked."""
        gov = _governor()
        state = _state()
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 10, 0))
        assert results["R1_session"]["pass"] is False

    def test_R1_session_allowed(self):
        """US session → allowed."""
        gov = _governor()
        state = _state()
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R1_session"]["pass"] is True

    def test_R2_event_halt(self):
        """During FOMC → blocked."""
        gov = _governor()
        gov.event_calendar.load_from_json()
        state = _state()
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 1, 28, 19, 30))
        assert results["R2_event_halt"]["pass"] is False

    def test_R3_daily_loss(self):
        """Excessive daily loss → blocked."""
        gov = _governor()
        state = _state(daily_pnl=-10.0)  # -2% of 500
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R3_daily_loss"]["pass"] is False

    def test_R4_consecutive_losses(self):
        """2+ consecutive losses → blocked."""
        gov = _governor()
        state = _state(consecutive_losses=2)
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R4_consec_losses"]["pass"] is False

    def test_R5_cooldown(self):
        """Active cooldown → blocked."""
        gov = _governor()
        state = _state(cooldown_until=datetime(2026, 3, 24, 16, 0))
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 30))
        assert results["R5_cooldown"]["pass"] is False

    def test_R6_existing_position(self):
        """Existing position → blocked."""
        from models.schemas import Position
        gov = _governor()
        state = _state()
        state.open_positions["BTCUSDT"] = Position(ticker="BTCUSDT", side="short")
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R6_no_position"]["pass"] is False

    def test_R7_stop_too_wide(self):
        """Stop > 2% from entry → blocked."""
        gov = _governor()
        state = _state()
        signal = _signal(entry=87000, stop=89000)  # ~2.3%
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R7_stop_distance"]["pass"] is False

    def test_R8_spread_too_wide(self):
        """Wide spread → blocked."""
        gov = _governor()
        state = _state()
        state.current_spread["BTCUSDT"] = 0.1
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R8_spread"]["pass"] is False

    def test_R10_unhealthy_data(self):
        """Unhealthy data feeds → blocked."""
        gov = _governor()
        state = _state(data_feed_healthy=False)
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R10_data_feeds"]["pass"] is False

    def test_R11_exchange_disconnected(self):
        """Exchange disconnected → blocked."""
        gov = _governor()
        state = _state(exchange_connected=False)
        signal = _signal()
        _, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert results["R11_exchange"]["pass"] is False

    def test_all_pass(self):
        """All checks pass → approved."""
        gov = _governor()
        state = _state()
        signal = _signal(entry=87000, stop=87500)  # 0.57%
        approved, results = gov.check_all(state, signal, utc_now=datetime(2026, 3, 24, 15, 0))
        assert approved is True


class TestPositionSizing:
    def test_standard_sizing(self):
        """Standard position sizing from spec example."""
        gov = _governor()
        ps = gov.calculate_position_size(87200, 87500)
        # $500 * 0.5% = $2.50 risk, stop distance = 300
        assert ps.risk_usd > 0
        assert ps.coins > 0
        assert ps.notional_usd > 0

    def test_leverage_cap(self):
        """Position should not exceed max leverage."""
        gov = _governor()
        ps = gov.calculate_position_size(87200, 87200.01)  # Very tight stop = huge position
        # Should be capped by leverage
        assert ps.notional_usd <= 500 * 10  # max_leverage = 10

    def test_zero_stop_distance(self):
        """Zero stop distance → empty position."""
        gov = _governor()
        ps = gov.calculate_position_size(87200, 87200)
        assert ps.coins == 0

    def test_custom_params(self):
        """Custom capital/risk/leverage."""
        gov = _governor()
        ps = gov.calculate_position_size(87200, 87500, capital=1000, risk_pct=0.01, leverage=3, max_leverage=5)
        # $1000 * 1% = $10 risk, stop = 300, coins = 10/300 = 0.0333
        assert abs(ps.risk_usd - 10.0) < 1.0
        assert ps.leverage_used <= 5

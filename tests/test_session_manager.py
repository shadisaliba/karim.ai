"""Test ALL 6 time windows plus boundaries — Section 6.1."""

from datetime import datetime
from core.session_manager import SessionManager


sm = SessionManager()


class TestSessionManager:
    def test_asia_early(self):
        """00:00-08:00 → Asia active, trading YES."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 3, 0))
        assert allowed is True
        assert session == "asia_session"

    def test_asia_london_overlap(self):
        """08:00-09:00 → Asia still active, trading YES."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 8, 30))
        assert allowed is True
        assert session == "asia_session"

    def test_london_only(self):
        """09:00-13:30 → London only, trading NO."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 10, 0))
        assert allowed is False
        assert session == "london_only_blocked"

    def test_us_london_overlap(self):
        """13:30-16:30 → US active, trading YES."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 14, 0))
        assert allowed is True
        assert session == "us_session"

    def test_us_only(self):
        """16:30-21:00 → US only, trading YES."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 18, 0))
        assert allowed is True
        assert session == "us_session"

    def test_dead_hours(self):
        """21:00-00:00 → Dead hours, trading NO."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 22, 0))
        assert allowed is False
        assert session == "dead_hours"

    # Boundary tests
    def test_asia_start_boundary(self):
        """Exactly 00:00 → Asia YES."""
        allowed, _ = sm.is_trading_allowed(datetime(2026, 3, 24, 0, 0))
        assert allowed is True

    def test_asia_end_boundary(self):
        """Exactly 09:00 → Asia over, London only."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 9, 0))
        assert allowed is False
        assert session == "london_only_blocked"

    def test_us_start_boundary(self):
        """Exactly 13:30 → US active."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 13, 30))
        assert allowed is True
        assert session == "us_session"

    def test_us_end_boundary(self):
        """Exactly 21:00 → Dead hours."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 21, 0))
        assert allowed is False
        assert session == "dead_hours"

    def test_london_start_boundary(self):
        """Exactly 08:00 → Asia still active (takes priority)."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 8, 0))
        assert allowed is True
        assert session == "asia_session"

    def test_london_end_13_29(self):
        """13:29 → London only, no US yet."""
        allowed, session = sm.is_trading_allowed(datetime(2026, 3, 24, 13, 29))
        assert allowed is False
        assert session == "london_only_blocked"

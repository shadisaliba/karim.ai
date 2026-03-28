"""Test halt windows, fiscal vs monetary, multiple events."""

from datetime import datetime, timedelta
from core.event_calendar import EventCalendar
from models.schemas import EconomicEvent


def _make_calendar(events=None):
    cal = EventCalendar()
    if events:
        cal.events = events
    return cal


class TestEventCalendar:
    def test_load_from_json(self):
        """Should load 32 events from calendar_2026.json."""
        cal = EventCalendar()
        count = cal.load_from_json()
        assert count == 32

    def test_halted_during_fomc(self):
        """During FOMC decision → halted."""
        cal = EventCalendar()
        cal.load_from_json()
        # FOMC Jan 28, 2026 at 19:00 UTC → halt starts 18:45, ends ~20:30
        halted, reason = cal.is_halted(datetime(2026, 1, 28, 19, 30))
        assert halted is True
        assert "FED" in reason

    def test_not_halted_outside_window(self):
        """Well outside any event window → not halted."""
        cal = EventCalendar()
        cal.load_from_json()
        halted, _ = cal.is_halted(datetime(2026, 2, 15, 12, 0))
        assert halted is False

    def test_halted_before_event(self):
        """15 min before event → halted."""
        event = EconomicEvent(
            institution="FED",
            event_type="monetary_policy",
            event_name="FOMC Test",
            scheduled_time=datetime(2026, 6, 17, 18, 0),
            duration_minutes=90,
            halt_start=datetime(2026, 6, 17, 17, 45),
            halt_end=datetime(2026, 6, 17, 20, 0),
        )
        cal = _make_calendar([event])
        halted, _ = cal.is_halted(datetime(2026, 6, 17, 17, 50))
        assert halted is True

    def test_halted_after_event(self):
        """Within 30 min after event ends → still halted."""
        event = EconomicEvent(
            institution="ECB",
            event_type="monetary_policy",
            event_name="ECB Rate Decision",
            scheduled_time=datetime(2026, 3, 19, 13, 15),
            duration_minutes=90,
            halt_start=datetime(2026, 3, 19, 13, 0),
            halt_end=datetime(2026, 3, 19, 15, 15),
        )
        cal = _make_calendar([event])
        # 5 min after event+duration ends, still within 30 min buffer
        halted, _ = cal.is_halted(datetime(2026, 3, 19, 15, 0))
        assert halted is True

    def test_fiscal_not_halted(self):
        """Fiscal/economic data events do NOT trigger halts."""
        event = EconomicEvent(
            institution="FED",
            event_type="fiscal_data",
            event_name="CPI Release",
            scheduled_time=datetime(2026, 4, 15, 12, 30),
            duration_minutes=30,
            halt_start=datetime(2026, 4, 15, 12, 15),
            halt_end=datetime(2026, 4, 15, 13, 30),
        )
        cal = _make_calendar([event])
        halted, _ = cal.is_halted(datetime(2026, 4, 15, 12, 35))
        assert halted is False

    def test_multiple_events_same_day(self):
        """Multiple events — should halt if within any window."""
        events = [
            EconomicEvent(
                institution="FED", event_type="monetary_policy", event_name="FOMC",
                scheduled_time=datetime(2026, 3, 18, 18, 0), duration_minutes=90,
                halt_start=datetime(2026, 3, 18, 17, 45), halt_end=datetime(2026, 3, 18, 20, 0),
            ),
            EconomicEvent(
                institution="ECB", event_type="monetary_policy", event_name="ECB",
                scheduled_time=datetime(2026, 3, 18, 13, 15), duration_minutes=90,
                halt_start=datetime(2026, 3, 18, 13, 0), halt_end=datetime(2026, 3, 18, 15, 15),
            ),
        ]
        cal = _make_calendar(events)
        # During ECB
        halted, reason = cal.is_halted(datetime(2026, 3, 18, 14, 0))
        assert halted is True
        assert "ECB" in reason
        # During FOMC
        halted, reason = cal.is_halted(datetime(2026, 3, 18, 19, 0))
        assert halted is True
        assert "FED" in reason
        # Between events
        halted, _ = cal.is_halted(datetime(2026, 3, 18, 16, 0))
        assert halted is False

    def test_get_next_event(self):
        """Returns the next upcoming monetary policy event."""
        cal = EventCalendar()
        cal.load_from_json()
        # From Jan 1 2026, next should be PBOC LPR Jan 20
        next_evt = cal.get_next_event(datetime(2026, 1, 1, 0, 0))
        assert next_evt is not None
        assert next_evt.institution == "PBOC"

    def test_pboc_lpr_loaded(self):
        """PBOC monthly LPR fixings should be loaded."""
        cal = EventCalendar()
        cal.load_from_json()
        pboc_events = [e for e in cal.events if e.institution == "PBOC"]
        assert len(pboc_events) >= 12  # At least 12 monthly LPRs

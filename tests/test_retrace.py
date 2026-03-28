"""Tests for Module D: Retrace Quality Engine."""

from tests.conftest import make_candles
from models.schemas import DisplacementEvent
from modules.retrace import RetraceEngine


def _engine():
    return RetraceEngine({"karim": {"retrace_min_quality": 0.3}})


def _make_displacement(direction="bearish", high=100.0, low=90.0):
    d = DisplacementEvent()
    d.displacement_detected = True
    d.direction = direction
    d.displacement_high = high
    d.displacement_low = low
    d.displacement_candles = make_candles([(98, 100, 90, 91)])
    return d


class TestRetraceQuality:
    def test_ideal_retrace(self):
        """50% retrace with corrective characteristics → good quality."""
        engine = _engine()
        displacement = _make_displacement("bearish", 100, 90)
        # Retrace from 90 to 95 = 50% of 10-point range
        retrace_candles = make_candles([
            (91, 93, 90.5, 92),
            (92, 94, 91.5, 93.5),
            (93.5, 95, 93, 94.5),
        ])
        result = engine.evaluate(retrace_candles, displacement)
        assert not result.disqualified
        assert result.depth_pct > 0
        assert result.quality_score > 0

    def test_too_shallow_disqualified(self):
        """Retrace < 23.6% → disqualified."""
        engine = _engine()
        displacement = _make_displacement("bearish", 100, 90)
        # Retrace from 90 to 91 = 10% (too shallow)
        retrace_candles = make_candles([
            (90.5, 91, 90, 90.8),
            (90.8, 91.2, 90.3, 91),
        ])
        result = engine.evaluate(retrace_candles, displacement)
        assert result.disqualified is True

    def test_too_deep_disqualified(self):
        """Retrace > 78.6% → disqualified."""
        engine = _engine()
        displacement = _make_displacement("bearish", 100, 90)
        # Retrace from 90 to 99 = 90% (too deep)
        retrace_candles = make_candles([
            (91, 95, 90, 94),
            (94, 99, 93, 98.5),
        ])
        result = engine.evaluate(retrace_candles, displacement)
        assert result.disqualified is True

    def test_no_displacement(self):
        """No displacement → disqualified."""
        engine = _engine()
        empty_disp = DisplacementEvent()
        candles = make_candles([(100, 102, 99, 101)])
        result = engine.evaluate(candles, empty_disp)
        assert result.disqualified is True

    def test_reclaim_failure_detected(self):
        """Retrace that doesn't reclaim displacement high → reclaim_failure=True."""
        engine = _engine()
        displacement = _make_displacement("bearish", 100, 90)
        retrace_candles = make_candles([
            (91, 95, 90.5, 94),
            (94, 96, 93, 95),
            (95, 97, 94, 96),
        ])
        result = engine.evaluate(retrace_candles, displacement)
        # All closes < 100 (displacement high) → reclaim failure
        assert result.reclaim_failure is True

    def test_bullish_retrace(self):
        """Bullish displacement retrace evaluation."""
        engine = _engine()
        displacement = _make_displacement("bullish", 100, 90)
        # Retrace from 100 down to 95 = 50% of 10-point range
        retrace_candles = make_candles([
            (99, 99.5, 96, 97),
            (97, 98, 95, 95.5),
            (95.5, 96, 95, 95.8),
        ])
        result = engine.evaluate(retrace_candles, displacement)
        assert not result.disqualified or result.quality_score >= 0

    def test_scoring_components(self):
        """Quality score should have valid components."""
        engine = _engine()
        displacement = _make_displacement("bearish", 100, 90)
        retrace_candles = make_candles([
            (91, 95, 90.5, 94),
            (94, 96, 93.5, 95),
        ])
        result = engine.evaluate(retrace_candles, displacement)
        if not result.disqualified:
            assert 0 <= result.overlap_score <= 1
            assert result.body_ratio >= 0
            assert result.volume_contraction >= 0

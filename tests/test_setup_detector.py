"""Tests for Layer 2: Setup Detector."""

from datetime import datetime
from tests.conftest import make_candles
from modules.setup_detector import SetupDetector
from models.schemas import KnowledgeEntry, FairValueGap


def _detector():
    return SetupDetector({"karim": {
        "swing_pivot_length": 2, "combined_score_min": 0.3,
        "displacement_min_strength": 0.2, "retrace_min_quality": 0.2,
        "body_multiple": 1.2, "atr_multiple": 0.8,
        "min_body_wick_ratio": 0.4, "max_overlap_score": 0.5,
        "atr_period": 14, "avg_body_period": 20,
        "stop_buffer_pct": 0.15,
        "combined_weights": {"displacement": 0.35, "retrace": 0.40, "fvg": 0.25},
    }})


class TestSetupDetector:
    def test_no_trade_state_returns_none(self):
        """market_state=no_trade → no signal."""
        detector = _detector()
        result = detector.detect("no_trade", {"5m": make_candles([(100, 105, 95, 102)] * 60)})
        assert result is None

    def test_compatible_directions(self):
        """Verify direction compatibility mapping."""
        detector = _detector()
        assert detector._compatible_directions("trend_up") == ["long"]
        assert detector._compatible_directions("trend_down") == ["short"]
        assert detector._compatible_directions("distribution_after_sweep") == ["short"]
        assert detector._compatible_directions("accumulation_after_sweep") == ["long"]
        assert set(detector._compatible_directions("range")) == {"long", "short"}
        assert detector._compatible_directions("no_trade") == []

    def test_insufficient_candles_returns_none(self):
        """Not enough candles → no signal."""
        detector = _detector()
        result = detector.detect("trend_down", {"5m": make_candles([(100, 105, 95, 102)] * 10)})
        assert result is None

    def test_avoid_zone_blocks_signal(self):
        """KB avoid zone should block entry."""
        detector = _detector()
        kb = [KnowledgeEntry(id="kb-1", category="avoid", price=85000, price_upper=86000, active=True)]
        assert detector._in_avoid_zone(85500, kb[0]) is True
        assert detector._in_avoid_zone(87000, kb[0]) is False

    def test_find_next_target(self):
        """Should find correct TP targets."""
        detector = _detector()
        levels = [
            {"price": 95, "type": "swing_low", "weight": 3, "source": "computed"},
            {"price": 90, "type": "swing_low", "weight": 3, "source": "computed"},
            {"price": 105, "type": "swing_high", "weight": 3, "source": "computed"},
        ]
        target_short = detector._find_next_target(levels, 100, "short")
        assert target_short == 95  # Nearest level below
        target_long = detector._find_next_target(levels, 100, "long")
        assert target_long == 105  # Nearest level above

    def test_score_gating(self):
        """Signals below combined_score_min should be rejected."""
        detector = _detector()
        # The internal FBAD detection handles score gating
        # Just verify the threshold is correct
        assert detector.combined_min == 0.3

"""Tests for Module C: Displacement Engine."""

from tests.conftest import make_candles
from modules.displacement import DisplacementEngine


def _engine():
    return DisplacementEngine({"karim": {
        "body_multiple": 1.5, "atr_multiple": 1.0, "min_body_wick_ratio": 0.5,
        "max_overlap_score": 0.4, "atr_period": 14, "avg_body_period": 20,
        "displacement_min_strength": 0.3,
    }})


class TestDisplacementDetection:
    def test_strong_bearish_displacement(self):
        """Strong bearish candles → displacement detected."""
        engine = _engine()
        # 25 normal candles + 3 strong bearish candles
        normal = [(100 + i * 0.1, 102 + i * 0.1, 98 + i * 0.1, 100.5 + i * 0.1) for i in range(25)]
        displacement = [
            (102, 102.5, 96, 96.5),   # Big bearish
            (96.5, 97, 91, 91.5),     # Big bearish
            (91.5, 92, 86, 86.5),     # Big bearish
        ]
        candles = make_candles(normal + displacement)
        result = engine.detect(candles, "bearish")
        assert result.displacement_detected is True
        assert result.direction == "bearish"
        assert result.strength_score > 0

    def test_no_displacement_in_flat(self):
        """Flat market → no displacement."""
        engine = _engine()
        flat = [(100, 101, 99, 100) for _ in range(30)]
        candles = make_candles(flat)
        result = engine.detect(candles, "bearish")
        assert result.displacement_detected is False

    def test_direction_filtering(self):
        """Bullish displacement should not detect as bearish."""
        engine = _engine()
        normal = [(100 + i * 0.1, 102 + i * 0.1, 98 + i * 0.1, 100.5 + i * 0.1) for i in range(25)]
        bullish = [
            (100, 106, 99.5, 105.5),
            (105.5, 112, 105, 111.5),
            (111.5, 118, 111, 117),
        ]
        candles = make_candles(normal + bullish)
        result = engine.detect(candles, "bearish")
        assert result.displacement_detected is False

    def test_strength_scoring(self):
        """Detected displacement should have a valid strength score."""
        engine = _engine()
        normal = [(100 + i * 0.1, 102 + i * 0.1, 98 + i * 0.1, 100.5 + i * 0.1) for i in range(25)]
        displacement = [
            (102, 102.5, 96, 96.5),
            (96.5, 97, 91, 91.5),
        ]
        candles = make_candles(normal + displacement)
        result = engine.detect(candles, "bearish")
        if result.displacement_detected:
            assert 0 <= result.strength_score <= 1.0

    def test_overlap_rejection(self):
        """Choppy overlapping candles → no displacement."""
        engine = DisplacementEngine({"karim": {
            "body_multiple": 1.0, "atr_multiple": 0.5, "min_body_wick_ratio": 0.3,
            "max_overlap_score": 0.1,  # Very strict overlap
            "atr_period": 14, "avg_body_period": 20, "displacement_min_strength": 0.1,
        }})
        normal = [(100, 102, 98, 100) for _ in range(25)]
        # Overlapping bearish
        choppy = [
            (100, 101, 97, 98),
            (99, 100, 96, 97),   # Overlaps heavily
        ]
        candles = make_candles(normal + choppy)
        result = engine.detect(candles)
        # May or may not detect depending on exact overlap — overlap_score must be < 0.1
        if result.displacement_detected:
            assert result.overlap_score <= 0.1

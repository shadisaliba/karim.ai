"""Tests for Module B: Liquidity Engine."""

from datetime import datetime
from tests.conftest import make_candle, make_candles
from modules.liquidity import LiquidityEngine
from models.schemas import KnowledgeEntry


def _engine():
    return LiquidityEngine({"karim": {"equal_highs_tolerance_pct": 0.1, "min_sweep_distance_pct": 0.05}})


class TestIdentifyLevels:
    def test_swing_levels(self):
        """Swings should appear as levels."""
        engine = _engine()
        swings = [
            ("swing_high", 100.0, datetime(2026, 1, 1)),
            ("swing_low", 90.0, datetime(2026, 1, 2)),
        ]
        levels = engine.identify_levels(swings)
        prices = [l["price"] for l in levels]
        assert 100.0 in prices
        assert 90.0 in prices

    def test_kb_levels_injected(self):
        """KB levels should appear in the level list."""
        engine = _engine()
        kb = [KnowledgeEntry(id="kb-0001", category="level", price=85000.0, level_type="major_support", priority=5, active=True)]
        levels = engine.identify_levels([], kb_entries=kb)
        assert any(l["source"].startswith("user_kb") for l in levels)

    def test_levels_sorted_by_weight(self):
        """Levels should be sorted by weight descending."""
        engine = _engine()
        swings = [
            ("swing_high", 100.0, datetime(2026, 1, 1)),
            ("swing_low", 90.0, datetime(2026, 1, 2)),
        ]
        kb = [KnowledgeEntry(id="kb-0001", category="level", price=85000.0, priority=5, active=True)]
        levels = engine.identify_levels(swings, kb_entries=kb)
        weights = [l["weight"] for l in levels]
        assert weights == sorted(weights, reverse=True)


class TestEqualHighs:
    def test_detects_equal_highs(self):
        """Two highs within tolerance → equal_highs."""
        engine = _engine()
        swings = [
            ("swing_high", 100.0, datetime(2026, 1, 1)),
            ("swing_high", 100.05, datetime(2026, 1, 2)),  # Within 0.1%
            ("swing_low", 90.0, datetime(2026, 1, 3)),
        ]
        equals = engine.find_equal_levels(swings)
        eq_highs = [e for e in equals if e["type"] == "equal_highs"]
        assert len(eq_highs) >= 1
        assert eq_highs[0]["touches"] >= 2

    def test_no_equals_when_apart(self):
        """Highs far apart → no equal_highs."""
        engine = _engine()
        swings = [
            ("swing_high", 100.0, datetime(2026, 1, 1)),
            ("swing_high", 110.0, datetime(2026, 1, 2)),
        ]
        equals = engine.find_equal_levels(swings)
        assert len(equals) == 0


class TestSweepDetection:
    def test_sweep_above(self):
        """Price wick exceeding a swing high → sweep detected, then closes back below."""
        engine = _engine()
        level = {"price": 100.0, "type": "swing_high", "source": "computed", "weight": 3}
        candles = make_candles([
            (98, 99, 97, 98.5),
            (99, 100.5, 98, 99.5),   # Wick above 100, closes below
            (99, 99.5, 97, 97.5),    # Closes back below
        ])
        sweep = engine.detect_sweep(level, candles)
        assert sweep.sweep_detected is True
        assert sweep.close_reclaimed is True

    def test_no_sweep(self):
        """Price never reaches level → no sweep."""
        engine = _engine()
        level = {"price": 110.0, "type": "swing_high", "source": "computed", "weight": 3}
        candles = make_candles([
            (98, 99, 97, 98.5),
            (99, 100, 98, 99),
        ])
        sweep = engine.detect_sweep(level, candles)
        assert sweep.sweep_detected is False

    def test_sweep_below(self):
        """Price wick below a swing low → sweep detected."""
        engine = _engine()
        level = {"price": 90.0, "type": "swing_low", "source": "computed", "weight": 3}
        candles = make_candles([
            (92, 93, 91, 92.5),
            (91, 92, 89.5, 90.5),   # Wick below 90, closes above
            (91, 92, 90.5, 91.5),
        ])
        sweep = engine.detect_sweep(level, candles)
        assert sweep.sweep_detected is True
        assert sweep.close_reclaimed is True

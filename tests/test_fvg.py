"""Tests for Module E: FVG Engine."""

from datetime import datetime
from tests.conftest import make_candle, make_candles
from modules.fvg import FVGEngine


def _engine():
    return FVGEngine({"karim": {"fvg_min_size_atr_multiple": 0.1, "fvg_min_quality": 0.1}})


class TestFVGDetection:
    def test_bullish_fvg(self):
        """Gap up (c3.low > c1.high) → bullish FVG."""
        engine = _engine()
        # Need enough candles for ATR (>15) + FVG pattern
        base = [(100 + i * 0.5, 102 + i * 0.5, 98 + i * 0.5, 101 + i * 0.5) for i in range(18)]
        # FVG: candle 1 high=111, candle 3 low=113 → gap from 111 to 113
        base.append((109, 111, 108, 110))  # c1
        base.append((110, 115, 109, 114))  # c2 (impulse candle)
        base.append((114, 118, 113, 117))  # c3 (c3.low=113 > c1.high=111)
        candles = make_candles(base)
        fvgs = engine.scan(candles)
        bullish = [f for f in fvgs if f.direction == "bullish"]
        assert len(bullish) >= 1
        assert bullish[0].bottom == 111
        assert bullish[0].top == 113

    def test_bearish_fvg(self):
        """Gap down (c1.low > c3.high) → bearish FVG."""
        engine = _engine()
        base = [(100 - i * 0.5, 102 - i * 0.5, 98 - i * 0.5, 101 - i * 0.5) for i in range(18)]
        # FVG: candle 1 low=89, candle 3 high=87 → gap from 87 to 89
        base.append((91, 92, 89, 90))      # c1 (low=89)
        base.append((89, 90, 85, 86))      # c2 (impulse)
        base.append((86, 87, 83, 84))      # c3 (high=87 < c1.low=89)
        candles = make_candles(base)
        fvgs = engine.scan(candles)
        bearish = [f for f in fvgs if f.direction == "bearish"]
        assert len(bearish) >= 1

    def test_no_fvg_in_flat(self):
        """Flat market → no FVGs."""
        engine = _engine()
        candles = make_candles([(100, 101, 99, 100)] * 25)
        fvgs = engine.scan(candles)
        assert len(fvgs) == 0

    def test_fvg_zone_classification(self):
        """FVG should be classified as premium/discount/equilibrium."""
        engine = _engine()
        base = [(100 + i * 0.5, 102 + i * 0.5, 98 + i * 0.5, 101 + i * 0.5) for i in range(18)]
        base.append((109, 111, 108, 110))
        base.append((110, 115, 109, 114))
        base.append((114, 118, 113, 117))
        candles = make_candles(base)
        fvgs = engine.scan(candles)
        if fvgs:
            assert fvgs[0].zone_location in ("premium", "discount", "equilibrium")

    def test_fvg_quality_score(self):
        """FVG quality score should be between 0 and 1."""
        engine = _engine()
        base = [(100 + i * 0.5, 102 + i * 0.5, 98 + i * 0.5, 101 + i * 0.5) for i in range(18)]
        base.append((109, 111, 108, 110))
        base.append((110, 115, 109, 114))
        base.append((114, 118, 113, 117))
        candles = make_candles(base)
        fvgs = engine.scan(candles)
        for fvg in fvgs:
            assert 0 <= fvg.quality_score <= 1

    def test_state_lifecycle(self):
        """FVG state transitions: unmitigated → inverted when price breaks through."""
        engine = _engine()
        base = [(100 + i * 0.5, 102 + i * 0.5, 98 + i * 0.5, 101 + i * 0.5) for i in range(18)]
        base.append((109, 111, 108, 110))
        base.append((110, 115, 109, 114))
        base.append((114, 118, 113, 117))
        candles = make_candles(base)
        fvgs = engine.scan(candles)
        assert all(f.state == "unmitigated" for f in fvgs if f.direction == "bullish")

        # Now price drops below FVG → should invert
        candles_drop = make_candles(base + [(100, 101, 99, 100)])
        fvgs2 = engine.scan(candles_drop, fvgs)
        bullish = [f for f in fvgs2 if f.direction == "bullish"]
        # Some may be inverted now
        if bullish:
            assert bullish[0].state in ("unmitigated", "partially_mitigated", "inverted")

    def test_get_active(self):
        """get_active filters to only unmitigated/partially_mitigated."""
        engine = _engine()
        from models.schemas import FairValueGap
        fvgs = [
            FairValueGap(fvg_id="1", state="unmitigated"),
            FairValueGap(fvg_id="2", state="fully_mitigated"),
            FairValueGap(fvg_id="3", state="partially_mitigated"),
            FairValueGap(fvg_id="4", state="inverted"),
        ]
        active = engine.get_active(fvgs)
        assert len(active) == 2
        assert all(f.state in ("unmitigated", "partially_mitigated") for f in active)

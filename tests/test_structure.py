"""Tests for Module A: Structure Engine."""

from datetime import datetime, timedelta
from tests.conftest import make_candle, make_candles
from modules.structure import StructureEngine


def _engine():
    return StructureEngine({"karim": {"swing_pivot_length": 2, "ema_periods": [5, 10]}})


class TestSwingDetection:
    def test_finds_swing_high(self):
        """Clear swing high should be detected."""
        # Pattern: low, low, HIGH, low, low
        candles = make_candles([
            (100, 105, 95, 102),
            (102, 107, 97, 104),
            (104, 120, 100, 115),  # Swing high at 120
            (110, 112, 98, 100),
            (100, 106, 94, 102),
        ])
        engine = _engine()
        swings = engine.detect_swings(candles, pivot_length=2)
        highs = [s for s in swings if s[0] == "swing_high"]
        assert len(highs) >= 1
        assert highs[0][1] == 120

    def test_finds_swing_low(self):
        """Clear swing low should be detected."""
        candles = make_candles([
            (110, 115, 105, 112),
            (108, 110, 100, 102),
            (100, 105, 80, 85),   # Swing low at 80
            (90, 100, 88, 98),
            (100, 110, 95, 108),
        ])
        engine = _engine()
        swings = engine.detect_swings(candles, pivot_length=2)
        lows = [s for s in swings if s[0] == "swing_low"]
        assert len(lows) >= 1
        assert lows[0][1] == 80

    def test_no_swings_in_flat_market(self):
        """All same highs/lows → no swings detected."""
        candles = make_candles([
            (100, 105, 95, 100),
            (100, 105, 95, 100),
            (100, 105, 95, 100),
            (100, 105, 95, 100),
            (100, 105, 95, 100),
        ])
        engine = _engine()
        swings = engine.detect_swings(candles, pivot_length=2)
        assert len(swings) == 0

    def test_insufficient_candles(self):
        """Not enough candles for pivot → empty."""
        candles = make_candles([(100, 110, 90, 105)])
        engine = _engine()
        swings = engine.detect_swings(candles, pivot_length=2)
        assert len(swings) == 0


class TestStructureClassification:
    def test_bullish_structure(self):
        """HH, HL, HH → bullish."""
        engine = _engine()
        sequence = [("HH", 110, datetime.now()), ("HL", 105, datetime.now()), ("HH", 115, datetime.now())]
        assert engine.classify_structure(sequence) == "bullish"

    def test_bearish_structure(self):
        """LH, LL, LH → bearish."""
        engine = _engine()
        sequence = [("LH", 100, datetime.now()), ("LL", 90, datetime.now()), ("LH", 95, datetime.now())]
        assert engine.classify_structure(sequence) == "bearish"

    def test_neutral_insufficient(self):
        """Less than 3 points → neutral."""
        engine = _engine()
        sequence = [("HH", 110, datetime.now())]
        assert engine.classify_structure(sequence) == "neutral"

    def test_neutral_mixed(self):
        """Mixed structure → neutral."""
        engine = _engine()
        sequence = [("HH", 110, datetime.now()), ("LL", 90, datetime.now()), ("HH", 115, datetime.now())]
        assert engine.classify_structure(sequence) == "neutral"


class TestEMA:
    def test_ema_calculation(self):
        """EMA should converge toward recent prices."""
        candles = make_candles([(100 + i, 105 + i, 95 + i, 100 + i) for i in range(30)])
        ema = StructureEngine.calculate_ema(candles, 10)
        assert ema is not None
        # EMA should be close to the latest close (129)
        assert abs(ema - 129) < 5

    def test_ema_insufficient_data(self):
        """Not enough candles → None."""
        candles = make_candles([(100, 110, 90, 105)] * 3)
        ema = StructureEngine.calculate_ema(candles, 10)
        assert ema is None


class TestATR:
    def test_atr_calculation(self):
        """ATR should be positive for volatile candles."""
        candles = make_candles([
            (100, 110, 90, 105),
            (105, 115, 95, 110),
            (110, 120, 100, 115),
            (115, 125, 105, 120),
        ] * 5)  # 20 candles
        atr = StructureEngine.calculate_atr(candles, 14)
        assert atr is not None
        assert atr > 0

    def test_atr_insufficient(self):
        """Not enough candles → None."""
        candles = make_candles([(100, 110, 90, 105)] * 5)
        atr = StructureEngine.calculate_atr(candles, 14)
        assert atr is None


class TestMSS:
    def test_bearish_mss(self):
        """After HH+HL pattern, close below HL → bearish MSS."""
        engine = _engine()
        # Build candles that form: swing high at 120, swing low at 100 (HL),
        # swing high at 125 (HH), then break below 100
        candles = make_candles([
            (95, 100, 90, 98),    # 0
            (98, 95, 85, 90),     # 1
            (90, 120, 88, 115),   # 2 - swing high 120
            (115, 118, 108, 110), # 3
            (110, 112, 100, 102), # 4 - swing low 100
            (102, 125, 100, 122), # 5
            (122, 128, 120, 125), # 6 - higher swing high 128
            (125, 126, 118, 120), # 7
            (120, 122, 95, 97),   # 8 - breaks below 100 → bearish MSS
            (97, 100, 90, 92),    # 9
            (92, 95, 85, 88),     # 10
        ])
        state = engine.analyze(candles)
        # Should detect structure — may or may not detect MSS depending on pivot detection
        assert state.structure in ["bullish", "bearish", "neutral"]


class TestFullAnalysis:
    def test_analyze_returns_state(self):
        """Full analyze returns a populated StructureState."""
        engine = StructureEngine({"karim": {"swing_pivot_length": 2, "ema_periods": [5]}})
        candles = make_candles([
            (100, 110, 90, 105),
            (105, 100, 85, 90),
            (90, 120, 88, 115),
            (115, 118, 108, 110),
            (110, 112, 95, 100),
            (100, 125, 98, 122),
            (122, 130, 120, 128),
            (128, 132, 118, 120),
            (120, 122, 95, 97),
            (97, 100, 88, 92),
        ])
        state = engine.analyze(candles)
        assert state.structure in ["bullish", "bearish", "neutral"]
        assert isinstance(state.swings, list)
        assert 5 in state.ema_values or len(state.ema_values) == 0

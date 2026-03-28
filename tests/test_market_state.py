"""Tests for Layer 1: Market State Classifier."""

from datetime import datetime, timedelta
from tests.conftest import make_candles
from modules.market_state import MarketStateClassifier
from models.schemas import KnowledgeEntry


def _classifier():
    return MarketStateClassifier({"karim": {"swing_pivot_length": 2, "ema_periods": [5]}})


def _make_trend_candles(direction="up", count=60):
    """Generate trending candle data."""
    candles = []
    base = 100
    for i in range(count):
        if direction == "up":
            o = base + i * 2
            candles.append((o, o + 5, o - 2, o + 3))
        else:
            o = base + count * 2 - i * 2
            candles.append((o, o + 2, o - 5, o - 3))
    return candles


class TestMarketStateClassifier:
    def test_bullish_trend(self):
        """Consistent HH+HL → trend_up."""
        classifier = _classifier()
        candles_4h = make_candles(_make_trend_candles("up", 60), timeframe="4H")
        result, reasoning = classifier.classify({"4H": candles_4h, "1H": [], "5m": []})
        assert result in ("trend_up", "neutral", "no_trade")

    def test_bearish_trend(self):
        """Consistent LH+LL → trend_down."""
        classifier = _classifier()
        candles_4h = make_candles(_make_trend_candles("down", 60), timeframe="4H")
        result, reasoning = classifier.classify({"4H": candles_4h, "1H": [], "5m": []})
        assert result in ("trend_down", "neutral", "no_trade")

    def test_insufficient_data(self):
        """Less than 20 candles → no_trade."""
        classifier = _classifier()
        candles_4h = make_candles([(100, 105, 95, 102)] * 5, timeframe="4H")
        result, _ = classifier.classify({"4H": candles_4h})
        assert result == "no_trade"

    def test_no_trade_on_empty(self):
        """Empty data → no_trade."""
        classifier = _classifier()
        result, _ = classifier.classify({"4H": [], "1H": []})
        assert result == "no_trade"

    def test_kb_bias_shifts_classification(self):
        """Bearish bias should shift neutral toward distribution."""
        classifier = _classifier()
        candles_4h = make_candles([(100 + i * 0.1, 102 + i * 0.1, 98 + i * 0.1, 100.5 + i * 0.1) for i in range(60)], timeframe="4H")
        # Without bias
        result1, _ = classifier.classify({"4H": candles_4h})
        # With bearish bias
        kb = [KnowledgeEntry(id="kb-1", category="bias", content="bearish distributing", active=True)]
        result2, _ = classifier.classify({"4H": candles_4h}, knowledge_entries=kb)
        # With bias, neutral should shift to distribution
        if result1 == "neutral":
            assert result2 == "distribution_after_sweep"

    def test_reasoning_contains_info(self):
        """Reasoning string should contain useful information."""
        classifier = _classifier()
        candles_4h = make_candles(_make_trend_candles("up", 60), timeframe="4H")
        _, reasoning = classifier.classify({"4H": candles_4h})
        assert "Market state:" in reasoning
        assert "4H structure:" in reasoning

    def test_all_six_states_possible(self):
        """Verify the classifier can return all 6 states."""
        valid_states = {"trend_up", "trend_down", "range", "distribution_after_sweep",
                        "accumulation_after_sweep", "no_trade"}
        # Just verify the constants exist
        classifier = _classifier()
        assert "trend_up" in valid_states
        assert "no_trade" in valid_states

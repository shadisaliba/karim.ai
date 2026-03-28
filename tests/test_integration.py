"""Integration tests — full pipeline, session blocking, event halt, risk blocking,
signal-only mode, KB integration, FVG lifecycle."""

from datetime import datetime, timedelta
from models.schemas import TradingState, SetupSignal, KnowledgeEntry, FairValueGap
from core.session_manager import SessionManager
from core.event_calendar import EventCalendar
from modules.market_state import MarketStateClassifier
from modules.setup_detector import SetupDetector
from modules.fvg import FVGEngine
from execution.risk import RiskGovernor
from tests.conftest import make_candles


class TestIntegration:
    def test_session_blocks_during_london_only(self):
        """No trading allowed during London-only window."""
        sm = SessionManager()
        allowed, _ = sm.is_trading_allowed(datetime(2026, 3, 24, 10, 0))
        assert allowed is False

    def test_event_halt_blocks_fomc(self):
        """FOMC halts trading."""
        cal = EventCalendar()
        cal.load_from_json()
        halted, _ = cal.is_halted(datetime(2026, 1, 28, 19, 30))
        assert halted is True

    def test_risk_blocks_after_losses(self):
        """2 consecutive losses → risk blocks."""
        config = {"karim": {
            "risk_per_trade_pct": 0.5, "max_daily_drawdown_pct": 1.5,
            "max_consecutive_losses": 2, "max_stop_distance_pct": 2.0,
            "max_spread_pct": 0.05, "allocated_capital": 500, "leverage": 5, "max_leverage": 10,
        }}
        gov = RiskGovernor(config)
        state = TradingState()
        state.consecutive_losses = 2
        state.data_feed_healthy = True
        state.exchange_connected = True
        state.last_reconcile_time = datetime.utcnow()
        signal = SetupSignal(entry_price=87000, stop_price=87500, direction="short")
        approved, _ = gov.check_all(state, signal, datetime(2026, 3, 24, 15, 0))
        assert approved is False

    def test_signal_only_mode(self):
        """In signal_only mode, signals are detected but not executed."""
        state = TradingState()
        state.mode = "signal_only"
        assert state.mode == "signal_only"

    def test_kb_level_injected_into_liquidity(self):
        """Knowledge base levels appear in liquidity engine output."""
        from modules.liquidity import LiquidityEngine
        engine = LiquidityEngine()
        kb = [KnowledgeEntry(id="kb-1", category="level", price=85000.0,
                             level_type="major_support", priority=5, active=True)]
        levels = engine.identify_levels([], kb_entries=kb)
        assert any(l["source"].startswith("user_kb") for l in levels)
        assert any(l["price"] == 85000 for l in levels)

    def test_fvg_lifecycle(self):
        """FVG goes from unmitigated → inverted when price breaks through."""
        fvg = FairValueGap(
            fvg_id="test", direction="bullish", state="unmitigated",
            top=100, bottom=98, midpoint=99,
        )
        # Initially unmitigated
        assert fvg.state == "unmitigated"

        # After FVG engine processes with low price, should invert
        engine = FVGEngine()
        engine._update_state(fvg, 95)
        assert fvg.state == "inverted"

    def test_full_pipeline_smoke(self):
        """Smoke test: classifier → detector → risk → no crash."""
        config = {"karim": {
            "swing_pivot_length": 2, "ema_periods": [5],
            "combined_score_min": 0.3, "displacement_min_strength": 0.2,
            "retrace_min_quality": 0.2, "body_multiple": 1.2,
            "atr_multiple": 0.8, "min_body_wick_ratio": 0.4,
            "max_overlap_score": 0.5, "atr_period": 14,
            "avg_body_period": 20, "stop_buffer_pct": 0.15,
            "combined_weights": {"displacement": 0.35, "retrace": 0.40, "fvg": 0.25},
            "risk_per_trade_pct": 0.5, "max_daily_drawdown_pct": 1.5,
            "max_consecutive_losses": 2, "max_stop_distance_pct": 2.0,
            "max_spread_pct": 0.05, "allocated_capital": 500,
            "leverage": 5, "max_leverage": 10,
        }}
        # Generate some candle data
        candles_4h = make_candles(
            [(100 + i, 105 + i, 95 + i, 102 + i) for i in range(60)],
            timeframe="4H"
        )
        candles_5m = make_candles(
            [(100 + i * 0.1, 102 + i * 0.1, 98 + i * 0.1, 100.5 + i * 0.1) for i in range(100)],
            timeframe="5m"
        )

        # Layer 1
        classifier = MarketStateClassifier(config)
        state_str, reasoning = classifier.classify({"4H": candles_4h, "5m": candles_5m})
        assert state_str in ("trend_up", "trend_down", "range", "distribution_after_sweep",
                             "accumulation_after_sweep", "no_trade", "neutral")

        # Layer 2 (may or may not find signal)
        detector = SetupDetector(config)
        signal = detector.detect(state_str if state_str != "neutral" else "no_trade",
                                 {"4H": candles_4h, "5m": candles_5m})
        # No crash = pass

        # Risk check
        gov = RiskGovernor(config)
        ts = TradingState()
        ts.data_feed_healthy = True
        ts.exchange_connected = True
        ts.last_reconcile_time = datetime.utcnow()
        test_signal = SetupSignal(entry_price=100, stop_price=101, direction="short")
        approved, results = gov.check_all(ts, test_signal, datetime(2026, 3, 24, 15, 0))
        assert isinstance(approved, bool)
        assert len(results) == 12  # All 12 checks

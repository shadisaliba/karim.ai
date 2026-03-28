"""Layer 1: Market State Classifier — combines Structure + Liquidity engines.
Section 8 Layer 1."""

from typing import Optional
from statistics import mean

from models.schemas import Candle, KnowledgeEntry
from modules.structure import StructureEngine
from modules.liquidity import LiquidityEngine


class MarketStateClassifier:
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.structure_engine = StructureEngine(config)
        self.liquidity_engine = LiquidityEngine(config)

    def classify(
        self, candles_by_tf: dict, knowledge_entries: list[KnowledgeEntry] = None,
    ) -> tuple:
        """Classify the current market state.

        Returns (state: str, reasoning: str).
        States: trend_up, trend_down, range, distribution_after_sweep,
                accumulation_after_sweep, no_trade.
        """
        knowledge_entries = knowledge_entries or []
        candles_4h = candles_by_tf.get("4h", candles_by_tf.get("4H", []))
        candles_1h = candles_by_tf.get("1h", candles_by_tf.get("1H", []))
        candles_5m = candles_by_tf.get("5m", [])

        if not candles_4h or len(candles_4h) < 20:
            return "no_trade", "Insufficient 4H data"

        # 1. Compute structure on 4H
        structure_4h = self.structure_engine.analyze(candles_4h)

        # 2. Compute structure on 1H
        structure_1h = self.structure_engine.analyze(candles_1h) if candles_1h else None

        # 3. Check volatility
        atr_4h = structure_4h.atr
        if atr_4h is not None:
            # Calculate rolling ATR average (approximate with last 20 ATR values)
            recent_atrs = []
            for i in range(max(0, len(candles_4h) - 34), len(candles_4h) - 14):
                a = StructureEngine.calculate_atr(candles_4h[:i + 15], 14)
                if a is not None:
                    recent_atrs.append(a)
            atr_avg = mean(recent_atrs) if recent_atrs else atr_4h
            if atr_4h < 0.8 * atr_avg:
                return "no_trade", f"Volatility too low: ATR {atr_4h:.1f} < 0.8x avg {atr_avg:.1f}"

        # 4. Classify based on 4H structure
        base_state = self._classify_from_structure(structure_4h)

        # 5. Check for sweep patterns (distribution/accumulation)
        if base_state == "neutral" and structure_4h.swings:
            sweep_state = self._check_sweep_pattern(structure_4h, candles_4h)
            if sweep_state:
                base_state = sweep_state

        # 6. Apply KB bias adjustments
        for entry in knowledge_entries:
            if entry.category == "bias" and entry.active:
                base_state = self._apply_bias(base_state, entry)

        # 7. Build reasoning
        reasoning = self._build_reasoning(base_state, structure_4h, structure_1h, atr_4h)

        return base_state, reasoning

    def _classify_from_structure(self, state) -> str:
        """Convert StructureState to market state string."""
        structure = state.structure
        if structure == "bullish":
            return "trend_up"
        elif structure == "bearish":
            return "trend_down"
        else:
            return "neutral"

    def _check_sweep_pattern(self, structure_state, candles_4h: list[Candle]) -> Optional[str]:
        """Check if recent price action shows sweep + failure pattern."""
        seq = structure_state.structure_sequence
        if len(seq) < 2:
            return None

        # Check last 2 labels
        last_2 = [s[0] for s in seq[-2:]]

        # Distribution: Made HH then LH (failed to sustain highs)
        if last_2 == ["HH", "LH"]:
            return "distribution_after_sweep"

        # Accumulation: Made LL then HL (failed to sustain lows)
        if last_2 == ["LL", "HL"]:
            return "accumulation_after_sweep"

        return None

    def _apply_bias(self, current_state: str, entry: KnowledgeEntry) -> str:
        """Apply user bias to shift classification."""
        content_lower = entry.content.lower()
        if "bearish" in content_lower or "distribut" in content_lower:
            # Shift toward bearish states
            if current_state == "neutral":
                return "distribution_after_sweep"
            if current_state == "trend_up":
                return "range"  # Downgrade trend_up to range
        elif "bullish" in content_lower or "accumulat" in content_lower:
            if current_state == "neutral":
                return "accumulation_after_sweep"
            if current_state == "trend_down":
                return "range"
        return current_state

    def _build_reasoning(self, state: str, s4h, s1h, atr) -> str:
        """Build natural language reasoning for the classification."""
        parts = [f"Market state: {state}"]
        parts.append(f"4H structure: {s4h.structure}")
        if s4h.structure_sequence:
            last_labels = [s[0] for s in s4h.structure_sequence[-4:]]
            parts.append(f"4H sequence: {' → '.join(last_labels)}")
        if s1h:
            parts.append(f"1H structure: {s1h.structure}")
        if atr:
            parts.append(f"4H ATR: {atr:.1f}")
        if s4h.ema_values:
            for period, val in s4h.ema_values.items():
                parts.append(f"EMA {period}: {val:.1f}")
        return " | ".join(parts)

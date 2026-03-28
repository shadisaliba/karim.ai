"""Module C: Displacement Engine — detect displacement with 5 criteria,
ATR calculation, avg body. Section 9 Module C."""

from typing import Optional

from models.schemas import Candle, DisplacementEvent
from modules.scoring import displacement_strength_score, calculate_overlap_score
from modules.structure import StructureEngine


class DisplacementEngine:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.body_multiple = karim.get("body_multiple", 1.8)
        self.atr_multiple = karim.get("atr_multiple", 1.5)
        self.min_body_wick_ratio = karim.get("min_body_wick_ratio", 0.6)
        self.max_overlap = karim.get("max_overlap_score", 0.3)
        self.atr_period = karim.get("atr_period", 14)
        self.avg_body_period = karim.get("avg_body_period", 20)
        self.min_strength = karim.get("displacement_min_strength", 0.50)

    def detect(self, candles: list[Candle], direction: str = None) -> DisplacementEvent:
        """Detect displacement in the most recent candles.

        5 criteria:
        1. Candle body > body_multiple × avg body
        2. Net move > atr_multiple × ATR
        3. Body/range ratio > min_body_wick_ratio
        4. Overlap score < max_overlap
        5. Direction consistent (bearish: close < open for majority; bullish: close > open)
        """
        result = DisplacementEvent()

        if len(candles) < max(self.atr_period + 1, self.avg_body_period + 4):
            return result

        # Calculate ATR and avg body from prior candles
        atr = StructureEngine.calculate_atr(candles[:-4], self.atr_period)
        if atr is None or atr == 0:
            return result

        avg_body = self._avg_body(candles[:-4])
        if avg_body == 0:
            return result

        avg_volume = self._avg_volume(candles[:-4])

        # Look at last 2-5 candles for displacement
        for window in [2, 3, 4]:
            if window > len(candles):
                continue
            segment = candles[-window:]
            event = self._check_segment(segment, atr, avg_body, avg_volume, direction)
            if event.displacement_detected:
                return event

        return result

    def _check_segment(
        self, segment: list[Candle], atr: float, avg_body: float, avg_volume: float, direction: str = None,
    ) -> DisplacementEvent:
        """Check if a segment of candles qualifies as displacement."""
        result = DisplacementEvent()

        # Determine direction from net movement
        net_move = segment[-1].close - segment[0].open
        if abs(net_move) < 0.001:
            return result

        detected_dir = "bullish" if net_move > 0 else "bearish"
        if direction and detected_dir != direction:
            return result

        # 1. Check body sizes
        bodies = [abs(c.close - c.open) for c in segment]
        avg_seg_body = sum(bodies) / len(bodies) if bodies else 0
        if avg_seg_body < self.body_multiple * avg_body:
            return result

        # 2. Check net move vs ATR
        atr_mult = abs(net_move) / atr
        if atr_mult < self.atr_multiple:
            return result

        # 3. Check body/range ratio
        ratios = []
        for c in segment:
            rng = c.high - c.low
            if rng > 0:
                ratios.append(abs(c.close - c.open) / rng)
        avg_ratio = sum(ratios) / len(ratios) if ratios else 0
        if avg_ratio < self.min_body_wick_ratio:
            return result

        # 4. Check overlap
        overlap = calculate_overlap_score(segment)
        if overlap > self.max_overlap:
            return result

        # 5. Direction consistency (majority candles in direction)
        if detected_dir == "bearish":
            bearish_count = sum(1 for c in segment if c.close < c.open)
            if bearish_count < len(segment) * 0.5:
                return result
        else:
            bullish_count = sum(1 for c in segment if c.close > c.open)
            if bullish_count < len(segment) * 0.5:
                return result

        # Volume expansion
        seg_vol = sum(c.volume for c in segment) / len(segment) if segment else 0
        vol_expansion = seg_vol / avg_volume if avg_volume > 0 else 1.0

        # Compute strength score
        strength = displacement_strength_score(
            atr_multiple=atr_mult,
            body_ratio_avg=avg_ratio,
            overlap_score=overlap,
            volume_expansion=vol_expansion,
            num_candles=len(segment),
        )

        if strength < self.min_strength:
            return result

        result.displacement_detected = True
        result.direction = detected_dir
        result.strength_score = strength
        result.atr_multiple = round(atr_mult, 3)
        result.body_ratio_avg = round(avg_ratio, 3)
        result.overlap_score = overlap
        result.volume_expansion = round(vol_expansion, 3)
        result.num_candles = len(segment)
        result.displacement_high = max(c.high for c in segment)
        result.displacement_low = min(c.low for c in segment)
        result.displacement_candles = segment
        result.start_time = segment[0].timestamp
        result.end_time = segment[-1].timestamp

        return result

    def _avg_body(self, candles: list[Candle]) -> float:
        """Average body size over last N candles."""
        n = min(self.avg_body_period, len(candles))
        if n == 0:
            return 0.0
        bodies = [abs(c.close - c.open) for c in candles[-n:]]
        return sum(bodies) / len(bodies)

    def _avg_volume(self, candles: list[Candle], period: int = 20) -> float:
        """Average volume over last N candles."""
        n = min(period, len(candles))
        if n == 0:
            return 0.0
        vols = [c.volume for c in candles[-n:]]
        return sum(vols) / len(vols)

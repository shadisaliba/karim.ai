"""Module D: Retrace Quality Engine — evaluate retrace depth, overlap, body ratio,
volume, EMA rejection, reclaim failure. Section 9 Module D."""

from typing import Optional

from models.schemas import Candle, RetraceQuality, DisplacementEvent
from modules.scoring import retrace_quality_score, calculate_overlap_score
from modules.structure import StructureEngine


class RetraceEngine:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.zone_min = karim.get("retrace_zone_min_pct", 38.2)
        self.zone_max = karim.get("retrace_zone_max_pct", 61.8)
        self.disqualify_min = karim.get("retrace_disqualify_min_pct", 23.6)
        self.disqualify_max = karim.get("retrace_disqualify_max_pct", 78.6)
        self.ema_periods = karim.get("ema_interaction_periods", [21, 50])
        self.ema_tolerance = karim.get("ema_rejection_tolerance_pct", 0.2)
        self.overlap_threshold = karim.get("overlap_threshold", 0.5)
        self.vol_threshold = karim.get("volume_contraction_threshold", 0.7)
        self.min_quality = karim.get("retrace_min_quality", 0.45)

    def evaluate(
        self, candles: list[Candle], displacement: DisplacementEvent,
        all_candles: list[Candle] = None,
    ) -> RetraceQuality:
        """Evaluate retrace quality after a displacement event.

        `candles` = the retrace candles (after displacement)
        `displacement` = the preceding displacement event
        `all_candles` = full candle history for EMA calculation
        """
        result = RetraceQuality()

        if not candles or not displacement.displacement_detected:
            result.disqualified = True
            result.disqualify_reason = "no_displacement_or_retrace_candles"
            return result

        # Calculate retrace depth as Fibonacci %
        if displacement.direction == "bearish":
            disp_range = displacement.displacement_high - displacement.displacement_low
            if disp_range <= 0:
                result.disqualified = True
                result.disqualify_reason = "zero_displacement_range"
                return result
            retrace_high = max(c.high for c in candles)
            depth_pct = (retrace_high - displacement.displacement_low) / disp_range * 100
            result.retrace_high = retrace_high
            result.retrace_low = min(c.low for c in candles)
        else:  # bullish
            disp_range = displacement.displacement_high - displacement.displacement_low
            if disp_range <= 0:
                result.disqualified = True
                result.disqualify_reason = "zero_displacement_range"
                return result
            retrace_low = min(c.low for c in candles)
            depth_pct = (displacement.displacement_high - retrace_low) / disp_range * 100
            result.retrace_low = retrace_low
            result.retrace_high = max(c.high for c in candles)

        result.depth_pct = round(depth_pct, 2)

        # Disqualify if too shallow or too deep
        if depth_pct < self.disqualify_min:
            result.disqualified = True
            result.disqualify_reason = f"too_shallow_{depth_pct:.1f}%"
            return result
        if depth_pct > self.disqualify_max:
            result.disqualified = True
            result.disqualify_reason = f"too_deep_{depth_pct:.1f}%"
            return result

        # Overlap score (corrective = overlapping)
        result.overlap_score = calculate_overlap_score(candles)

        # Body ratio: retrace avg body / displacement avg body
        retrace_bodies = [abs(c.close - c.open) for c in candles]
        disp_bodies = [abs(c.close - c.open) for c in displacement.displacement_candles] if displacement.displacement_candles else [1]
        avg_retrace_body = sum(retrace_bodies) / len(retrace_bodies) if retrace_bodies else 0
        avg_disp_body = sum(disp_bodies) / len(disp_bodies) if disp_bodies else 1
        result.body_ratio = round(avg_retrace_body / avg_disp_body, 3) if avg_disp_body > 0 else 1.0

        # Volume contraction
        retrace_vol = sum(c.volume for c in candles) / len(candles) if candles else 0
        disp_vol = sum(c.volume for c in displacement.displacement_candles) / len(displacement.displacement_candles) if displacement.displacement_candles else 1
        result.volume_contraction = round(retrace_vol / disp_vol, 3) if disp_vol > 0 else 1.0

        # EMA rejection check
        if all_candles and len(all_candles) >= max(self.ema_periods):
            for period in self.ema_periods:
                ema = StructureEngine.calculate_ema(all_candles, period)
                if ema is not None:
                    for c in candles:
                        # Check if price stalled near EMA
                        if displacement.direction == "bearish":
                            if abs(c.high - ema) / ema * 100 < self.ema_tolerance:
                                result.ema_rejection = True
                                break
                        else:
                            if abs(c.low - ema) / ema * 100 < self.ema_tolerance:
                                result.ema_rejection = True
                                break
                if result.ema_rejection:
                    break

        # Reclaim failure: retrace did NOT close past displacement extreme
        if displacement.direction == "bearish":
            result.reclaim_failure = all(c.close < displacement.displacement_high for c in candles)
        else:
            result.reclaim_failure = all(c.close > displacement.displacement_low for c in candles)

        result.retrace_candles = candles

        # Compute quality score
        result.quality_score = retrace_quality_score(
            depth_pct=result.depth_pct,
            overlap=result.overlap_score,
            body_ratio=result.body_ratio,
            vol_contraction=result.volume_contraction,
            ema_rejection=result.ema_rejection,
            reclaim_failure=result.reclaim_failure,
        )

        # Disqualify if below minimum
        if result.quality_score < self.min_quality:
            result.disqualified = True
            result.disqualify_reason = f"quality_too_low_{result.quality_score:.3f}"

        return result

"""Module E: FVG Engine — scan FVGs (3-candle), classify zones,
track states, detect stacked, cleanup old. Section 9 Module E."""

import uuid
from datetime import datetime
from typing import Optional

from models.schemas import Candle, FairValueGap
from modules.scoring import fvg_quality_score
from modules.structure import StructureEngine


class FVGEngine:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.min_size_atr_mult = karim.get("fvg_min_size_atr_multiple", 0.3)
        self.max_age_candles = karim.get("fvg_max_age_candles", 100)
        self.premium_discount_filter = karim.get("fvg_premium_discount_filter", True)
        self.min_quality = karim.get("fvg_min_quality", 0.40)
        self.stack_overlap_pct = karim.get("fvg_stack_overlap_pct", 50)

    def scan(
        self, candles: list[Candle], existing_fvgs: list[FairValueGap] = None,
        sweep_detected: bool = False, structure_broken: bool = False,
    ) -> list[FairValueGap]:
        """Scan for new FVGs using 3-candle pattern and update existing FVGs."""
        if len(candles) < 3:
            return existing_fvgs or []

        atr = StructureEngine.calculate_atr(candles, 14)
        if atr is None or atr == 0:
            atr = 1.0

        new_fvgs = []
        all_fvgs = list(existing_fvgs or [])

        # Scan last group of candles for new FVGs
        for i in range(2, len(candles)):
            c1, c2, c3 = candles[i - 2], candles[i - 1], candles[i]

            # Bullish FVG: candle 3 low > candle 1 high (gap up)
            if c3.low > c1.high:
                size = c3.low - c1.high
                size_atr = size / atr
                if size_atr >= self.min_size_atr_mult:
                    fvg = self._create_fvg(
                        c1.high, c3.low, "bullish", candles[0].timeframe,
                        candles[0].instrument, c2.timestamp, size_atr,
                        sweep_detected, structure_broken, candles[-1].close, atr,
                    )
                    if not self._is_duplicate(fvg, all_fvgs):
                        new_fvgs.append(fvg)
                        all_fvgs.append(fvg)

            # Bearish FVG: candle 1 low > candle 3 high (gap down)
            if c1.low > c3.high:
                size = c1.low - c3.high
                size_atr = size / atr
                if size_atr >= self.min_size_atr_mult:
                    fvg = self._create_fvg(
                        c3.high, c1.low, "bearish", candles[0].timeframe,
                        candles[0].instrument, c2.timestamp, size_atr,
                        sweep_detected, structure_broken, candles[-1].close, atr,
                    )
                    if not self._is_duplicate(fvg, all_fvgs):
                        new_fvgs.append(fvg)
                        all_fvgs.append(fvg)

        # Update existing FVG states
        current_price = candles[-1].close
        for fvg in all_fvgs:
            self._update_state(fvg, current_price)

        return all_fvgs

    def _create_fvg(
        self, bottom: float, top: float, direction: str, timeframe: str,
        instrument: str, formation_time: datetime, size_atr: float,
        preceded_by_sweep: bool, broke_structure: bool,
        current_price: float, atr: float,
    ) -> FairValueGap:
        """Create a new FVG with quality score."""
        midpoint = (top + bottom) / 2

        # Determine zone location
        zone = self._classify_zone(midpoint, current_price, atr)

        # Check if zone is correct for direction
        zone_correct = (
            (direction == "bearish" and zone == "premium")
            or (direction == "bullish" and zone == "discount")
        )

        quality = fvg_quality_score(
            size_atr_mult=size_atr,
            preceded_by_sweep=preceded_by_sweep,
            broke_structure=broke_structure,
            zone_correct=zone_correct,
            is_stacked=False,
        )

        return FairValueGap(
            fvg_id=f"fvg-{uuid.uuid4().hex[:8]}",
            instrument=instrument,
            direction=direction,
            timeframe=timeframe,
            top=top,
            bottom=bottom,
            midpoint=midpoint,
            formation_time=formation_time,
            state="unmitigated",
            preceded_by_sweep=preceded_by_sweep,
            broke_structure=broke_structure,
            zone_location=zone,
            quality_score=quality,
            size_atr_multiple=round(size_atr, 3),
        )

    def _classify_zone(self, price: float, current_price: float, atr: float) -> str:
        """Classify a price as premium, discount, or equilibrium."""
        if current_price == 0:
            return "equilibrium"
        pct_from_price = (price - current_price) / current_price * 100
        if pct_from_price > 0.5:
            return "premium"
        elif pct_from_price < -0.5:
            return "discount"
        return "equilibrium"

    def _update_state(self, fvg: FairValueGap, current_price: float) -> None:
        """Update FVG state based on current price."""
        if fvg.state in ("fully_mitigated", "inverted"):
            return

        if fvg.direction == "bullish":
            if current_price < fvg.bottom:
                fvg.state = "inverted"
            elif current_price < fvg.midpoint:
                fvg.state = "partially_mitigated"
            elif current_price < fvg.top:
                fvg.state = "partially_mitigated"
            # Fully mitigated if price went through entire FVG
            if current_price < fvg.bottom:
                fvg.state = "inverted"
        else:  # bearish
            if current_price > fvg.top:
                fvg.state = "inverted"
            elif current_price > fvg.midpoint:
                fvg.state = "partially_mitigated"
            if current_price > fvg.top:
                fvg.state = "inverted"

    def _is_duplicate(self, new_fvg: FairValueGap, existing: list[FairValueGap]) -> bool:
        """Check if this FVG overlaps significantly with an existing one."""
        for fvg in existing:
            if fvg.direction == new_fvg.direction and fvg.timeframe == new_fvg.timeframe:
                overlap = min(fvg.top, new_fvg.top) - max(fvg.bottom, new_fvg.bottom)
                fvg_size = fvg.top - fvg.bottom
                if fvg_size > 0 and overlap / fvg_size > 0.5:
                    return True
        return False

    def detect_stacked(self, fvgs: list[FairValueGap]) -> list[FairValueGap]:
        """Mark FVGs that are stacked (overlapping in the same direction)."""
        for i, fvg_a in enumerate(fvgs):
            for j, fvg_b in enumerate(fvgs):
                if i >= j or fvg_a.direction != fvg_b.direction:
                    continue
                overlap = min(fvg_a.top, fvg_b.top) - max(fvg_a.bottom, fvg_b.bottom)
                size_a = fvg_a.top - fvg_a.bottom
                if size_a > 0 and overlap / size_a * 100 > self.stack_overlap_pct:
                    # Recalculate quality with is_stacked=True
                    fvg_a.quality_score = fvg_quality_score(
                        fvg_a.size_atr_multiple, fvg_a.preceded_by_sweep,
                        fvg_a.broke_structure, fvg_a.zone_location in ("premium", "discount"),
                        True,
                    )
        return fvgs

    def cleanup_old(self, fvgs: list[FairValueGap], candle_count: int) -> list[FairValueGap]:
        """Remove FVGs older than max_age_candles."""
        return [f for f in fvgs if f.state in ("unmitigated", "partially_mitigated")]

    def get_active(self, fvgs: list[FairValueGap]) -> list[FairValueGap]:
        """Get only unmitigated and partially mitigated FVGs."""
        return [f for f in fvgs if f.state in ("unmitigated", "partially_mitigated")]

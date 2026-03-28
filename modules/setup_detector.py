"""Layer 2: Setup Detector — FBAD (primary), Failed Reclaim, HTF Continuation.
Section 8 Layer 2."""

from typing import Optional

from models.schemas import (
    Candle, SetupSignal, DisplacementEvent, RetraceQuality, FairValueGap,
    LiquiditySweep, KnowledgeEntry,
)
from modules.structure import StructureEngine
from modules.liquidity import LiquidityEngine
from modules.displacement import DisplacementEngine
from modules.retrace import RetraceEngine
from modules.fvg import FVGEngine


class SetupDetector:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.structure_engine = StructureEngine(config)
        self.liquidity_engine = LiquidityEngine(config)
        self.displacement_engine = DisplacementEngine(config)
        self.retrace_engine = RetraceEngine(config)
        self.fvg_engine = FVGEngine(config)
        self.combined_min = karim.get("combined_score_min", 0.50)
        self.weights = karim.get("combined_weights", {"displacement": 0.35, "retrace": 0.40, "fvg": 0.25})
        self.stop_buffer_pct = karim.get("stop_buffer_pct", 0.15)

    def detect(
        self, market_state: str, candles_by_tf: dict,
        active_fvgs: list[FairValueGap] = None,
        kb_entries: list[KnowledgeEntry] = None,
    ) -> Optional[SetupSignal]:
        """Detect trade setups. Returns the highest-scoring valid setup or None."""
        if market_state == "no_trade":
            return None

        # Determine direction from market state
        compatible_dirs = self._compatible_directions(market_state)
        if not compatible_dirs:
            return None

        # Get setup timeframe candles
        candles_15m = candles_by_tf.get("15m", [])
        candles_5m = candles_by_tf.get("5m", [])
        candles_1h = candles_by_tf.get("1h", candles_by_tf.get("1H", []))
        setup_candles = candles_5m if len(candles_5m) >= 50 else candles_15m

        if len(setup_candles) < 50:
            return None

        # Pre-compute structure and levels ONCE, reuse across all direction checks
        structure = self.structure_engine.analyze(setup_candles)
        levels = self.liquidity_engine.identify_levels(structure.swings)
        self._cached_structure = structure
        self._cached_levels = levels

        best_signal = None

        for direction in compatible_dirs:
            # Try FBAD (primary) — passes pre-computed structure/levels
            signal = self._detect_fbad(setup_candles, direction, active_fvgs, candles_by_tf)
            if signal and (best_signal is None or signal.combined_score > best_signal.combined_score):
                best_signal = signal

            # Try Failed Reclaim (secondary)
            signal = self._detect_failed_reclaim(setup_candles, direction, active_fvgs, candles_by_tf)
            if signal and (best_signal is None or signal.combined_score > best_signal.combined_score):
                best_signal = signal

        # Apply KB filters
        if best_signal and kb_entries:
            for entry in kb_entries:
                if entry.category == "avoid" and entry.active:
                    if self._in_avoid_zone(best_signal.entry_price, entry):
                        return None

        return best_signal

    def _compatible_directions(self, market_state: str) -> list:
        """Which trade directions are compatible with the market state."""
        compat = {
            "trend_up": ["long"],
            "trend_down": ["short"],
            "range": ["long", "short"],
            "distribution_after_sweep": ["short"],
            "accumulation_after_sweep": ["long"],
        }
        return compat.get(market_state, [])

    def _detect_fbad(
        self, candles: list[Candle], direction: str,
        active_fvgs: list[FairValueGap] = None, candles_by_tf: dict = None,
    ) -> Optional[SetupSignal]:
        """First Bounce After Displacement (FBAD) — primary setup."""
        import structlog
        _log = structlog.get_logger()

        # Reuse pre-computed structure and levels from detect()
        structure = getattr(self, '_cached_structure', None) or self.structure_engine.analyze(candles)
        levels = getattr(self, '_cached_levels', None) or self.liquidity_engine.identify_levels(structure.swings)
        _log.debug("fbad_check", direction=direction, levels_found=len(levels),
                   swings=len(structure.swings))

        # Detect sweep at nearest level
        sweep = None
        for level in levels[:10]:  # Check top 10 levels
            s = self.liquidity_engine.detect_sweep(level, candles[-20:], direction)
            if s.sweep_detected and s.close_reclaimed:
                sweep = s
                break

        if not sweep:
            _log.debug("fbad_no_sweep", direction=direction, levels_checked=min(len(levels), 10))
            return None

        _log.debug("fbad_sweep_found", direction=direction, level=sweep.swept_level)

        # Detect displacement after sweep
        disp_direction = "bearish" if direction == "short" else "bullish"
        displacement = self.displacement_engine.detect(candles, disp_direction)
        if not displacement.displacement_detected:
            _log.debug("fbad_no_displacement", direction=direction)
            return None

        _log.debug("fbad_displacement_found", direction=direction,
                   strength=round(displacement.strength_score, 2))

        # Find retrace candles (candles after displacement)
        retrace_start_idx = None
        for i, c in enumerate(candles):
            if displacement.end_time and c.timestamp > displacement.end_time:
                retrace_start_idx = i
                break

        if retrace_start_idx is None or retrace_start_idx >= len(candles) - 1:
            return None

        retrace_candles = candles[retrace_start_idx:]
        if len(retrace_candles) < 2:
            return None

        # Evaluate retrace quality
        retrace = self.retrace_engine.evaluate(retrace_candles, displacement, candles)
        if retrace.disqualified:
            return None

        # Find aligned FVG
        fvg = self._find_aligned_fvg(active_fvgs, direction, displacement)

        # Calculate combined score
        fvg_score = fvg.quality_score if fvg else 0.0
        combined = (
            displacement.strength_score * self.weights["displacement"]
            + retrace.quality_score * self.weights["retrace"]
            + fvg_score * self.weights["fvg"]
        )

        if combined < self.combined_min:
            return None

        # Calculate entry, stop, TP
        entry_price = candles[-1].close
        if direction == "short":
            stop_price = displacement.displacement_high * (1 + self.stop_buffer_pct / 100)
            tp1_price = displacement.displacement_low
            tp2_price = self._find_next_target(levels, entry_price, direction)
        else:
            stop_price = displacement.displacement_low * (1 - self.stop_buffer_pct / 100)
            tp1_price = displacement.displacement_high
            tp2_price = self._find_next_target(levels, entry_price, direction)

        return SetupSignal(
            setup_type="FBAD",
            direction=direction,
            entry_price=round(entry_price, 2),
            stop_price=round(stop_price, 2),
            tp1_price=round(tp1_price, 2),
            tp2_price=round(tp2_price, 2) if tp2_price else round(entry_price + (entry_price - stop_price) * 2, 2),
            combined_score=round(combined, 3),
            displacement=displacement,
            retrace=retrace,
            fvg=fvg,
            sweep=sweep,
            reasoning=f"FBAD {direction}: sweep at {sweep.level_price}, displacement strength {displacement.strength_score:.2f}, retrace quality {retrace.quality_score:.2f}",
        )

    def _detect_failed_reclaim(
        self, candles: list[Candle], direction: str,
        active_fvgs: list[FairValueGap] = None, candles_by_tf: dict = None,
    ) -> Optional[SetupSignal]:
        """Failed Reclaim After Sweep — secondary setup. Same scoring as FBAD."""
        # Simplified: reuses FBAD logic but with less strict reclaim requirements
        # Full implementation would check reclaim → fail → retest cycle
        return None  # Enabled after FBAD is validated via backtest

    def _find_aligned_fvg(
        self, fvgs: list[FairValueGap], direction: str, displacement: DisplacementEvent,
    ) -> Optional[FairValueGap]:
        """Find an active FVG aligned with the trade direction."""
        if not fvgs:
            return None
        for fvg in fvgs:
            if fvg.state not in ("unmitigated", "partially_mitigated"):
                continue
            if direction == "short" and fvg.direction == "bearish":
                return fvg
            if direction == "long" and fvg.direction == "bullish":
                return fvg
        return None

    def _find_next_target(self, levels: list[dict], entry: float, direction: str) -> Optional[float]:
        """Find next liquidity target in trade direction."""
        if direction == "short":
            targets = [l["price"] for l in levels if l["price"] < entry]
            return max(targets) if targets else None
        else:
            targets = [l["price"] for l in levels if l["price"] > entry]
            return min(targets) if targets else None

    def _in_avoid_zone(self, price: float, entry: KnowledgeEntry) -> bool:
        """Check if price is inside an avoid zone."""
        if entry.price and entry.price_upper:
            return entry.price <= price <= entry.price_upper
        return False

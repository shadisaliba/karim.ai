"""ReasoningBuilder — generates full natural language trade reasoning."""

from models.schemas import SetupSignal, DisplacementEvent, RetraceQuality, FairValueGap, LiquiditySweep


class ReasoningBuilder:
    """Build detailed reasoning chain for trade signals."""

    def build(self, signal: SetupSignal, market_state: str, session: str,
              kb_refs: list = None) -> str:
        """Generate full natural language reasoning for a trade decision."""
        parts = []

        # Market context
        parts.append(f"Market state: {market_state} | Session: {session}")

        # Sweep
        if signal.sweep:
            s = signal.sweep
            parts.append(f"Sweep: {s.level_type} at {s.level_price:.2f} swept by {s.sweep_depth_pct:.2f}%, "
                         f"reclaimed: {s.close_reclaimed}")

        # Displacement
        if signal.displacement:
            d = signal.displacement
            parts.append(f"Displacement: {d.direction} | Strength: {d.strength_score:.3f} | "
                         f"ATR mult: {d.atr_multiple:.2f}x | Body ratio: {d.body_ratio_avg:.2f} | "
                         f"Overlap: {d.overlap_score:.3f} | Candles: {d.num_candles}")

        # Retrace
        if signal.retrace:
            r = signal.retrace
            parts.append(f"Retrace: Quality {r.quality_score:.3f} | Depth: {r.depth_pct:.1f}% | "
                         f"Overlap: {r.overlap_score:.3f} | Body ratio: {r.body_ratio:.2f} | "
                         f"Vol contraction: {r.volume_contraction:.2f} | "
                         f"EMA rejection: {r.ema_rejection} | Reclaim failure: {r.reclaim_failure}")

        # FVG
        if signal.fvg:
            f = signal.fvg
            parts.append(f"FVG: {f.direction} {f.bottom:.2f}-{f.top:.2f} | Quality: {f.quality_score:.3f} | "
                         f"Zone: {f.zone_location} | State: {f.state}")

        # Combined
        parts.append(f"Combined score: {signal.combined_score:.3f}")
        parts.append(f"Entry: {signal.entry_price:.2f} | Stop: {signal.stop_price:.2f} | "
                     f"TP1: {signal.tp1_price:.2f} | TP2: {signal.tp2_price:.2f}")

        # KB refs
        if kb_refs:
            parts.append(f"KB entries referenced: {', '.join(kb_refs)}")

        return "\n".join(parts)

    def thesis(self, signal: SetupSignal, market_state: str, session: str,
               taken: bool = False, skip_reason: str = "") -> str:
        """Generate a concise, human-readable thesis for why this signal was generated."""
        direction = signal.direction.upper()
        setup = signal.setup_type

        # Build narrative
        lines = []

        # Opening — what and why
        if setup == "FBAD":
            lines.append(f"{direction} signal — Full Bias-Aligned Displacement setup detected.")
        elif setup == "failed_reclaim":
            lines.append(f"{direction} signal — Failed reclaim pattern (trapped traders).")
        elif setup == "htf_continuation":
            lines.append(f"{direction} signal — Higher timeframe continuation trade.")
        else:
            lines.append(f"{direction} signal — {setup} setup.")

        # Market context
        state_readable = market_state.replace("_", " ")
        lines.append(f"Market is in a {state_readable} phase during {session.replace('_', ' ')}.")

        # Sweep narrative
        if signal.sweep and signal.sweep.sweep_detected:
            s = signal.sweep
            swept_type = s.level_type.replace("_", " ")
            lines.append(f"Liquidity was swept at ${s.level_price:,.0f} ({swept_type}), "
                         f"price pushed {s.sweep_depth_pct:.2f}% past and "
                         f"{'reclaimed back inside' if s.close_reclaimed else 'failed to reclaim'}.")

        # Displacement narrative
        if signal.displacement and signal.displacement.displacement_detected:
            d = signal.displacement
            lines.append(f"Strong {d.direction} displacement followed — "
                         f"{d.atr_multiple:.1f}x ATR move across {d.num_candles} candles "
                         f"with {d.strength_score:.0%} strength.")

        # Retrace narrative
        if signal.retrace:
            r = signal.retrace
            depth_label = "shallow" if r.depth_pct < 40 else "optimal" if r.depth_pct <= 62 else "deep"
            lines.append(f"Price retraced {r.depth_pct:.0f}% ({depth_label}) into the FVG zone"
                         + (f", rejected off the EMA" if r.ema_rejection else "")
                         + f" with {r.volume_contraction:.0%} volume contraction.")

        # FVG narrative
        if signal.fvg:
            f = signal.fvg
            zone = f.zone_location if f.zone_location else "neutral"
            lines.append(f"Entry targets a {f.direction} FVG at ${f.bottom:,.0f}-${f.top:,.0f} "
                         f"({zone} zone, {f.quality_score:.0%} quality).")

        # Trade plan
        lines.append(f"Plan: Entry ~${signal.entry_price:,.0f}, "
                     f"stop ${signal.stop_price:,.0f}, "
                     f"TP1 ${signal.tp1_price:,.0f}"
                     + (f", TP2 ${signal.tp2_price:,.0f}" if signal.tp2_price else "")
                     + f". Score: {signal.combined_score:.0%}.")

        # Outcome
        if taken:
            lines.append("Trade was executed.")
        elif skip_reason:
            lines.append(f"Trade was NOT taken: {skip_reason.replace('_', ' ')}.")
        else:
            lines.append("Signal only — no execution in current mode.")

        return " ".join(lines)

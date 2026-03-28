"""Composite score formulas — Section 10 of the spec. EXACT implementations."""

from models.schemas import Candle


def displacement_strength_score(
    atr_multiple: float,
    body_ratio_avg: float,
    overlap_score: float,
    volume_expansion: float,
    num_candles: int,
) -> float:
    """
    Section 10.1 — Displacement Strength Score.

    Components:
    - atr_comp: How many ATRs the displacement covered (normalized 1.0-3.0 → 0-1)
    - body_comp: Average body/range ratio of displacement candles (normalized 0.6-0.9 → 0-1)
    - overlap_comp: Inverse of overlap (clean move = high score)
    - vol_comp: Volume expansion vs 20-period avg (normalized 1.0-2.0 → 0-1)
    - efficiency: Fewer candles = more efficient displacement

    Returns float 0.0-1.0.
    """
    atr_comp = min(max((atr_multiple - 1.0) / 2.0, 0.0), 1.0)
    body_comp = min(max((body_ratio_avg - 0.6) / 0.3, 0.0), 1.0)
    overlap_comp = max(1.0 - overlap_score, 0.0)
    vol_comp = min(max((volume_expansion - 1.0) / 1.0, 0.0), 1.0)
    efficiency = max(1.0 - (num_candles - 2) * 0.2, 0.3)

    score = (
        atr_comp * 0.30
        + body_comp * 0.25
        + overlap_comp * 0.20
        + vol_comp * 0.15
        + efficiency * 0.10
    )
    return round(min(max(score, 0.0), 1.0), 3)


def calculate_overlap_score(candles: list[Candle]) -> float:
    """
    Section 10.2 — Overlap Score.

    For each consecutive pair of candles, compute:
      overlap_range = min(a.high, b.high) - max(a.low, b.low)
      total_range = max(a.high, b.high) - min(a.low, b.low)
      ratio = overlap_range / total_range (clamped to 0)

    Returns average ratio. 0.0 = no overlap (clean), 1.0 = full overlap (choppy).
    """
    if len(candles) < 2:
        return 0.0
    overlaps = []
    for i in range(1, len(candles)):
        a, b = candles[i - 1], candles[i]
        overlap_range = min(a.high, b.high) - max(a.low, b.low)
        total_range = max(a.high, b.high) - min(a.low, b.low)
        if total_range > 0:
            overlaps.append(max(overlap_range / total_range, 0.0))
    return round(sum(overlaps) / len(overlaps), 3) if overlaps else 0.0


def retrace_quality_score(
    depth_pct: float,
    overlap: float,
    body_ratio: float,
    vol_contraction: float,
    ema_rejection: bool,
    reclaim_failure: bool,
) -> float:
    """
    Section 10.3 — Retrace Quality Score.

    Depth scoring:
    - 45-55% → 1.0 (ideal golden zone)
    - 38.2-45% → 0.5-1.0 (linear interpolation)
    - 55-61.8% → 0.5-1.0 (linear interpolation)
    - Outside 38.2-61.8% → 0.0

    Components: depth(0.25), overlap(0.25), body(0.20), volume(0.15)
    Bonuses: EMA rejection(+0.10), reclaim failure(+0.15)

    Returns float 0.0-1.0.
    """
    # Depth score
    if 45.0 <= depth_pct <= 55.0:
        depth_score = 1.0
    elif 38.2 <= depth_pct < 45.0:
        depth_score = 0.5 + (depth_pct - 38.2) / (45.0 - 38.2) * 0.5
    elif 55.0 < depth_pct <= 61.8:
        depth_score = 0.5 + (61.8 - depth_pct) / (61.8 - 55.0) * 0.5
    else:
        depth_score = 0.0

    body_score = min(max(1.0 - body_ratio, 0.0), 1.0)
    vol_score = min(max(1.0 - vol_contraction, 0.0), 1.0)

    score = (
        depth_score * 0.25
        + overlap * 0.25
        + body_score * 0.20
        + vol_score * 0.15
        + (0.10 if ema_rejection else 0.0)
        + (0.15 if reclaim_failure else 0.0)
    )
    return round(min(max(score, 0.0), 1.0), 3)


def fvg_quality_score(
    size_atr_mult: float,
    preceded_by_sweep: bool,
    broke_structure: bool,
    zone_correct: bool,
    is_stacked: bool,
) -> float:
    """
    Section 10.4 — FVG Quality Score.

    Size component: size_atr_mult / 1.0, clamped 0-1 (40% weight)
    Bonuses: preceded_by_sweep(+0.20), broke_structure(+0.15),
             zone_correct(+0.15), is_stacked(+0.10)

    Returns float 0.0-1.0.
    """
    size_score = min(max(size_atr_mult / 1.0, 0.0), 1.0)

    score = (
        size_score * 0.40
        + (0.20 if preceded_by_sweep else 0.0)
        + (0.15 if broke_structure else 0.0)
        + (0.15 if zone_correct else 0.0)
        + (0.10 if is_stacked else 0.0)
    )
    return round(min(max(score, 0.0), 1.0), 3)

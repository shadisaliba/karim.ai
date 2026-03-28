"""Comprehensive tests for scoring formulas — Section 10 of the spec."""

import random
from tests.conftest import make_candle, make_candles
from modules.scoring import (
    displacement_strength_score,
    calculate_overlap_score,
    retrace_quality_score,
    fvg_quality_score,
)


class TestDisplacementStrengthScore:
    def test_min_values(self):
        """All at minimum thresholds → score near 0."""
        score = displacement_strength_score(
            atr_multiple=1.0, body_ratio_avg=0.6, overlap_score=1.0,
            volume_expansion=1.0, num_candles=7,
        )
        assert 0.0 <= score <= 0.15

    def test_max_values(self):
        """All maxed → score near 1.0."""
        score = displacement_strength_score(
            atr_multiple=3.0, body_ratio_avg=0.9, overlap_score=0.0,
            volume_expansion=2.0, num_candles=2,
        )
        assert score >= 0.85

    def test_moderate(self):
        """Mid-range values → between 0.3-0.7."""
        score = displacement_strength_score(
            atr_multiple=2.0, body_ratio_avg=0.75, overlap_score=0.3,
            volume_expansion=1.5, num_candles=3,
        )
        assert 0.3 <= score <= 0.7

    def test_always_bounded(self):
        """Random inputs → always 0.0-1.0."""
        for _ in range(100):
            score = displacement_strength_score(
                atr_multiple=random.uniform(0, 5),
                body_ratio_avg=random.uniform(0, 1),
                overlap_score=random.uniform(0, 1),
                volume_expansion=random.uniform(0, 3),
                num_candles=random.randint(1, 10),
            )
            assert 0.0 <= score <= 1.0

    def test_more_candles_lower_efficiency(self):
        """Same ATR but 5 candles vs 2 → lower score for 5."""
        score_2 = displacement_strength_score(2.0, 0.8, 0.1, 1.5, 2)
        score_5 = displacement_strength_score(2.0, 0.8, 0.1, 1.5, 5)
        assert score_2 > score_5


class TestCalculateOverlapScore:
    def test_no_overlap(self):
        """Candles with no price overlap → 0.0."""
        candles = make_candles([
            (100, 110, 95, 108),
            (115, 125, 112, 122),
        ])
        score = calculate_overlap_score(candles)
        assert score == 0.0

    def test_full_overlap(self):
        """Identical candles → 1.0."""
        candles = make_candles([
            (100, 110, 90, 105),
            (100, 110, 90, 105),
        ])
        score = calculate_overlap_score(candles)
        assert score == 1.0

    def test_partial_overlap(self):
        """Partial overlap → between 0 and 1."""
        candles = make_candles([
            (100, 110, 90, 105),
            (105, 115, 95, 110),
        ])
        score = calculate_overlap_score(candles)
        assert 0.0 < score < 1.0

    def test_single_candle(self):
        """Single candle → 0.0."""
        candles = make_candles([(100, 110, 90, 105)])
        score = calculate_overlap_score(candles)
        assert score == 0.0

    def test_empty(self):
        """Empty list → 0.0."""
        score = calculate_overlap_score([])
        assert score == 0.0


class TestRetraceQualityScore:
    def test_ideal_retrace(self):
        """50% depth, high overlap, low body ratio, vol contraction, both bonuses → > 0.7."""
        score = retrace_quality_score(
            depth_pct=50.0, overlap=0.8, body_ratio=0.3,
            vol_contraction=0.4, ema_rejection=True, reclaim_failure=True,
        )
        assert score > 0.7

    def test_terrible_retrace(self):
        """Out of zone, no overlap, high body ratio → very low."""
        score = retrace_quality_score(
            depth_pct=20.0, overlap=0.0, body_ratio=1.0,
            vol_contraction=1.0, ema_rejection=False, reclaim_failure=False,
        )
        assert score <= 0.05

    def test_depth_at_edges(self):
        """38.2% and 61.8% → depth component ~0.5."""
        score_low = retrace_quality_score(38.2, 0.0, 1.0, 1.0, False, False)
        score_high = retrace_quality_score(61.8, 0.0, 1.0, 1.0, False, False)
        # At edges, depth_score = 0.5, weighted 0.25 → contributes 0.125
        assert 0.1 <= score_low <= 0.2
        assert 0.1 <= score_high <= 0.2

    def test_bonuses_additive(self):
        """EMA and reclaim bonuses independently."""
        base = retrace_quality_score(50.0, 0.5, 0.5, 0.5, False, False)
        with_ema = retrace_quality_score(50.0, 0.5, 0.5, 0.5, True, False)
        with_reclaim = retrace_quality_score(50.0, 0.5, 0.5, 0.5, False, True)
        with_both = retrace_quality_score(50.0, 0.5, 0.5, 0.5, True, True)
        assert with_ema > base
        assert with_reclaim > base
        assert with_both > with_ema
        assert with_both > with_reclaim

    def test_out_of_zone(self):
        """Depth at 25% → depth component is 0."""
        score = retrace_quality_score(25.0, 0.0, 1.0, 1.0, False, False)
        assert score == 0.0


class TestFVGQualityScore:
    def test_all_bonuses(self):
        """Everything true → high score."""
        score = fvg_quality_score(1.0, True, True, True, True)
        assert score >= 0.95

    def test_no_bonuses(self):
        """Everything false, small size → low score."""
        score = fvg_quality_score(0.1, False, False, False, False)
        assert score < 0.1

    def test_size_scaling(self):
        """Larger FVGs score higher."""
        small = fvg_quality_score(0.2, False, False, False, False)
        large = fvg_quality_score(0.8, False, False, False, False)
        assert large > small

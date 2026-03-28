"""Module B: Liquidity Engine — identify levels, detect sweeps, session HL.
Section 9 Module B + Section 4.4.2 for KB integration."""

from datetime import datetime, time as dtime
from typing import Optional

from models.schemas import Candle, LiquiditySweep, KnowledgeEntry


class LiquidityEngine:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.min_sweep_pct = karim.get("min_sweep_distance_pct", 0.1)
        self.reclaim_window = karim.get("sweep_reclaim_window_candles", 3)
        self.equal_tolerance = karim.get("equal_highs_tolerance_pct", 0.05)

    def identify_levels(
        self, swings: list, candles_1m: list[Candle] = None,
        session_times: dict = None, kb_entries: list[KnowledgeEntry] = None,
    ) -> list[dict]:
        """Identify all liquidity levels from multiple sources."""
        levels = []

        # 1. Swing highs and lows
        for stype, price, time in swings:
            levels.append({
                "price": price,
                "type": stype,
                "weight": 3,
                "source": "computed",
                "time": time,
                "swept": False,
            })

        # 2. Equal highs/lows
        equal = self.find_equal_levels(swings)
        for eq in equal:
            levels.append({
                "price": eq["price"],
                "type": eq["type"],
                "weight": eq["touches"] + 1,  # More touches = more weight
                "source": "computed",
                "time": None,
                "swept": False,
            })

        # 3. Session highs/lows
        if candles_1m and session_times:
            session_levels = self.calculate_session_levels(candles_1m, session_times)
            for key, price in session_levels.items():
                if price is not None:
                    levels.append({
                        "price": price,
                        "type": key,
                        "weight": 3,
                        "source": "computed",
                        "time": None,
                        "swept": False,
                    })

        # 4. Knowledge base levels
        if kb_entries:
            for entry in kb_entries:
                if entry.category == "level" and entry.active and entry.price:
                    weight_multiplier = {1: 0.5, 2: 0.75, 3: 1.0, 4: 1.5, 5: 2.0}.get(entry.priority, 1.0)
                    levels.append({
                        "price": entry.price,
                        "type": entry.level_type or "user_marked",
                        "weight": entry.priority * weight_multiplier,
                        "source": f"user_kb:{entry.id}",
                        "time": entry.created_at,
                        "swept": False,
                    })

        # Sort by weight descending
        levels.sort(key=lambda x: x["weight"], reverse=True)

        # Deduplicate close levels (within 0.1% of each other)
        return self._dedup_levels(levels)

    def find_equal_levels(self, swings: list, tolerance_pct: float = None) -> list[dict]:
        """Group swing highs/lows within tolerance as equal levels."""
        tol = tolerance_pct or self.equal_tolerance
        highs = sorted([s[1] for s in swings if s[0] == "swing_high"])
        lows = sorted([s[1] for s in swings if s[0] == "swing_low"])

        result = []
        result.extend(self._group_equals(highs, tol, "equal_highs"))
        result.extend(self._group_equals(lows, tol, "equal_lows"))
        return result

    def _group_equals(self, prices: list[float], tolerance_pct: float, level_type: str) -> list[dict]:
        """Group prices within tolerance."""
        if len(prices) < 2:
            return []

        groups = []
        current_group = [prices[0]]

        for i in range(1, len(prices)):
            if abs(prices[i] - current_group[0]) / current_group[0] * 100 <= tolerance_pct:
                current_group.append(prices[i])
            else:
                if len(current_group) >= 2:
                    avg_price = sum(current_group) / len(current_group)
                    groups.append({"price": round(avg_price, 2), "touches": len(current_group), "type": level_type})
                current_group = [prices[i]]

        if len(current_group) >= 2:
            avg_price = sum(current_group) / len(current_group)
            groups.append({"price": round(avg_price, 2), "touches": len(current_group), "type": level_type})

        return groups

    def detect_sweep(
        self, level: dict, candles: list[Candle], direction: str = None,
    ) -> LiquiditySweep:
        """Detect if a level has been swept by recent candles.

        Sweep direction is determined by level type:
        - swing_high, equal_highs, session_high → check for sweep ABOVE (sell-side)
        - swing_low, equal_lows, session_low → check for sweep BELOW (buy-side)
        """
        result = LiquiditySweep()
        result.level_price = level["price"]
        result.level_type = level.get("type", "")
        result.level_source = level.get("source", "computed")
        result.level_weight = level.get("weight", 3)

        price = level["price"]
        level_type = level.get("type", "")

        # Determine which side to check based on level type
        check_above = level_type in ("swing_high", "equal_highs", "session_high", "prior_day_high", "prior_week_high", "user_marked", "major_resistance")
        check_below = level_type in ("swing_low", "equal_lows", "session_low", "prior_day_low", "prior_week_low", "major_support")

        # If type is ambiguous, check both
        if not check_above and not check_below:
            check_above = True
            check_below = True

        for i, candle in enumerate(candles):
            # Check for sweep above (high exceeded level for sell-side liquidity)
            if check_above and candle.high > price * (1 + self.min_sweep_pct / 100):
                sweep_depth = (candle.high - price) / price * 100
                result.sweep_detected = True
                result.sweep_price = candle.high
                result.sweep_depth_pct = round(sweep_depth, 4)
                result.sweep_time = candle.timestamp

                for j in range(i, min(i + self.reclaim_window + 1, len(candles))):
                    if candles[j].close < price:
                        result.close_reclaimed = True
                        result.reclaim_candles = j - i
                        break
                break

            # Check for sweep below (low below level for buy-side liquidity)
            if check_below and candle.low < price * (1 - self.min_sweep_pct / 100):
                sweep_depth = (price - candle.low) / price * 100
                result.sweep_detected = True
                result.sweep_price = candle.low
                result.sweep_depth_pct = round(sweep_depth, 4)
                result.sweep_time = candle.timestamp

                for j in range(i, min(i + self.reclaim_window + 1, len(candles))):
                    if candles[j].close > price:
                        result.close_reclaimed = True
                        result.reclaim_candles = j - i
                        break
                break

        return result

    def calculate_session_levels(self, candles_1m: list[Candle], session_times: dict = None) -> dict:
        """Calculate session highs and lows from 1m candles."""
        sessions = session_times or {
            "asia": (dtime(0, 0), dtime(9, 0)),
            "london": (dtime(8, 0), dtime(16, 30)),
            "us": (dtime(13, 30), dtime(21, 0)),
        }

        result = {}
        for name, (start, end) in sessions.items():
            session_candles = [
                c for c in candles_1m
                if start <= c.timestamp.time() < end
            ]
            if session_candles:
                result[f"{name}_high"] = max(c.high for c in session_candles)
                result[f"{name}_low"] = min(c.low for c in session_candles)
        return result

    def _dedup_levels(self, levels: list[dict], tolerance_pct: float = 0.05) -> list[dict]:
        """Remove duplicate levels within tolerance, keeping highest weight.
        Sort-based O(n log n) — correct bucketing that preserves distinct levels."""
        if not levels:
            return []
        # Sort by price so nearby levels are adjacent
        sorted_levels = sorted([l for l in levels if l["price"] > 0], key=lambda x: x["price"])
        result = []
        for level in sorted_levels:
            # Check if this level is too close to the last accepted one
            if result and abs(level["price"] - result[-1]["price"]) / result[-1]["price"] * 100 < tolerance_pct:
                # Merge: keep the one with higher weight
                if level.get("weight", 0) > result[-1].get("weight", 0):
                    result[-1] = level
            else:
                result.append(level)
        # Return sorted by weight (most important first)
        result.sort(key=lambda x: x.get("weight", 0), reverse=True)
        return result

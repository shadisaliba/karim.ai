"""Module A: Structure Engine — swing detection (fractal), MSS detection,
structure classification, EMA calculation. Section 9 Module A."""

from datetime import datetime
from typing import Optional

from models.schemas import Candle, StructureState


class StructureEngine:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.pivot_length = karim.get("swing_pivot_length", 5)
        self.ema_periods = karim.get("ema_periods", [21, 50, 200])

    def analyze(self, candles: list[Candle]) -> StructureState:
        """Full structure analysis on a list of closed candles."""
        state = StructureState()
        if len(candles) < self.pivot_length * 2 + 1:
            state.structure = "neutral"
            return state

        swings = self.detect_swings(candles)
        state.swings = swings

        sequence = self.build_structure_sequence(swings)
        state.structure_sequence = sequence

        state.structure = self.classify_structure(sequence)
        state.mss = self.detect_mss(swings, candles)
        state.atr = self.calculate_atr(candles, 14)

        for period in self.ema_periods:
            ema = self.calculate_ema(candles, period)
            if ema is not None:
                state.ema_values[period] = ema

        return state

    def detect_swings(self, candles: list[Candle], pivot_length: int = None) -> list:
        """Fractal swing detection.
        A candle at index i is a swing high if its high is greater than
        the highs of pivot_length candles on each side.
        Same inverted for swing lows.
        """
        n = pivot_length or self.pivot_length
        swings = []

        for i in range(n, len(candles) - n):
            # Check swing high
            is_high = True
            for j in range(1, n + 1):
                if candles[i].high <= candles[i - j].high or candles[i].high <= candles[i + j].high:
                    is_high = False
                    break
            if is_high:
                swings.append(("swing_high", candles[i].high, candles[i].timestamp))

            # Check swing low
            is_low = True
            for j in range(1, n + 1):
                if candles[i].low >= candles[i - j].low or candles[i].low >= candles[i + j].low:
                    is_low = False
                    break
            if is_low:
                swings.append(("swing_low", candles[i].low, candles[i].timestamp))

        # Sort by time
        swings.sort(key=lambda x: x[2])
        return swings

    def build_structure_sequence(self, swings: list) -> list:
        """Convert raw swings into HH/HL/LH/LL sequence.
        Compares each swing to the previous swing of the same type.
        """
        if len(swings) < 2:
            return []

        sequence = []
        last_high = None
        last_low = None

        for swing_type, price, time in swings:
            if swing_type == "swing_high":
                if last_high is not None:
                    label = "HH" if price > last_high else "LH"
                    sequence.append((label, price, time))
                last_high = price
            elif swing_type == "swing_low":
                if last_low is not None:
                    label = "HL" if price > last_low else "LL"
                    sequence.append((label, price, time))
                last_low = price

        return sequence

    def classify_structure(self, sequence: list) -> str:
        """Classify based on last 3 structure points.
        HH+HL patterns → bullish
        LH+LL patterns → bearish
        Mixed → neutral
        """
        if len(sequence) < 3:
            return "neutral"

        last_3 = [s[0] for s in sequence[-3:]]

        bullish_patterns = [
            ["HH", "HL", "HH"], ["HL", "HH", "HL"],
            ["HH", "HL", "HL"], ["HL", "HH", "HH"],
        ]
        bearish_patterns = [
            ["LH", "LL", "LH"], ["LL", "LH", "LL"],
            ["LH", "LL", "LL"], ["LL", "LH", "LH"],
        ]

        if last_3 in bullish_patterns:
            return "bullish"
        elif last_3 in bearish_patterns:
            return "bearish"
        else:
            return "neutral"

    def detect_mss(self, swings: list, candles: list[Candle]) -> Optional[dict]:
        """Market Structure Shift detection.
        Bullish MSS: After LL, price breaks above prior LH (confirmed by close).
        Bearish MSS: After HH, price breaks below prior HL (confirmed by close).
        """
        sequence = self.build_structure_sequence(swings)
        if len(sequence) < 2:
            return None

        # Find the most recent swing points for MSS
        last_highs = [(s[1], s[2]) for s in swings if s[0] == "swing_high"]
        last_lows = [(s[1], s[2]) for s in swings if s[0] == "swing_low"]

        if len(last_highs) < 2 or len(last_lows) < 2:
            return None

        # Check for bearish MSS: price closed below prior higher low
        # The sequence has been making HH/HL, now breaks the last HL
        for label, price, time in reversed(sequence):
            if label == "HL":
                # Check if any candle after this time closed below this level
                for c in candles:
                    if c.timestamp > time and c.close < price:
                        return {"direction": "bearish", "price": price, "time": c.timestamp}
                break

        # Check for bullish MSS: price closed above prior lower high
        for label, price, time in reversed(sequence):
            if label == "LH":
                for c in candles:
                    if c.timestamp > time and c.close > price:
                        return {"direction": "bullish", "price": price, "time": c.timestamp}
                break

        return None

    @staticmethod
    def calculate_atr(candles: list[Candle], period: int = 14) -> Optional[float]:
        """Average True Range calculation."""
        if len(candles) < period + 1:
            return None

        true_ranges = []
        for i in range(1, len(candles)):
            high = candles[i].high
            low = candles[i].low
            prev_close = candles[i - 1].close
            tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
            true_ranges.append(tr)

        if len(true_ranges) < period:
            return None

        # Simple ATR: average of last `period` TRs
        atr = sum(true_ranges[-period:]) / period
        return round(atr, 4)

    @staticmethod
    def calculate_ema(candles: list[Candle], period: int) -> Optional[float]:
        """Standard EMA calculation.
        SMA seed from first `period` closes, then exponential smoothing.
        """
        if len(candles) < period:
            return None

        closes = [c.close for c in candles]
        multiplier = 2 / (period + 1)

        # SMA seed
        ema = sum(closes[:period]) / period

        # EMA calculation
        for i in range(period, len(closes)):
            ema = closes[i] * multiplier + ema * (1 - multiplier)

        return round(ema, 4)

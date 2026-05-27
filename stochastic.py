"""
Stochastic Slow Indicator

Calculates %K (slow) and %D from OHLC bar data.
- Raw %K = ((Close - Lowest Low) / (Highest High - Lowest Low)) * 100
- Slow %K = SMA(Raw %K, slowing_period)
- %D = SMA(Slow %K, d_period)
"""

from collections import deque
from typing import Optional, Tuple


class StochasticSlow:
    def __init__(self, k_period: int = 14, d_period: int = 3, slowing: int = 3):
        self.k_period = k_period
        self.d_period = d_period
        self.slowing = slowing

        # Store highs and lows for lookback
        self.highs: deque = deque(maxlen=k_period)
        self.lows: deque = deque(maxlen=k_period)
        self.closes: deque = deque(maxlen=k_period)

        # Raw %K values for slowing SMA
        self.raw_k_values: deque = deque(maxlen=slowing)

        # Slow %K values for %D SMA
        self.slow_k_values: deque = deque(maxlen=d_period)

        self.bar_count = 0

    def update(self, high: float, low: float, close: float) -> Optional[Tuple[float, float]]:
        """
        Feed a new completed 1-min bar.
        Returns (slow_k, d) if enough data, else None.
        """
        self.highs.append(high)
        self.lows.append(low)
        self.closes.append(close)
        self.bar_count += 1

        # Need at least k_period bars for raw %K
        if self.bar_count < self.k_period:
            return None

        # Calculate raw %K
        highest_high = max(self.highs)
        lowest_low = min(self.lows)

        if highest_high == lowest_low:
            raw_k = 50.0  # Flat market, neutral
        else:
            raw_k = ((close - lowest_low) / (highest_high - lowest_low)) * 100.0

        self.raw_k_values.append(raw_k)

        # Need slowing period raw %K values for slow %K
        if len(self.raw_k_values) < self.slowing:
            return None

        # Slow %K = SMA of raw %K over slowing period
        slow_k = sum(self.raw_k_values) / len(self.raw_k_values)
        self.slow_k_values.append(slow_k)

        # Need d_period slow %K values for %D
        if len(self.slow_k_values) < self.d_period:
            return None

        # %D = SMA of slow %K over d_period
        d = sum(self.slow_k_values) / len(self.slow_k_values)

        return (round(slow_k, 4), round(d, 4))

    @property
    def ready(self) -> bool:
        """True if we have enough data to produce signals."""
        return self.bar_count >= (self.k_period + self.slowing + self.d_period - 2)

    def reset(self):
        """Clear all state."""
        self.highs.clear()
        self.lows.clear()
        self.closes.clear()
        self.raw_k_values.clear()
        self.slow_k_values.clear()
        self.bar_count = 0

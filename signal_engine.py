"""
Signal Engine

Detects Stochastic Slow crossovers in overbought/oversold zones.
- Long signal: %K crosses above %D when both are below OVERSOLD (20)
- Short signal: %K crosses below %D when both are above OVERBOUGHT (80)
"""

from enum import Enum
from typing import Optional


class Signal(Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    EXIT_LONG = "EXIT_LONG"
    EXIT_SHORT = "EXIT_SHORT"
    NONE = "NONE"


class SignalEngine:
    def __init__(self, overbought: float = 80, oversold: float = 20):
        self.overbought = overbought
        self.oversold = oversold
        self.prev_k: Optional[float] = None
        self.prev_d: Optional[float] = None

    def evaluate(self, slow_k: float, d: float) -> Signal:
        """
        Given current slow %K and %D, return a signal.
        Must be called once per completed bar with fresh stochastic values.
        """
        signal = Signal.NONE

        if self.prev_k is not None and self.prev_d is not None:
            # Bullish crossover in oversold zone
            prev_k_below_d = self.prev_k <= self.prev_d
            curr_k_above_d = slow_k > d
            in_oversold = self.prev_k < self.oversold and self.prev_d < self.oversold

            if prev_k_below_d and curr_k_above_d and in_oversold:
                signal = Signal.LONG

            # Bearish crossover in overbought zone
            prev_k_above_d = self.prev_k >= self.prev_d
            curr_k_below_d = slow_k < d
            in_overbought = self.prev_k > self.overbought and self.prev_d > self.overbought

            if prev_k_above_d and curr_k_below_d and in_overbought:
                signal = Signal.SHORT

        # Update previous values
        self.prev_k = slow_k
        self.prev_d = d

        return signal

    def reset(self):
        """Clear state."""
        self.prev_k = None
        self.prev_d = None

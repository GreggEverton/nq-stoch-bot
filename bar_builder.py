"""
Bar Builder

Aggregates tick data into 1-minute OHLC bars.
Emits a completed bar at the end of each minute boundary.
"""

import time
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class Bar:
    timestamp: float  # Bar open time (unix)
    open: float = 0.0
    high: float = 0.0
    low: float = float('inf')
    close: float = 0.0
    volume: int = 0
    tick_count: int = 0
    complete: bool = False

    def update(self, price: float, size: int = 1):
        if self.tick_count == 0:
            self.open = price
            self.high = price
            self.low = price
        else:
            self.high = max(self.high, price)
            self.low = min(self.low, price)
        self.close = price
        self.volume += size
        self.tick_count += 1


class BarBuilder:
    def __init__(self, timeframe_seconds: int = 60, on_bar_complete: Optional[Callable[[Bar], None]] = None):
        self.timeframe = timeframe_seconds
        self.on_bar_complete = on_bar_complete
        self.current_bar: Optional[Bar] = None

    def _bar_start_time(self, timestamp: float) -> float:
        """Floor timestamp to the start of its bar period."""
        return (int(timestamp) // self.timeframe) * self.timeframe

    def on_tick(self, price: float, size: int = 1, timestamp: Optional[float] = None):
        """
        Process an incoming tick.
        If the tick belongs to a new bar period, close the current bar and start a new one.
        """
        ts = timestamp if timestamp is not None else time.time()
        bar_time = self._bar_start_time(ts)

        if self.current_bar is None:
            # First tick ever
            self.current_bar = Bar(timestamp=bar_time)
            self.current_bar.update(price, size)
            return

        if bar_time > self.current_bar.timestamp:
            # New bar period — close current bar
            self.current_bar.complete = True
            if self.on_bar_complete:
                self.on_bar_complete(self.current_bar)

            # Start new bar
            self.current_bar = Bar(timestamp=bar_time)

        self.current_bar.update(price, size)

    def flush(self) -> Optional[Bar]:
        """Force-close the current bar (e.g., on shutdown)."""
        if self.current_bar and self.current_bar.tick_count > 0:
            self.current_bar.complete = True
            bar = self.current_bar
            self.current_bar = None
            return bar
        return None

    def reset(self):
        """Clear state."""
        self.current_bar = None

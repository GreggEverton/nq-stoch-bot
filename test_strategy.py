"""
Unit tests for the Stochastic Slow indicator and Signal Engine.
Run: python -m pytest test_strategy.py -v
"""

from stochastic import StochasticSlow
from signal_engine import SignalEngine, Signal
from bar_builder import BarBuilder, Bar
from backtester import Backtester


def test_stochastic_warmup():
    """Stochastic should return None until enough bars are accumulated."""
    stoch = StochasticSlow(k_period=14, d_period=3, slowing=3)

    # Feed 17 bars (need 14 + 3 + 3 - 2 = 18 for first valid output)
    for i in range(17):
        result = stoch.update(high=100.0 + i, low=99.0 + i, close=99.5 + i)
        assert result is None, f"Expected None at bar {i+1}, got {result}"


def test_stochastic_produces_values():
    """After warmup, stochastic should return (k, d) tuple."""
    stoch = StochasticSlow(k_period=14, d_period=3, slowing=3)

    # Feed enough bars with an uptrend
    result = None
    for i in range(25):
        result = stoch.update(high=100.0 + i, low=99.0 + i, close=99.5 + i)

    assert result is not None, "Stochastic should produce values after 25 bars"
    k, d = result
    assert 0 <= k <= 100, f"%K out of range: {k}"
    assert 0 <= d <= 100, f"%D out of range: {d}"


def test_stochastic_oversold():
    """Downtrend should push stochastic into oversold zone."""
    stoch = StochasticSlow(k_period=14, d_period=3, slowing=3)

    # Strong downtrend
    for i in range(25):
        result = stoch.update(high=200.0 - i*2, low=198.0 - i*2, close=198.5 - i*2)

    assert result is not None
    k, d = result
    assert k < 20, f"Expected oversold %K, got {k}"


def test_stochastic_overbought():
    """Uptrend should push stochastic into overbought zone."""
    stoch = StochasticSlow(k_period=14, d_period=3, slowing=3)

    # Strong uptrend
    for i in range(25):
        result = stoch.update(high=100.0 + i*2, low=98.0 + i*2, close=99.5 + i*2)

    assert result is not None
    k, d = result
    assert k > 80, f"Expected overbought %K, got {k}"


def test_signal_long_crossover():
    """Long signal should fire on bullish crossover in oversold zone."""
    engine = SignalEngine(overbought=80, oversold=20)

    # Simulate %K below %D in oversold
    sig = engine.evaluate(slow_k=10.0, d=15.0)  # K < D, both oversold
    assert sig == Signal.NONE  # No crossover yet

    # Now %K crosses above %D
    sig = engine.evaluate(slow_k=16.0, d=15.5)  # K > D, both were oversold
    assert sig == Signal.LONG, f"Expected LONG, got {sig}"


def test_signal_short_crossover():
    """Short signal should fire on bearish crossover in overbought zone."""
    engine = SignalEngine(overbought=80, oversold=20)

    # Simulate %K above %D in overbought
    sig = engine.evaluate(slow_k=90.0, d=85.0)  # K > D, both overbought
    assert sig == Signal.NONE

    # Now %K crosses below %D
    sig = engine.evaluate(slow_k=84.0, d=85.5)  # K < D, both were overbought
    assert sig == Signal.SHORT, f"Expected SHORT, got {sig}"


def test_signal_no_false_crossover():
    """Crossover outside OB/OS zones should NOT produce a signal."""
    engine = SignalEngine(overbought=80, oversold=20)

    # Crossover in neutral zone (50s)
    engine.evaluate(slow_k=48.0, d=50.0)
    sig = engine.evaluate(slow_k=52.0, d=50.0)
    assert sig == Signal.NONE, f"Expected NONE in neutral zone, got {sig}"


def test_bar_builder():
    """Bar builder should emit completed bars at minute boundaries."""
    completed_bars = []

    def on_complete(bar: Bar):
        completed_bars.append(bar)

    builder = BarBuilder(timeframe_seconds=60, on_bar_complete=on_complete)

    # Ticks in first minute (t=0 to t=59)
    builder.on_tick(100.0, 1, timestamp=0.0)
    builder.on_tick(101.0, 1, timestamp=15.0)
    builder.on_tick(99.0, 1, timestamp=30.0)
    builder.on_tick(100.5, 1, timestamp=59.0)
    assert len(completed_bars) == 0, "Bar shouldn't complete yet"

    # First tick of second minute closes first bar
    builder.on_tick(100.8, 1, timestamp=60.0)
    assert len(completed_bars) == 1, "First bar should be complete"

    bar = completed_bars[0]
    assert bar.open == 100.0
    assert bar.high == 101.0
    assert bar.low == 99.0
    assert bar.close == 100.5
    assert bar.tick_count == 4


def test_backtester_applies_commission_and_slippage():
    bars = []

    # Warm-up section: flat-ish bars so stochastic can initialize.
    price = 100.0
    for i in range(20):
        bars.append({
            'timestamp': f'2026-01-01 00:{i:02d}:00',
            'open': price,
            'high': price + 1,
            'low': price - 1,
            'close': price,
        })
        price += 0.1

    # Push overbought, then bearish cross, then decline, then bullish cross.
    scripted = [
        (120, 118, 119), (122, 120, 121), (124, 122, 123),
        (123, 121, 121.5), (121, 119, 119.5), (118, 116, 116.5),
        (116, 114, 114.5), (115, 113, 114.8), (117, 115, 116.9),
    ]
    for idx, (h, l, c) in enumerate(scripted, start=len(bars)):
        bars.append({
            'timestamp': f'2026-01-01 00:{idx:02d}:00',
            'open': c,
            'high': float(h),
            'low': float(l),
            'close': float(c),
        })

    baseline = Backtester(commission_per_side=0.0, slippage_ticks=0.0)
    realistic = Backtester(commission_per_side=2.5, slippage_ticks=1.0, tick_size=0.25)

    res_base = baseline.run(bars)
    res_real = realistic.run(bars)

    assert res_base.total_trades >= 1
    assert res_real.total_trades == res_base.total_trades
    assert res_real.total_pnl < res_base.total_pnl


if __name__ == "__main__":
    test_stochastic_warmup()
    test_stochastic_produces_values()
    test_stochastic_oversold()
    test_stochastic_overbought()
    test_signal_long_crossover()
    test_signal_short_crossover()
    test_signal_no_false_crossover()
    test_bar_builder()
    print("All tests passed ✅")

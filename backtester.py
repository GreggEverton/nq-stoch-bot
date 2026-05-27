"""
NQ Stochastic Slow Backtester

Downloads historical NQ 1-minute data and runs the exact same
Stochastic Slow strategy logic to evaluate performance.

Uses yfinance for free NQ futures data (NQ=F).
"""

import csv
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

# Add parent dir for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from stochastic import StochasticSlow
from signal_engine import SignalEngine, Signal


@dataclass
class Trade:
    entry_time: str
    exit_time: str
    side: str           # LONG or SHORT
    entry_price: float
    exit_price: float
    contracts: int
    pnl: float          # In dollars
    bars_held: int
    entry_k: float
    entry_d: float


@dataclass
class BacktestResult:
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    max_drawdown: float = 0.0
    max_runup: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    avg_bars_held: float = 0.0
    long_trades: int = 0
    short_trades: int = 0
    long_wins: int = 0
    short_wins: int = 0
    start_date: str = ""
    end_date: str = ""
    total_bars: int = 0
    worst_day: Tuple[str, float] = ("", 0.0)
    best_day: Tuple[str, float] = ("", 0.0)
    worst_hour: Tuple[str, float] = ("", 0.0)
    best_hour: Tuple[str, float] = ("", 0.0)
    max_losing_streak: int = 0
    day_pnl: Dict[str, float] = field(default_factory=dict)
    hour_pnl: Dict[str, float] = field(default_factory=dict)
    trades: List[Trade] = field(default_factory=list)


class Backtester:
    POINT_VALUE = 20.0  # E-mini NQ: $20 per point

    def __init__(self, k_period=14, d_period=3, slowing=3,
                 overbought=80, oversold=20, contracts=1,
                 commission_per_side=0.0, slippage_ticks=0.0, tick_size=0.25,
                 fill_mode: str = "next_open", reversal_extra_slippage_ticks: float = 0.0):
        self.k_period = k_period
        self.d_period = d_period
        self.slowing = slowing
        self.overbought = overbought
        self.oversold = oversold
        self.contracts = contracts
        self.commission_per_side = commission_per_side
        self.slippage_ticks = slippage_ticks
        self.tick_size = tick_size
        self.fill_mode = fill_mode
        self.reversal_extra_slippage_ticks = reversal_extra_slippage_ticks

    def _apply_fill_price(self, price: float, side: str, action: str, is_reversal: bool = False) -> float:
        """Apply simple adverse slippage to simulate market-order execution."""
        extra = self.reversal_extra_slippage_ticks if is_reversal else 0.0
        slip = (self.slippage_ticks + extra) * self.tick_size
        if slip <= 0:
            return price

        side = side.upper()
        action = action.upper()

        if action == "ENTER":
            return price + slip if side == "LONG" else price - slip
        return price - slip if side == "LONG" else price + slip

    def _signal_fill_reference(self, current_bar: dict, next_bar: Optional[dict]) -> Optional[dict]:
        if self.fill_mode == "signal_close":
            return current_bar
        return next_bar

    def _net_pnl(self, gross_pnl: float) -> float:
        round_trip_cost = (self.commission_per_side * 2.0) * self.contracts
        return gross_pnl - round_trip_cost

    def run(self, bars: List[dict]) -> BacktestResult:
        """
        Run backtest on OHLC bar data.
        Each bar: {'timestamp': str, 'open': float, 'high': float, 'low': float, 'close': float}
        """
        stoch = StochasticSlow(self.k_period, self.d_period, self.slowing)
        engine = SignalEngine(self.overbought, self.oversold)
        result = BacktestResult()
        result.total_bars = len(bars)

        if not bars:
            return result

        result.start_date = bars[0]['timestamp']
        result.end_date = bars[-1]['timestamp']

        # Position tracking
        position = None        # "LONG" or "SHORT" or None
        entry_price = 0.0
        entry_time = ""
        entry_bar_idx = 0
        entry_k = 0.0
        entry_d = 0.0

        # Equity tracking for drawdown
        equity_curve = [0.0]

        for i, bar in enumerate(bars):
            next_bar = bars[i + 1] if i + 1 < len(bars) else None
            stoch_result = stoch.update(bar['high'], bar['low'], bar['close'])
            if stoch_result is None:
                continue

            slow_k, d = stoch_result
            sig = engine.evaluate(slow_k, d)

            # Process signals
            if sig == Signal.LONG:
                fill_bar = self._signal_fill_reference(bar, next_bar)
                if fill_bar is None:
                    continue

                # Close short if open
                if position == "SHORT":
                    exit_price = self._apply_fill_price(fill_bar['open'], "SHORT", "EXIT", is_reversal=True)
                    gross_pnl = (entry_price - exit_price) * self.POINT_VALUE * self.contracts
                    pnl = self._net_pnl(gross_pnl)
                    trade = Trade(
                        entry_time=entry_time, exit_time=fill_bar['timestamp'],
                        side="SHORT", entry_price=entry_price, exit_price=exit_price,
                        contracts=self.contracts, pnl=pnl,
                        bars_held=(i + 1) - entry_bar_idx,
                        entry_k=entry_k, entry_d=entry_d,
                    )
                    result.trades.append(trade)
                    equity_curve.append(equity_curve[-1] + pnl)

                # Enter long
                position = "LONG"
                entry_price = self._apply_fill_price(fill_bar['open'], "LONG", "ENTER", is_reversal=(trade.side == 'SHORT' if 'trade' in locals() else False))
                entry_time = fill_bar['timestamp']
                entry_bar_idx = i + (0 if self.fill_mode == "signal_close" else 1)
                entry_k = slow_k
                entry_d = d

            elif sig == Signal.SHORT:
                fill_bar = self._signal_fill_reference(bar, next_bar)
                if fill_bar is None:
                    continue

                # Close long if open
                if position == "LONG":
                    exit_price = self._apply_fill_price(fill_bar['open'], "LONG", "EXIT", is_reversal=True)
                    gross_pnl = (exit_price - entry_price) * self.POINT_VALUE * self.contracts
                    pnl = self._net_pnl(gross_pnl)
                    trade = Trade(
                        entry_time=entry_time, exit_time=fill_bar['timestamp'],
                        side="LONG", entry_price=entry_price, exit_price=exit_price,
                        contracts=self.contracts, pnl=pnl,
                        bars_held=(i + 1) - entry_bar_idx,
                        entry_k=entry_k, entry_d=entry_d,
                    )
                    result.trades.append(trade)
                    equity_curve.append(equity_curve[-1] + pnl)

                # Enter short
                position = "SHORT"
                entry_price = self._apply_fill_price(fill_bar['open'], "SHORT", "ENTER", is_reversal=(trade.side == 'LONG' if 'trade' in locals() else False))
                entry_time = fill_bar['timestamp']
                entry_bar_idx = i + (0 if self.fill_mode == "signal_close" else 1)
                entry_k = slow_k
                entry_d = d

        # Close any open position at end
        if position == "LONG":
            exit_price = self._apply_fill_price(bars[-1]['close'], "LONG", "EXIT")
            gross_pnl = (exit_price - entry_price) * self.POINT_VALUE * self.contracts
            pnl = self._net_pnl(gross_pnl)
            result.trades.append(Trade(
                entry_time=entry_time, exit_time=bars[-1]['timestamp'],
                side="LONG", entry_price=entry_price, exit_price=exit_price,
                contracts=self.contracts, pnl=pnl,
                bars_held=len(bars) - 1 - entry_bar_idx,
                entry_k=entry_k, entry_d=entry_d,
            ))
            equity_curve.append(equity_curve[-1] + pnl)
        elif position == "SHORT":
            exit_price = self._apply_fill_price(bars[-1]['close'], "SHORT", "EXIT")
            gross_pnl = (entry_price - exit_price) * self.POINT_VALUE * self.contracts
            pnl = self._net_pnl(gross_pnl)
            result.trades.append(Trade(
                entry_time=entry_time, exit_time=bars[-1]['timestamp'],
                side="SHORT", entry_price=entry_price, exit_price=exit_price,
                contracts=self.contracts, pnl=pnl,
                bars_held=len(bars) - 1 - entry_bar_idx,
                entry_k=entry_k, entry_d=entry_d,
            ))
            equity_curve.append(equity_curve[-1] + pnl)

        # Calculate stats
        self._calculate_stats(result, equity_curve)
        return result

    def _calculate_stats(self, result: BacktestResult, equity_curve: List[float]):
        trades = result.trades
        result.total_trades = len(trades)

        if not trades:
            return

        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]

        result.winning_trades = len(wins)
        result.losing_trades = len(losses)
        result.total_pnl = sum(t.pnl for t in trades)
        result.win_rate = len(wins) / len(trades) * 100 if trades else 0

        result.avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0
        result.avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0
        result.largest_win = max((t.pnl for t in trades), default=0)
        result.largest_loss = min((t.pnl for t in trades), default=0)
        result.avg_bars_held = sum(t.bars_held for t in trades) / len(trades)

        total_wins = sum(t.pnl for t in wins)
        total_losses = abs(sum(t.pnl for t in losses))
        result.profit_factor = total_wins / total_losses if total_losses > 0 else float('inf')

        result.long_trades = len([t for t in trades if t.side == "LONG"])
        result.short_trades = len([t for t in trades if t.side == "SHORT"])
        result.long_wins = len([t for t in trades if t.side == "LONG" and t.pnl > 0])
        result.short_wins = len([t for t in trades if t.side == "SHORT" and t.pnl > 0])

        day_pnl = defaultdict(float)
        hour_pnl = defaultdict(float)
        losing_streak = 0
        max_losing_streak = 0
        for t in trades:
            dt = datetime.fromisoformat(t.exit_time)
            day_key = dt.date().isoformat()
            hour_key = dt.strftime("%H:00")
            day_pnl[day_key] += t.pnl
            hour_pnl[hour_key] += t.pnl
            if t.pnl <= 0:
                losing_streak += 1
                max_losing_streak = max(max_losing_streak, losing_streak)
            else:
                losing_streak = 0

        result.day_pnl = dict(sorted(day_pnl.items()))
        result.hour_pnl = dict(sorted(hour_pnl.items()))
        if result.day_pnl:
            result.worst_day = min(result.day_pnl.items(), key=lambda x: x[1])
            result.best_day = max(result.day_pnl.items(), key=lambda x: x[1])
        if result.hour_pnl:
            result.worst_hour = min(result.hour_pnl.items(), key=lambda x: x[1])
            result.best_hour = max(result.hour_pnl.items(), key=lambda x: x[1])
        result.max_losing_streak = max_losing_streak

        # Max drawdown from equity curve
        peak = 0.0
        for eq in equity_curve:
            if eq > peak:
                peak = eq
            dd = peak - eq
            if dd > result.max_drawdown:
                result.max_drawdown = dd
        result.max_runup = max(equity_curve) if equity_curve else 0


def download_nq_data(days=60) -> List[dict]:
    """Download NQ 1-minute data via yfinance."""
    try:
        import yfinance as yf
    except ImportError:
        print("Installing yfinance...")
        import subprocess
        subprocess.check_call([sys.executable, "-m", "pip", "install", "yfinance", "-q"])
        import yfinance as yf

    print(f"Downloading NQ 1-min data (last {days} days)...")

    # yfinance limits 1m data to 7 days per request, 30 days max
    # We'll pull in 7-day chunks
    all_bars = []
    end = datetime.now()
    max_days = min(days, 30)  # yfinance 1m limit

    # Pull in 7-day chunks
    chunks = max_days // 7 + (1 if max_days % 7 else 0)
    for i in range(chunks):
        chunk_end = end - timedelta(days=i * 7)
        chunk_start = chunk_end - timedelta(days=7)

        ticker = yf.Ticker("NQ=F")
        df = ticker.history(start=chunk_start.strftime("%Y-%m-%d"),
                           end=chunk_end.strftime("%Y-%m-%d"),
                           interval="1m")

        if df.empty:
            continue

        for idx, row in df.iterrows():
            all_bars.append({
                'timestamp': str(idx),
                'open': float(row['Open']),
                'high': float(row['High']),
                'low': float(row['Low']),
                'close': float(row['Close']),
                'volume': int(row['Volume']),
            })

    # Sort by timestamp
    all_bars.sort(key=lambda x: x['timestamp'])

    # Remove duplicates
    seen = set()
    unique_bars = []
    for bar in all_bars:
        if bar['timestamp'] not in seen:
            seen.add(bar['timestamp'])
            unique_bars.append(bar)

    print(f"Downloaded {len(unique_bars)} bars")
    return unique_bars


def format_report(result: BacktestResult) -> str:
    """Format backtest results as a readable report."""
    lines = [
        "=" * 60,
        "  NQ STOCHASTIC SLOW — BACKTEST REPORT",
        "=" * 60,
        f"  Period:         {result.start_date[:10]} → {result.end_date[:10]}",
        f"  Total Bars:     {result.total_bars:,}",
        f"  Strategy:       Stoch Slow (14,3,3) OB/OS 80/20",
        f"  Slippage:       simulated in fills",
        f"  Costs:          net of configured commissions",
        "",
        "─── PERFORMANCE ───",
        f"  Total PnL:      ${result.total_pnl:,.2f}",
        f"  Total Trades:   {result.total_trades}",
        f"  Win Rate:       {result.win_rate:.1f}%",
        f"  Profit Factor:  {result.profit_factor:.2f}",
        "",
        f"  Avg Win:        ${result.avg_win:,.2f}",
        f"  Avg Loss:       ${result.avg_loss:,.2f}",
        f"  Largest Win:    ${result.largest_win:,.2f}",
        f"  Largest Loss:   ${result.largest_loss:,.2f}",
        "",
        f"  Max Drawdown:   ${result.max_drawdown:,.2f}",
        f"  Max Runup:      ${result.max_runup:,.2f}",
        f"  Avg Bars Held:  {result.avg_bars_held:.1f}",
        f"  Worst Day:      {result.worst_day[0]} ${result.worst_day[1]:,.2f}" if result.worst_day[0] else "  Worst Day:      n/a",
        f"  Best Day:       {result.best_day[0]} ${result.best_day[1]:,.2f}" if result.best_day[0] else "  Best Day:       n/a",
        f"  Worst Hour:     {result.worst_hour[0]} ${result.worst_hour[1]:,.2f}" if result.worst_hour[0] else "  Worst Hour:     n/a",
        f"  Max Lose Streak:{result.max_losing_streak}",
        "",
        "─── BREAKDOWN ───",
        f"  Long Trades:    {result.long_trades} ({result.long_wins} wins)",
        f"  Short Trades:   {result.short_trades} ({result.short_wins} wins)",
        f"  Winners:        {result.winning_trades}",
        f"  Losers:         {result.losing_trades}",
        "=" * 60,
    ]
    return "\n".join(lines)


def save_trades_csv(trades: List[Trade], filepath: str):
    """Save trade list to CSV."""
    with open(filepath, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['entry_time', 'exit_time', 'side', 'entry_price',
                         'exit_price', 'contracts', 'pnl', 'bars_held',
                         'entry_k', 'entry_d'])
        for t in trades:
            writer.writerow([t.entry_time, t.exit_time, t.side, f"{t.entry_price:.2f}",
                            f"{t.exit_price:.2f}", t.contracts, f"{t.pnl:.2f}",
                            t.bars_held, f"{t.entry_k:.2f}", f"{t.entry_d:.2f}"])


if __name__ == "__main__":
    # Download data
    bars = download_nq_data(days=30)

    if not bars:
        print("No data downloaded. Check your internet connection.")
        sys.exit(1)

    # Run backtest
    try:
        import config
        commission_per_side = getattr(config, "BACKTEST_COMMISSION_PER_SIDE", 0.0)
        slippage_ticks = getattr(config, "BACKTEST_SLIPPAGE_TICKS", 0.0)
        tick_size = getattr(config, "TICK_SIZE", 0.25)
    except Exception:
        commission_per_side = 0.0
        slippage_ticks = 0.0
        tick_size = 0.25

    bt = Backtester(k_period=14, d_period=3, slowing=3,
                    overbought=80, oversold=20, contracts=1,
                    commission_per_side=commission_per_side,
                    slippage_ticks=slippage_ticks,
                    tick_size=tick_size)
    result = bt.run(bars)

    # Print report
    report = format_report(result)
    print(report)

    # Save trades
    output_dir = os.path.dirname(os.path.abspath(__file__))
    trades_path = os.path.join(output_dir, "backtest_trades.csv")
    save_trades_csv(result.trades, trades_path)
    print(f"\nTrade log saved to: {trades_path}")

    # Save report
    report_path = os.path.join(output_dir, "backtest_report.txt")
    with open(report_path, 'w') as f:
        f.write(report)
    print(f"Report saved to: {report_path}")

    # Save equity curve data
    equity_path = os.path.join(output_dir, "backtest_equity.json")
    equity = [0.0]
    for t in result.trades:
        equity.append(equity[-1] + t.pnl)
    with open(equity_path, 'w') as f:
        json.dump({"equity": equity, "trades": len(result.trades)}, f)
    print(f"Equity curve saved to: {equity_path}")

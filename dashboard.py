"""
NQ Stochastic Slow Bot — Live Monitoring Dashboard

Terminal-based real-time dashboard showing:
- Current position & P&L
- Stochastic values
- Recent signals
- Trade history
- Connection status

Uses curses for terminal UI.
"""

import asyncio
import curses
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


class Dashboard:
    """Terminal dashboard for the trading bot."""

    def __init__(self, bot):
        self.bot = bot
        self.running = False
        self.signal_history = []  # Last N signals
        self.max_signals = 20

    def add_signal(self, signal_type: str, price: float, k: float, d: float):
        """Record a signal for display."""
        self.signal_history.append({
            "time": datetime.utcnow().strftime("%H:%M:%S"),
            "signal": signal_type,
            "price": price,
            "k": k,
            "d": d,
        })
        if len(self.signal_history) > self.max_signals:
            self.signal_history.pop(0)

    async def run(self, stdscr):
        """Main dashboard loop."""
        self.running = True
        curses.curs_set(0)
        curses.start_color()
        curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
        curses.init_pair(2, curses.COLOR_RED, curses.COLOR_BLACK)
        curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        curses.init_pair(4, curses.COLOR_CYAN, curses.COLOR_BLACK)
        curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_BLACK)

        GREEN = curses.color_pair(1)
        RED = curses.color_pair(2)
        YELLOW = curses.color_pair(3)
        CYAN = curses.color_pair(4)
        WHITE = curses.color_pair(5)

        stdscr.nodelay(True)

        while self.running:
            try:
                stdscr.clear()
                height, width = stdscr.getmaxyx()

                # Header
                header = " NQ STOCHASTIC SLOW BOT — LIVE DASHBOARD "
                stdscr.addstr(0, max(0, (width - len(header)) // 2), header, CYAN | curses.A_BOLD)
                stdscr.addstr(1, 0, "─" * min(width - 1, 60), CYAN)

                # Connection status
                status = self.bot.rithmic.connected if hasattr(self.bot, 'rithmic') else False
                status_str = "● CONNECTED" if status else "○ DISCONNECTED"
                status_color = GREEN if status else RED
                stdscr.addstr(2, 2, f"Status: {status_str}", status_color)
                stdscr.addstr(2, 35, f"Time: {datetime.utcnow().strftime('%H:%M:%S UTC')}", WHITE)

                # Position info
                stdscr.addstr(4, 2, "── POSITION ──", YELLOW | curses.A_BOLD)
                om = self.bot.order_manager
                pos = om.position.value
                pos_color = GREEN if pos == "LONG" else RED if pos == "SHORT" else WHITE
                stdscr.addstr(5, 2, f"  Position:    {pos}", pos_color | curses.A_BOLD)
                stdscr.addstr(6, 2, f"  Entry:       {om.entry_price or 'N/A'}", WHITE)
                stdscr.addstr(7, 2, f"  Last Price:  {self.bot.last_price:.2f}", WHITE)

                # Unrealized P&L
                if om.entry_price and pos != "FLAT":
                    if pos == "LONG":
                        upnl = (self.bot.last_price - om.entry_price) * 20.0
                    else:
                        upnl = (om.entry_price - self.bot.last_price) * 20.0
                    pnl_color = GREEN if upnl >= 0 else RED
                    stdscr.addstr(8, 2, f"  Unreal P&L:  ${upnl:,.2f}", pnl_color)
                else:
                    stdscr.addstr(8, 2, f"  Unreal P&L:  $0.00", WHITE)

                # Stochastic values
                stdscr.addstr(10, 2, "── STOCHASTIC ──", YELLOW | curses.A_BOLD)
                stoch = self.bot.stochastic
                if stoch.ready and len(stoch.slow_k_values) > 0:
                    k_val = stoch.slow_k_values[-1]
                    d_val = sum(list(stoch.slow_k_values)[-stoch.d_period:]) / min(len(stoch.slow_k_values), stoch.d_period)
                    k_color = RED if k_val > 80 else GREEN if k_val < 20 else WHITE
                    d_color = RED if d_val > 80 else GREEN if d_val < 20 else WHITE

                    # Visual bar for %K
                    bar_width = 30
                    k_bar = int(k_val / 100 * bar_width)
                    d_bar = int(d_val / 100 * bar_width)

                    stdscr.addstr(11, 2, f"  %K: {k_val:6.2f} ", k_color)
                    stdscr.addstr(11, 18, "█" * k_bar + "░" * (bar_width - k_bar), k_color)
                    stdscr.addstr(12, 2, f"  %D: {d_val:6.2f} ", d_color)
                    stdscr.addstr(12, 18, "█" * d_bar + "░" * (bar_width - d_bar), d_color)
                    stdscr.addstr(13, 2, f"  Zone: ", WHITE)
                    if k_val > 80:
                        stdscr.addstr(13, 10, "OVERBOUGHT", RED | curses.A_BOLD)
                    elif k_val < 20:
                        stdscr.addstr(13, 10, "OVERSOLD", GREEN | curses.A_BOLD)
                    else:
                        stdscr.addstr(13, 10, "NEUTRAL", WHITE)
                else:
                    stdscr.addstr(11, 2, f"  Warming up... ({stoch.bar_count} bars)", YELLOW)

                # Stats
                stdscr.addstr(15, 2, "── STATS ──", YELLOW | curses.A_BOLD)
                stdscr.addstr(16, 2, f"  Bars:    {self.bot.bars_processed}", WHITE)
                stdscr.addstr(17, 2, f"  Trades:  {om.trade_count}", WHITE)

                # Signal history
                stdscr.addstr(19, 2, "── RECENT SIGNALS ──", YELLOW | curses.A_BOLD)
                for i, sig in enumerate(reversed(self.signal_history[-8:])):
                    if 20 + i >= height - 1:
                        break
                    sig_color = GREEN if sig['signal'] == 'LONG' else RED
                    stdscr.addstr(20 + i, 2,
                                  f"  {sig['time']}  {sig['signal']:5s}  "
                                  f"@ {sig['price']:.2f}  K={sig['k']:.1f} D={sig['d']:.1f}",
                                  sig_color)

                # Footer
                if height > 29:
                    stdscr.addstr(height - 2, 0, "─" * min(width - 1, 60), CYAN)
                    stdscr.addstr(height - 1, 2, "Press 'q' to quit | 'f' to flatten", WHITE)

                stdscr.refresh()

                # Check for keypress
                key = stdscr.getch()
                if key == ord('q'):
                    self.running = False
                elif key == ord('f'):
                    # Emergency flatten
                    await self.bot.order_manager.flatten(self.bot.last_price, "manual_dashboard")

                await asyncio.sleep(0.5)

            except curses.error:
                pass
            except Exception as e:
                self.running = False
                raise


def start_dashboard(bot):
    """Launch the dashboard in the terminal."""
    dashboard = Dashboard(bot)

    async def _run():
        await curses.wrapper(dashboard.run)

    return dashboard

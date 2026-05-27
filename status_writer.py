"""
Status Writer

Periodically writes bot state to status.json for the web dashboard.
"""

import asyncio
import json
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)


class StatusWriter:
    """Writes bot status to JSON file for dashboard consumption."""

    def __init__(self, bot, output_path: str = "status.json", interval: float = 1.0):
        self.bot = bot
        self.output_path = output_path
        self.interval = interval
        self.signals = []  # Recent signals for dashboard
        self.max_signals = 50

    def add_signal(self, signal_type: str, price: float, k: float, d: float):
        self.signals.append({
            "time": datetime.utcnow().strftime("%H:%M:%S"),
            "signal": signal_type,
            "price": price,
            "k": k,
            "d": d,
        })
        if len(self.signals) > self.max_signals:
            self.signals = self.signals[-self.max_signals:]

    def _get_status(self) -> dict:
        om = self.bot.order_manager
        pos = om.position.value

        # Calculate unrealized P&L
        upnl = 0.0
        if om.entry_price and pos != "FLAT":
            if pos == "LONG":
                upnl = (self.bot.last_price - om.entry_price) * 20.0
            else:
                upnl = (om.entry_price - self.bot.last_price) * 20.0

        # Get stochastic values
        stoch = self.bot.stochastic
        k_val = 50.0
        d_val = 50.0
        if stoch.ready and len(stoch.slow_k_values) > 0:
            k_val = stoch.slow_k_values[-1]
            d_vals = list(stoch.slow_k_values)[-stoch.d_period:]
            d_val = sum(d_vals) / len(d_vals) if d_vals else 50.0

        return {
            "connected": self.bot.rithmic.connected if hasattr(self.bot, 'rithmic') else False,
            "position": pos,
            "entry_price": om.entry_price,
            "last_price": self.bot.last_price,
            "unrealized_pnl": upnl,
            "k": k_val,
            "d": d_val,
            "bars": self.bot.bars_processed,
            "trades": om.trade_count,
            "signals": self.signals[-20:],
            "timestamp": datetime.utcnow().isoformat(),
        }

    async def run(self):
        """Periodically write status to file."""
        while self.bot.running:
            try:
                status = self._get_status()
                # Atomic write
                tmp_path = self.output_path + ".tmp"
                with open(tmp_path, 'w') as f:
                    json.dump(status, f)
                os.replace(tmp_path, self.output_path)
            except Exception as e:
                logger.debug(f"Status write error: {e}")

            await asyncio.sleep(self.interval)

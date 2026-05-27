"""
NQ Stochastic Slow Bot — Trade Alerting

Sends trade notifications via webhook to OpenClaw,
which routes them to your connected channels (webchat, WhatsApp, Telegram, etc.)

Configure ALERT_WEBHOOK_URL to your OpenClaw webhook endpoint.
"""

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

# Alert configuration
ALERT_WEBHOOK_URL = os.environ.get("ALERT_WEBHOOK_URL", "")
ALERT_ENABLED = True


class TradeAlerter:
    """Sends trade alerts via HTTP webhook or writes to a file for OpenClaw to pick up."""

    def __init__(self, alert_file: str = "alerts.jsonl"):
        self.alert_file = alert_file
        self.alerts_sent = 0

    def _format_trade_alert(self, action: str, side: str, price: float,
                            contracts: int, pnl: Optional[float] = None,
                            k: float = 0, d: float = 0) -> str:
        """Format a human-readable trade alert message."""
        emoji = "🟢" if side == "LONG" else "🔴" if side == "SHORT" else "⚪"
        now = datetime.utcnow().strftime("%H:%M:%S UTC")

        if action == "ENTER":
            msg = (f"{emoji} **{action} {side}** — NQ @ {price:.2f}\n"
                   f"Contracts: {contracts} | %K={k:.1f} %D={d:.1f}\n"
                   f"Time: {now}")
        elif action == "FLATTEN":
            pnl_emoji = "✅" if pnl and pnl > 0 else "❌"
            msg = (f"{pnl_emoji} **{action} {side}** — NQ @ {price:.2f}\n"
                   f"P&L: ${pnl:,.2f} | Contracts: {contracts}\n"
                   f"Time: {now}")
        elif action == "REVERSE":
            msg = (f"🔄 **REVERSE to {side}** — NQ @ {price:.2f}\n"
                   f"Contracts: {contracts} | %K={k:.1f} %D={d:.1f}\n"
                   f"Time: {now}")
        else:
            msg = f"📊 {action} — NQ @ {price:.2f} | {now}"

        return msg

    async def send_alert(self, action: str, side: str, price: float,
                         contracts: int, pnl: Optional[float] = None,
                         k: float = 0, d: float = 0):
        """Send an alert. Tries webhook first, falls back to file."""
        if not ALERT_ENABLED:
            return

        message = self._format_trade_alert(action, side, price, contracts, pnl, k, d)
        logger.info(f"Alert: {message}")

        # Write to alerts file (OpenClaw can watch this)
        alert_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "action": action,
            "side": side,
            "price": price,
            "contracts": contracts,
            "pnl": pnl,
            "k": k,
            "d": d,
            "message": message,
        }

        try:
            with open(self.alert_file, 'a') as f:
                f.write(json.dumps(alert_data) + "\n")
            self.alerts_sent += 1
        except Exception as e:
            logger.error(f"Failed to write alert: {e}")

        # Try webhook if configured
        if ALERT_WEBHOOK_URL:
            await self._send_webhook(message, alert_data)

    async def _send_webhook(self, message: str, data: dict):
        """Send alert via HTTP webhook."""
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                payload = {"text": message, "data": data}
                async with session.post(ALERT_WEBHOOK_URL, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        logger.debug("Webhook alert sent successfully")
                    else:
                        logger.warning(f"Webhook returned status {resp.status}")
        except ImportError:
            logger.debug("aiohttp not installed — webhook alerts disabled")
        except Exception as e:
            logger.warning(f"Webhook alert failed: {e}")

    async def send_startup_alert(self):
        """Send bot startup notification."""
        message = ("🤖 **NQ Stoch Bot Started**\n"
                   f"Strategy: Stochastic Slow (14,3,3)\n"
                   f"Instrument: NQ (E-mini Nasdaq)\n"
                   f"Contracts: 1\n"
                   f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}")
        alert_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "action": "STARTUP",
            "message": message,
        }
        try:
            with open(self.alert_file, 'a') as f:
                f.write(json.dumps(alert_data) + "\n")
        except Exception as e:
            logger.error(f"Failed to write startup alert: {e}")

        if ALERT_WEBHOOK_URL:
            await self._send_webhook(message, alert_data)

    async def send_shutdown_alert(self, trades: int, position: str):
        """Send bot shutdown notification."""
        message = (f"🛑 **NQ Stoch Bot Stopped**\n"
                   f"Total trades this session: {trades}\n"
                   f"Final position: {position}\n"
                   f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}")
        alert_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "action": "SHUTDOWN",
            "trades": trades,
            "position": position,
            "message": message,
        }
        try:
            with open(self.alert_file, 'a') as f:
                f.write(json.dumps(alert_data) + "\n")
        except Exception as e:
            logger.error(f"Failed to write shutdown alert: {e}")

        if ALERT_WEBHOOK_URL:
            await self._send_webhook(message, alert_data)

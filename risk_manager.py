"""
Risk Manager

Enforces safety guardrails on live trading:
- Daily loss limit
- Max trades per day
- Per-trade stop loss (ticks)
- Per-trade take profit (ticks)
- Max position hold time

All limits are opt-in via config. When a limit is hit, the bot flattens and
stops trading for the rest of the session (or until manually reset).
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


class RiskManager:
    def __init__(
        self,
        max_daily_loss: float = 0.0,
        max_daily_trades: int = 0,
        stop_loss_ticks: int = 0,
        take_profit_ticks: int = 0,
        max_hold_minutes: int = 0,
        tick_value: float = 5.0,
        point_value: float = 20.0,
        contracts: int = 1,
    ):
        # Config (0 = disabled)
        self.max_daily_loss = max_daily_loss
        self.max_daily_trades = max_daily_trades
        self.stop_loss_ticks = stop_loss_ticks
        self.take_profit_ticks = take_profit_ticks
        self.max_hold_minutes = max_hold_minutes
        self.tick_value = tick_value
        self.point_value = point_value
        self.contracts = contracts

        # State
        self.daily_pnl = 0.0
        self.daily_trade_count = 0
        self.halted = False
        self.halt_reason: Optional[str] = None
        self._session_date: Optional[str] = None

    def _check_new_day(self):
        today = datetime.utcnow().strftime("%Y-%m-%d")
        if self._session_date != today:
            self._session_date = today
            self.daily_pnl = 0.0
            self.daily_trade_count = 0
            self.halted = False
            self.halt_reason = None
            logger.info(f"Risk manager: new trading day {today}")

    def record_trade(self, pnl: float):
        """Record a completed trade's PnL."""
        self._check_new_day()
        self.daily_pnl += pnl
        self.daily_trade_count += 1

        # Check daily loss limit
        if self.max_daily_loss > 0 and self.daily_pnl <= -self.max_daily_loss:
            self.halted = True
            self.halt_reason = f"Daily loss limit hit: ${self.daily_pnl:.2f} (limit: -${self.max_daily_loss:.2f})"
            logger.warning(f"🛑 RISK HALT: {self.halt_reason}")

        # Check max trades
        if self.max_daily_trades > 0 and self.daily_trade_count >= self.max_daily_trades:
            self.halted = True
            self.halt_reason = f"Max daily trades reached: {self.daily_trade_count}"
            logger.warning(f"🛑 RISK HALT: {self.halt_reason}")

    def allow_new_entry(self) -> bool:
        """Should the bot be allowed to enter a new position?"""
        self._check_new_day()
        if self.halted:
            return False
        return True

    def check_stop_loss(self, entry_price: float, current_price: float, side: str) -> bool:
        """Returns True if stop loss is triggered."""
        if self.stop_loss_ticks <= 0:
            return False

        stop_distance = self.stop_loss_ticks * (self.tick_value / self.point_value)  # in points

        if side == "LONG":
            return current_price <= (entry_price - stop_distance)
        elif side == "SHORT":
            return current_price >= (entry_price + stop_distance)
        return False

    def check_take_profit(self, entry_price: float, current_price: float, side: str) -> bool:
        """Returns True if take profit is triggered."""
        if self.take_profit_ticks <= 0:
            return False

        tp_distance = self.take_profit_ticks * (self.tick_value / self.point_value)

        if side == "LONG":
            return current_price >= (entry_price + tp_distance)
        elif side == "SHORT":
            return current_price <= (entry_price - tp_distance)
        return False

    def check_max_hold(self, entry_time: Optional[datetime]) -> bool:
        """Returns True if position has been held too long."""
        if self.max_hold_minutes <= 0 or entry_time is None:
            return False
        elapsed = (datetime.utcnow() - entry_time).total_seconds() / 60.0
        return elapsed >= self.max_hold_minutes

    def reset(self):
        """Manual reset (e.g. operator override)."""
        self.halted = False
        self.halt_reason = None
        logger.info("Risk manager manually reset")

    @property
    def status(self) -> dict:
        return {
            "halted": self.halted,
            "halt_reason": self.halt_reason,
            "daily_pnl": self.daily_pnl,
            "daily_trades": self.daily_trade_count,
            "max_daily_loss": self.max_daily_loss,
            "max_daily_trades": self.max_daily_trades,
            "stop_loss_ticks": self.stop_loss_ticks,
            "take_profit_ticks": self.take_profit_ticks,
        }

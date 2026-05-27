"""
Order Manager

Tracks position state and submits orders via Rithmic.
- Flat → Long or Short on signal
- Long → reverses to Short on short signal (flatten + enter short)
- Short → reverses to Long on long signal (flatten + enter long)
"""

import logging
import os
from enum import Enum
from typing import Optional
from datetime import datetime

from sheets_logger import SheetsTradeLogger

logger = logging.getLogger(__name__)


class Position(Enum):
    FLAT = "FLAT"
    LONG = "LONG"
    SHORT = "SHORT"


class OrderManager:
    def __init__(
        self,
        contracts: int = 1,
        trade_log_file: str = "trades.csv",
        enable_sheets_logging: bool = True,
        sheets_spreadsheet_id: Optional[str] = None,
        sheets_connection_id: Optional[str] = None,
    ):
        self.contracts = contracts
        self.position = Position.FLAT
        self.entry_price: Optional[float] = None
        self.entry_time: Optional[datetime] = None
        self.trade_count = 0
        self.trade_log_file = trade_log_file
        self.rithmic_client = None  # Set externally
        self.enable_sheets_logging = enable_sheets_logging

        # Google Sheets logging (optional)
        self.sheets_logger = SheetsTradeLogger(
            spreadsheet_id=sheets_spreadsheet_id or os.getenv("SHEETS_SPREADSHEET_ID", ""),
            connection_id=sheets_connection_id or os.getenv("SHEETS_CONNECTION_ID", ""),
        )

        # Initialize trade log
        self._init_trade_log()

    def _init_trade_log(self):
        try:
            with open(self.trade_log_file, 'x') as f:
                f.write("timestamp,signal,action,side,contracts,price,pnl,position_after\n")
        except FileExistsError:
            pass

    def _log_trade(self, signal: str, action: str, side: str, price: float,
                   pnl: float = 0.0, position_after: str = ""):
        with open(self.trade_log_file, 'a') as f:
            f.write(f"{datetime.utcnow().isoformat()},{signal},{action},{side},"
                    f"{self.contracts},{price},{pnl:.2f},{position_after}\n")

    def _append_sheet_trade(self, **kwargs):
        if not self.enable_sheets_logging:
            return False
        return self.sheets_logger.append_trade(**kwargs)

    def set_rithmic_client(self, client):
        self.rithmic_client = client

    async def submit_market_order(self, side: str, contracts: int):
        """Submit a market order via Rithmic."""
        if self.rithmic_client is None:
            logger.error("Rithmic client not connected — cannot submit order")
            return False

        try:
            order_id = await self.rithmic_client.place_market_order(
                side=side,
                quantity=contracts
            )
            logger.info(f"Order submitted: {side} {contracts} @ MARKET — order_id={order_id}")
            return True
        except Exception as e:
            logger.error(f"Order submission failed: {e}")
            return False

    async def on_signal(self, signal_type: str, current_price: float):
        """
        Process a signal from the signal engine.
        signal_type: "LONG" or "SHORT"
        """
        now = datetime.utcnow()

        if signal_type == "LONG":
            if self.position == Position.LONG:
                logger.debug("Already long — ignoring long signal")
                return

            if self.position == Position.SHORT:
                # Flatten short first
                pnl = (self.entry_price - current_price) * 20.0 * self.contracts  # NQ = $20/point
                logger.info(f"FLATTEN SHORT @ ~{current_price} | PnL: ${pnl:.2f}")
                await self.submit_market_order("BUY", self.contracts)
                self._log_trade("LONG", "FLATTEN", "BUY", current_price, pnl, "FLAT")
                self._append_sheet_trade(
                    timestamp=now,
                    symbol="NQ",
                    contract="NQ",
                    direction="SHORT",
                    action="FLATTEN",
                    entry_price=self.entry_price,
                    exit_price=current_price,
                    size=self.contracts,
                    pnl=pnl,
                    notes="Bot exit on opposing LONG signal",
                )
                self.trade_count += 1

            # Enter long
            logger.info(f"ENTER LONG {self.contracts} NQ @ ~{current_price}")
            success = await self.submit_market_order("BUY", self.contracts)
            if success:
                self.position = Position.LONG
                self.entry_price = current_price
                self.entry_time = now
                self._log_trade("LONG", "ENTER", "BUY", current_price, 0.0, "LONG")
                self._append_sheet_trade(
                    timestamp=now,
                    symbol="NQ",
                    contract="NQ",
                    direction="LONG",
                    action="ENTER",
                    entry_price=current_price,
                    exit_price=None,
                    size=self.contracts,
                    pnl=0.0,
                    notes="Bot entry on LONG signal",
                )
                self.trade_count += 1

        elif signal_type == "SHORT":
            if self.position == Position.SHORT:
                logger.debug("Already short — ignoring short signal")
                return

            if self.position == Position.LONG:
                # Flatten long first
                pnl = (current_price - self.entry_price) * 20.0 * self.contracts
                logger.info(f"FLATTEN LONG @ ~{current_price} | PnL: ${pnl:.2f}")
                await self.submit_market_order("SELL", self.contracts)
                self._log_trade("SHORT", "FLATTEN", "SELL", current_price, pnl, "FLAT")
                self._append_sheet_trade(
                    timestamp=now,
                    symbol="NQ",
                    contract="NQ",
                    direction="LONG",
                    action="FLATTEN",
                    entry_price=self.entry_price,
                    exit_price=current_price,
                    size=self.contracts,
                    pnl=pnl,
                    notes="Bot exit on opposing SHORT signal",
                )
                self.trade_count += 1

            # Enter short
            logger.info(f"ENTER SHORT {self.contracts} NQ @ ~{current_price}")
            success = await self.submit_market_order("SELL", self.contracts)
            if success:
                self.position = Position.SHORT
                self.entry_price = current_price
                self.entry_time = now
                self._log_trade("SHORT", "ENTER", "SELL", current_price, 0.0, "SHORT")
                self._append_sheet_trade(
                    timestamp=now,
                    symbol="NQ",
                    contract="NQ",
                    direction="SHORT",
                    action="ENTER",
                    entry_price=current_price,
                    exit_price=None,
                    size=self.contracts,
                    pnl=0.0,
                    notes="Bot entry on SHORT signal",
                )
                self.trade_count += 1

    async def flatten(self, current_price: float, reason: str = "manual"):
        """Emergency flatten — close any open position."""
        if self.position == Position.LONG:
            pnl = (current_price - self.entry_price) * 20.0 * self.contracts
            await self.submit_market_order("SELL", self.contracts)
            self._log_trade(reason, "FLATTEN", "SELL", current_price, pnl, "FLAT")
            self._append_sheet_trade(
                timestamp=datetime.utcnow(),
                symbol="NQ",
                contract="NQ",
                direction="LONG",
                action="FLATTEN",
                entry_price=self.entry_price,
                exit_price=current_price,
                size=self.contracts,
                pnl=pnl,
                notes=f"Bot/manual flatten: {reason}",
            )
            logger.info(f"FLATTENED LONG @ ~{current_price} | PnL: ${pnl:.2f} | Reason: {reason}")
        elif self.position == Position.SHORT:
            pnl = (self.entry_price - current_price) * 20.0 * self.contracts
            await self.submit_market_order("BUY", self.contracts)
            self._log_trade(reason, "FLATTEN", "BUY", current_price, pnl, "FLAT")
            self._append_sheet_trade(
                timestamp=datetime.utcnow(),
                symbol="NQ",
                contract="NQ",
                direction="SHORT",
                action="FLATTEN",
                entry_price=self.entry_price,
                exit_price=current_price,
                size=self.contracts,
                pnl=pnl,
                notes=f"Bot/manual flatten: {reason}",
            )
            logger.info(f"FLATTENED SHORT @ ~{current_price} | PnL: ${pnl:.2f} | Reason: {reason}")
        else:
            logger.info("Already flat — nothing to flatten")
            return

        self.position = Position.FLAT
        self.entry_price = None
        self.entry_time = None

    @property
    def status(self) -> dict:
        return {
            "position": self.position.value,
            "entry_price": self.entry_price,
            "entry_time": self.entry_time.isoformat() if self.entry_time else None,
            "contracts": self.contracts,
            "trade_count": self.trade_count,
        }

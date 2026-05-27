"""
Google Sheets logger for NQ bot trades.

Appends bot trades into the connected trading journal sheet via Maton API Gateway.
"""

import json
import logging
import os
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


class SheetsTradeLogger:
    def __init__(self,
                 spreadsheet_id: str,
                 connection_id: str,
                 env_file: str = "/home/ubuntu/.openclaw/workspace/api-gateway.env"):
        self.spreadsheet_id = spreadsheet_id
        self.connection_id = connection_id
        self.env_file = env_file
        self.api_key = self._load_api_key()

    def _load_api_key(self) -> Optional[str]:
        if not os.path.exists(self.env_file):
            logger.warning("Maton env file not found — Sheets logging disabled")
            return None
        with open(self.env_file, 'r') as f:
            for line in f:
                if line.startswith('MATON_API_KEY='):
                    return line.split('=', 1)[1].strip()
        logger.warning("MATON_API_KEY not found in env file — Sheets logging disabled")
        return None

    def enabled(self) -> bool:
        return bool(self.api_key and self.spreadsheet_id and self.connection_id)

    def append_trade(self,
                     timestamp: datetime,
                     symbol: str,
                     contract: str,
                     direction: str,
                     action: str,
                     entry_price: float,
                     exit_price: Optional[float],
                     size: int,
                     pnl: float,
                     session: str = "",
                     market_regime: str = "",
                     notes: str = ""):
        """Append a trade row to Trades sheet."""
        if not self.enabled():
            return False

        # Match the Trades columns in the sheet template
        row = [
            timestamp.strftime('%Y-%m-%d'),      # Date
            timestamp.strftime('%H:%M:%S'),      # Time
            'Futures',                           # Market
            symbol,                              # Symbol
            contract,                            # Contract
            direction.title(),                   # Direction
            'Bot',                               # Trade Type
            'NQ Stoch Bot',                      # Bot Name
            'Stochastic Slow',                   # Strategy
            action,                              # Setup/Action
            entry_price if entry_price is not None else '',   # Entry Price
            exit_price if exit_price is not None else '',     # Exit Price
            size,                                # Size
            '',                                  # Points (formula/manual)
            '',                                  # Stop Loss
            '',                                  # Take Profit
            pnl if pnl is not None else '',      # P&L
            '',                                  # P&L %
            0,                                   # Fees
            pnl if pnl is not None else '',      # Net P&L
            '',                                  # R-Multiple
            session,                             # Session
            market_regime,                       # Market Regime
            '',                                  # Confidence
            '',                                  # Emotion Before
            '',                                  # Emotion After
            'No',                                # Mistake?
            notes,                               # Notes
            ''                                   # Screenshot Link
        ]

        url = f'https://gateway.maton.ai/google-sheets/v4/spreadsheets/{self.spreadsheet_id}/values/Trades!A:AC:append?valueInputOption=USER_ENTERED'
        body = json.dumps({'values': [row]}).encode('utf-8')

        req = urllib.request.Request(url, data=body, method='POST')
        req.add_header('Authorization', f'Bearer {self.api_key}')
        req.add_header('Maton-Connection', self.connection_id)
        req.add_header('Content-Type', 'application/json')

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp_data = json.loads(resp.read().decode('utf-8'))
                logger.info(f"Trade appended to Google Sheet: {action} {direction} @ {entry_price}/{exit_price}")
                return True
        except Exception as e:
            logger.error(f"Failed to append trade to Google Sheet: {e}")
            return False

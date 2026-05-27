# NQ Stochastic Slow Bot — Configuration

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ─── Broker / Rithmic runtime ───
# Supported values:
# - stub            : safe non-trading backend for Linux/dev hosts
# - rithmic-dotnet  : target backend for official R | API+.NET bridge
BROKER_BACKEND = os.getenv("BROKER_BACKEND", "stub")

RITHMIC_URI = os.getenv("RITHMIC_URI", "wss://rituz.rithmic.com:443")
RITHMIC_SYSTEM = os.getenv("RITHMIC_SYSTEM", "Rithmic Paper Trading")
RITHMIC_USER = os.getenv("RITHMIC_USER", "")
RITHMIC_PASSWORD = os.getenv("RITHMIC_PASSWORD", "")
RITHMIC_FCM_ID = os.getenv("RITHMIC_FCM_ID", "AMP")
RITHMIC_IB_ID = os.getenv("RITHMIC_IB_ID", "AMP")

# Official R | API+.NET connection points
RITHMIC_DOMAIN_SERVER = os.getenv("RITHMIC_DOMAIN_SERVER", "rituz00100.00.rithmic.com:65000~rituz00100.00.rithmic.net:65000~rituz00100.00.theomne.net:65000~rituz00100.00.theomne.com:65000")
RITHMIC_DOMAIN_NAME = os.getenv("RITHMIC_DOMAIN_NAME", "rithmic_uat_dmz_domain")
RITHMIC_LICENSE_SERVER = os.getenv("RITHMIC_LICENSE_SERVER", "rituz00100.00.rithmic.com:56000~rituz00100.00.rithmic.net:56000~rituz00100.00.theomne.net:56000~rituz00100.00.theomne.com:56000")
RITHMIC_LOCATION_BROKER = os.getenv("RITHMIC_LOCATION_BROKER", "rituz00100.00.rithmic.com:64100")
RITHMIC_LOGGER = os.getenv("RITHMIC_LOGGER", "rituz00100.00.rithmic.com:45454~rituz00100.00.rithmic.net:45454~rituz00100.00.theomne.com:45454~rituz00100.00.theomne.net:45454")
RITHMIC_REPOSITORY_CONNECT_POINT = os.getenv("RITHMIC_REPOSITORY_CONNECT_POINT", "login_agent_repositoryc")
RITHMIC_MARKET_DATA_CONNECT_POINT = os.getenv("RITHMIC_MARKET_DATA_CONNECT_POINT", "login_agent_tpc")
RITHMIC_TRADING_SYSTEM_CONNECT_POINT = os.getenv("RITHMIC_TRADING_SYSTEM_CONNECT_POINT", "login_agent_opc")
RITHMIC_HISTORY_CONNECT_POINT = os.getenv("RITHMIC_HISTORY_CONNECT_POINT", "")
RITHMIC_PNL_CONNECT_POINT = os.getenv("RITHMIC_PNL_CONNECT_POINT", "")

# ─── Instrument ───
EXCHANGE = os.getenv("EXCHANGE", "CME")
SYMBOL = os.getenv("SYMBOL", "NQ")
CONTRACT = os.getenv("CONTRACT", "")  # e.g. NQU6 — must be set before paper/live run
TICK_SIZE = float(os.getenv("TICK_SIZE", "0.25"))
TICK_VALUE = float(os.getenv("TICK_VALUE", "5.0"))  # $5 per tick
POINT_VALUE = float(os.getenv("POINT_VALUE", "20.0"))  # $20 per point (4 ticks)

# ─── Strategy: Stochastic Slow ───
STOCH_K_PERIOD = int(os.getenv("STOCH_K_PERIOD", "14"))
STOCH_D_PERIOD = int(os.getenv("STOCH_D_PERIOD", "3"))
STOCH_SLOWING = int(os.getenv("STOCH_SLOWING", "3"))
OVERBOUGHT = float(os.getenv("OVERBOUGHT", "80"))
OVERSOLD = float(os.getenv("OVERSOLD", "20"))

# ─── Execution ───
TIMEFRAME_SECONDS = int(os.getenv("TIMEFRAME_SECONDS", "60"))
CONTRACTS = int(os.getenv("CONTRACTS", "1"))
ORDER_TYPE = os.getenv("ORDER_TYPE", "MARKET")
ENABLE_SHEETS_LOGGING = os.getenv("ENABLE_SHEETS_LOGGING", "false").lower() in {"1", "true", "yes", "on"}
SHEETS_SPREADSHEET_ID = os.getenv("SHEETS_SPREADSHEET_ID", "")
SHEETS_CONNECTION_ID = os.getenv("SHEETS_CONNECTION_ID", "")

# ─── Risk Management ───
# Set these to non-zero values to enable protection.
# STRONGLY recommended before any live trading.
USE_STOP_LOSS = os.getenv("USE_STOP_LOSS", "true").lower() in {"1", "true", "yes", "on"}
STOP_LOSS_TICKS = int(os.getenv("STOP_LOSS_TICKS", "40"))  # 40 ticks = 10 points = $200/contract

USE_TAKE_PROFIT = os.getenv("USE_TAKE_PROFIT", "false").lower() in {"1", "true", "yes", "on"}
TAKE_PROFIT_TICKS = int(os.getenv("TAKE_PROFIT_TICKS", "0"))

MAX_DAILY_LOSS = float(os.getenv("MAX_DAILY_LOSS", "500.0"))  # $500 daily loss limit
MAX_DAILY_TRADES = int(os.getenv("MAX_DAILY_TRADES", "20"))    # max 20 trades/day
MAX_HOLD_MINUTES = int(os.getenv("MAX_HOLD_MINUTES", "60"))    # max 60 min hold per trade

# ─── Backtest realism ───
BACKTEST_COMMISSION_PER_SIDE = float(os.getenv("BACKTEST_COMMISSION_PER_SIDE", "0.0"))
BACKTEST_SLIPPAGE_TICKS = float(os.getenv("BACKTEST_SLIPPAGE_TICKS", "0.0"))

# ─── Logging ───
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = str(BASE_DIR / os.getenv("LOG_FILE", "bot.log"))
LOG_TRADES = os.getenv("LOG_TRADES", "true").lower() in {"1", "true", "yes", "on"}
TRADE_LOG_FILE = str(BASE_DIR / os.getenv("TRADE_LOG_FILE", "trades.csv"))


def validate_runtime_config() -> None:
    """Raise a clear error if critical runtime config is missing."""
    missing = []
    if not CONTRACT:
        missing.append("CONTRACT")

    if BROKER_BACKEND == "rithmic-dotnet":
        for field_name, value in {
            "RITHMIC_USER": RITHMIC_USER,
            "RITHMIC_PASSWORD": RITHMIC_PASSWORD,
            "RITHMIC_MARKET_DATA_CONNECT_POINT": RITHMIC_MARKET_DATA_CONNECT_POINT,
            "RITHMIC_TRADING_SYSTEM_CONNECT_POINT": RITHMIC_TRADING_SYSTEM_CONNECT_POINT,
        }.items():
            if not value:
                missing.append(field_name)

    if missing:
        raise ValueError(
            "Missing required config: " + ", ".join(missing) + ". "
            "Set them in config.py or via environment variables before running the bot."
        )

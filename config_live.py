# NQ Stochastic Slow Bot — LIVE Configuration
# Copy this to config.py when ready for live trading

# ─── Rithmic Connection (LIVE) ───
RITHMIC_URI = "wss://rituz.rithmic.com:443"   # Confirm live URI with AMP
RITHMIC_SYSTEM = "Rithmic 01"                  # Live system
RITHMIC_USER = ""          # Your R|API+ username
RITHMIC_PASSWORD = ""      # Your R|API+ password
RITHMIC_FCM_ID = "AMP"
RITHMIC_IB_ID = "AMP"

# ─── Instrument ───
EXCHANGE = "CME"
SYMBOL = "NQ"
CONTRACT = ""              # e.g., "NQM6" — set to current front month
TICK_SIZE = 0.25
TICK_VALUE = 5.00

# ─── Strategy: Stochastic Slow ───
STOCH_K_PERIOD = 14
STOCH_D_PERIOD = 3
STOCH_SLOWING = 3
OVERBOUGHT = 80
OVERSOLD = 20

# ─── Execution ───
TIMEFRAME_SECONDS = 60
CONTRACTS = 1
ORDER_TYPE = "MARKET"

# ─── Risk Management ───
USE_STOP_LOSS = False
STOP_LOSS_TICKS = 0
USE_TAKE_PROFIT = False
TAKE_PROFIT_TICKS = 0
MAX_DAILY_LOSS = 0
MAX_DAILY_TRADES = 0

# ─── Logging ───
LOG_LEVEL = "INFO"
LOG_FILE = "bot.log"
LOG_TRADES = True
TRADE_LOG_FILE = "trades.csv"

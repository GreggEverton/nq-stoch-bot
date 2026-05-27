"""
NQ Stochastic Slow Trading Bot — Main Orchestrator

Wires together:
- broker adapter (stub or future Rithmic .NET bridge)
- BarBuilder (1-min OHLC from ticks)
- StochasticSlow (indicator calculation)
- SignalEngine (crossover detection)
- OrderManager (position tracking + order submission)
- RiskManager (daily loss limit, max trades, stop/TP, max hold time)
"""

import asyncio
import logging
import os
import signal
import sys

import config
from bar_builder import BarBuilder, Bar
from stochastic import StochasticSlow
from signal_engine import SignalEngine, Signal
from order_manager import OrderManager
from rithmic_client import RithmicClient
from broker_adapter import StubBrokerAdapter
from alerter import TradeAlerter
from status_writer import StatusWriter
from risk_manager import RiskManager

# ─── Logging Setup ───
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(config.LOG_FILE),
    ]
)
logger = logging.getLogger("bot")


class TradingBot:
    def __init__(self):
        # Components
        self.stochastic = StochasticSlow(
            k_period=config.STOCH_K_PERIOD,
            d_period=config.STOCH_D_PERIOD,
            slowing=config.STOCH_SLOWING,
        )
        self.signal_engine = SignalEngine(
            overbought=config.OVERBOUGHT,
            oversold=config.OVERSOLD,
        )
        self.order_manager = OrderManager(
            contracts=config.CONTRACTS,
            trade_log_file=config.TRADE_LOG_FILE,
            enable_sheets_logging=config.ENABLE_SHEETS_LOGGING,
            sheets_spreadsheet_id=config.SHEETS_SPREADSHEET_ID,
            sheets_connection_id=config.SHEETS_CONNECTION_ID,
        )
        self.bar_builder = BarBuilder(
            timeframe_seconds=config.TIMEFRAME_SECONDS,
            on_bar_complete=self._on_bar_complete,
        )
        self.rithmic = self._build_broker(config)
        self.alerter = TradeAlerter(
            alert_file=os.path.join(os.path.dirname(__file__), "alerts.jsonl")
        )
        self.risk_manager = RiskManager(
            max_daily_loss=config.MAX_DAILY_LOSS,
            max_daily_trades=config.MAX_DAILY_TRADES,
            stop_loss_ticks=config.STOP_LOSS_TICKS if config.USE_STOP_LOSS else 0,
            take_profit_ticks=config.TAKE_PROFIT_TICKS if config.USE_TAKE_PROFIT else 0,
            max_hold_minutes=config.MAX_HOLD_MINUTES,
            tick_value=config.TICK_VALUE,
            point_value=config.POINT_VALUE,
            contracts=config.CONTRACTS,
        )

        # Status writer for web dashboard
        self.status_writer = StatusWriter(
            bot=self,
            output_path=os.path.join(os.path.dirname(__file__), "status.json"),
        )

        # Wire up
        self.rithmic.on_tick = self._on_tick
        self.order_manager.set_rithmic_client(self.rithmic)

        # State
        self.running = False
        self.last_price = 0.0
        self.broker_mode = getattr(config, "BROKER_BACKEND", "stub")
        self.bars_processed = 0
        self._last_k = 0.0
        self._last_d = 0.0

    def _build_broker(self, cfg):
        backend = getattr(cfg, "BROKER_BACKEND", "stub").lower()
        if backend == "rithmic-dotnet":
            return RithmicClient(cfg)
        return StubBrokerAdapter(mode=backend)

    def _on_tick(self, price: float, size: int = 1, timestamp: float = None):
        """Called on every incoming tick from the active broker adapter."""
        self.last_price = price
        self.bar_builder.on_tick(price, size, timestamp)

        # Intra-bar risk checks (stop loss / take profit / max hold)
        self._check_intrabar_risk(price)

    def _check_intrabar_risk(self, price: float):
        """Check stop loss, take profit, max hold on every tick."""
        om = self.order_manager
        if om.position.value == "FLAT":
            return

        side = om.position.value
        entry = om.entry_price
        entry_time = om.entry_time

        flatten_reason = None

        if self.risk_manager.check_stop_loss(entry, price, side):
            flatten_reason = f"stop_loss ({self.risk_manager.stop_loss_ticks} ticks)"
        elif self.risk_manager.check_take_profit(entry, price, side):
            flatten_reason = f"take_profit ({self.risk_manager.take_profit_ticks} ticks)"
        elif self.risk_manager.check_max_hold(entry_time):
            flatten_reason = f"max_hold ({self.risk_manager.max_hold_minutes} min)"

        if flatten_reason:
            logger.warning(f"⚠️ RISK EXIT: {flatten_reason} | {side} @ {entry} → {price}")
            asyncio.create_task(self._risk_flatten(price, flatten_reason))

    async def _risk_flatten(self, price: float, reason: str):
        """Flatten position due to risk rule."""
        om = self.order_manager
        if om.position.value == "FLAT":
            return

        side = om.position.value
        entry = om.entry_price

        await om.flatten(price, reason=reason)

        # Calculate PnL for risk tracking
        if side == "LONG":
            pnl = (price - entry) * config.POINT_VALUE * config.CONTRACTS
        else:
            pnl = (entry - price) * config.POINT_VALUE * config.CONTRACTS

        self.risk_manager.record_trade(pnl)

        await self.alerter.send_alert(
            action="FLATTEN", side=side, price=price,
            contracts=config.CONTRACTS, pnl=pnl,
        )

    def _on_bar_complete(self, bar: Bar):
        """Called when a 1-minute bar completes."""
        self.bars_processed += 1

        result = self.stochastic.update(bar.high, bar.low, bar.close)

        if result is None:
            logger.debug(
                f"Bar #{self.bars_processed} | O={bar.open} H={bar.high} "
                f"L={bar.low} C={bar.close} | Stoch: warming up..."
            )
            return

        slow_k, d = result
        logger.info(
            f"Bar #{self.bars_processed} | O={bar.open:.2f} H={bar.high:.2f} "
            f"L={bar.low:.2f} C={bar.close:.2f} | %K={slow_k:.2f} %D={d:.2f}"
        )

        sig = self.signal_engine.evaluate(slow_k, d)

        self._last_k = slow_k
        self._last_d = d

        if sig == Signal.LONG:
            logger.info(f"🟢 LONG SIGNAL | %K={slow_k:.2f} crossed above %D={d:.2f} in oversold zone")
            self.status_writer.add_signal("LONG", bar.close, slow_k, d)
            asyncio.create_task(self._execute_signal("LONG", bar.close, slow_k, d))

        elif sig == Signal.SHORT:
            logger.info(f"🔴 SHORT SIGNAL | %K={slow_k:.2f} crossed below %D={d:.2f} in overbought zone")
            self.status_writer.add_signal("SHORT", bar.close, slow_k, d)
            asyncio.create_task(self._execute_signal("SHORT", bar.close, slow_k, d))

    async def _execute_signal(self, signal_type: str, price: float, k: float, d: float):
        """Execute a signal and send alerts."""
        # Risk gate
        if not self.risk_manager.allow_new_entry():
            logger.warning(
                f"⛔ Signal {signal_type} blocked by risk manager: {self.risk_manager.halt_reason}"
            )
            return

        prev_pos = self.order_manager.position.value
        await self.order_manager.on_signal(signal_type, price)

        if prev_pos == "FLAT":
            action = "ENTER"
        elif prev_pos != signal_type:
            action = "REVERSE"
            # Record the exit PnL on the previous trade
            if prev_pos == "LONG":
                pnl = (price - self.order_manager.entry_price) * config.POINT_VALUE * config.CONTRACTS if self.order_manager.entry_price else 0
            else:
                pnl = (self.order_manager.entry_price - price) * config.POINT_VALUE * config.CONTRACTS if self.order_manager.entry_price else 0
            self.risk_manager.record_trade(pnl)
        else:
            return

        await self.alerter.send_alert(
            action=action, side=signal_type, price=price,
            contracts=config.CONTRACTS, k=k, d=d,
        )

    async def start(self):
        """Start the bot."""
        logger.info("=" * 60)
        logger.info("NQ Stochastic Slow Trading Bot")
        logger.info(f"Strategy: Stoch Slow ({config.STOCH_K_PERIOD},{config.STOCH_D_PERIOD},{config.STOCH_SLOWING})")
        logger.info(f"OB/OS: {config.OVERBOUGHT}/{config.OVERSOLD}")
        logger.info(f"Instrument: {config.EXCHANGE}:{config.CONTRACT}")
        logger.info(f"Contracts: {config.CONTRACTS}")
        logger.info(f"Timeframe: {config.TIMEFRAME_SECONDS}s")
        logger.info(f"Broker backend: {self.rithmic.name}")
        # Risk info
        risk_info = []
        if config.USE_STOP_LOSS:
            risk_info.append(f"SL={config.STOP_LOSS_TICKS}t")
        if config.USE_TAKE_PROFIT:
            risk_info.append(f"TP={config.TAKE_PROFIT_TICKS}t")
        if config.MAX_DAILY_LOSS > 0:
            risk_info.append(f"MaxLoss=${config.MAX_DAILY_LOSS}")
        if config.MAX_DAILY_TRADES > 0:
            risk_info.append(f"MaxTrades={config.MAX_DAILY_TRADES}")
        if config.MAX_HOLD_MINUTES > 0:
            risk_info.append(f"MaxHold={config.MAX_HOLD_MINUTES}m")
        logger.info(f"Risk: {', '.join(risk_info) if risk_info else 'NONE (dangerous!)'}")
        logger.info("=" * 60)

        self.running = True

        try:
            config.validate_runtime_config()
            await self.alerter.send_startup_alert()

            await self.rithmic.connect()
            await self.rithmic.subscribe_market_data()

            await asyncio.gather(
                self.rithmic.listen_ticks(),
                self.rithmic.listen_orders(),
                self.status_writer.run(),
            )

        except (NotImplementedError, RuntimeError) as e:
            logger.error(f"\n{'='*60}")
            logger.error("SETUP REQUIRED")
            logger.error(str(e))
            logger.error(f"{'='*60}\n")

        except KeyboardInterrupt:
            logger.info("Shutdown requested...")

        except Exception as e:
            logger.error(f"Bot error: {e}", exc_info=True)

        finally:
            await self.shutdown()

    async def shutdown(self):
        """Graceful shutdown — flatten any open position."""
        if not self.running:
            return

        logger.info("Shutting down...")
        self.running = False

        await self.alerter.send_shutdown_alert(
            trades=self.order_manager.trade_count,
            position=self.order_manager.position.value,
        )

        if self.order_manager.position.value != "FLAT":
            logger.warning(f"Open position detected: {self.order_manager.position.value}")
            logger.warning("Flattening on shutdown...")
            await self.order_manager.flatten(self.last_price, reason="shutdown")

        await self.rithmic.disconnect()

        logger.info(
            f"Session stats: {self.bars_processed} bars processed, "
            f"{self.order_manager.trade_count} trades executed"
        )
        logger.info(f"Risk stats: daily PnL=${self.risk_manager.daily_pnl:.2f}, "
                    f"trades={self.risk_manager.daily_trade_count}")
        logger.info("Bot stopped.")

    def status(self) -> dict:
        """Current bot status."""
        return {
            "running": self.running,
            "connected": self.rithmic.connected,
            "bars_processed": self.bars_processed,
            "stochastic_ready": self.stochastic.ready,
            "position": self.order_manager.status,
            "last_price": self.last_price,
            "last_k": self._last_k,
            "last_d": self._last_d,
            "risk": self.risk_manager.status,
        }


async def main():
    bot = TradingBot()

    loop = asyncio.get_event_loop()
    for sig_name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig_name, lambda: asyncio.create_task(bot.shutdown()))

    await bot.start()


if __name__ == "__main__":
    asyncio.run(main())

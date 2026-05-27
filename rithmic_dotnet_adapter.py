"""
Python-side adapter for a local Rithmic .NET bridge executable.

This does not require the Linux host itself to load rapiplus.dll.
Instead it expects a separate bridge binary (built on Windows/.NET) to talk to
Rithmic using the official API and stream JSON events back.
"""

from __future__ import annotations

import logging
import os

from broker_adapter import BrokerAdapter, BrokerCapabilities
from rithmic_bridge_client import RithmicBridgeProcessClient

logger = logging.getLogger(__name__)


class RithmicDotNetBridgeAdapter(BrokerAdapter):
    def __init__(self, config):
        super().__init__()
        self.config = config
        bridge_exe = os.getenv("RITHMIC_BRIDGE_EXE", "")
        bridge_args = []
        self.client = RithmicBridgeProcessClient(bridge_exe, bridge_args) if bridge_exe else None

    @property
    def name(self) -> str:
        return "rithmic-dotnet-bridge"

    @property
    def capabilities(self) -> BrokerCapabilities:
        return BrokerCapabilities(market_data=True, order_entry=True, history=True, paper=True, live=True)

    async def connect(self):
        if not self.client:
            raise NotImplementedError(
                "No Rithmic bridge executable configured. Set RITHMIC_BRIDGE_EXE to the built Windows/.NET bridge binary."
            )

        await self.client.start()
        self.client.on_tick = self.on_tick
        self.client.on_fill = self.on_fill
        self.client.on_order_update = self.on_order_update

        resp = await self.client.request(
            "connect",
            config={
                "system": self.config.RITHMIC_SYSTEM,
                "user": self.config.RITHMIC_USER,
                "password": self.config.RITHMIC_PASSWORD,
                "exchange": self.config.EXCHANGE,
                "symbol": self.config.SYMBOL,
                "contract": self.config.CONTRACT,
                "domain_server": self.config.RITHMIC_DOMAIN_SERVER,
                "domain_name": self.config.RITHMIC_DOMAIN_NAME,
                "license_server": self.config.RITHMIC_LICENSE_SERVER,
                "location_broker": self.config.RITHMIC_LOCATION_BROKER,
                "logger_addr": self.config.RITHMIC_LOGGER,
                "repository_connect_point": self.config.RITHMIC_REPOSITORY_CONNECT_POINT,
                "market_data_connect_point": self.config.RITHMIC_MARKET_DATA_CONNECT_POINT,
                "trading_system_connect_point": self.config.RITHMIC_TRADING_SYSTEM_CONNECT_POINT,
                "history_connect_point": self.config.RITHMIC_HISTORY_CONNECT_POINT,
                "pnl_connect_point": self.config.RITHMIC_PNL_CONNECT_POINT,
            },
        )
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error", "Bridge connect failed"))

        self.connected = True
        self.authenticated = True

    async def subscribe_market_data(self):
        resp = await self.client.request("subscribe_market_data")
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error", "Market data subscribe failed"))

    async def listen_ticks(self):
        while self.connected:
            await self.client.event_queue.get()

    async def place_market_order(self, side: str, quantity: int) -> str:
        resp = await self.client.request("place_market_order", side=side, quantity=quantity)
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error", "Order rejected"))
        return resp["order_id"]

    async def listen_orders(self):
        while self.connected:
            await self.client.event_queue.get()

    async def disconnect(self):
        if self.client:
            try:
                await self.client.request("disconnect")
            except Exception:
                pass
            await self.client.stop()
        self.connected = False
        self.authenticated = False

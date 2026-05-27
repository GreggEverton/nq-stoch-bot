"""
Broker adapter interfaces for the NQ stochastic bot.

This creates a clean boundary between strategy/runtime code and the concrete
broker implementation.

Today:
- StubBrokerAdapter works on Linux for offline/dev wiring.
- RithmicDotNetAdapter is represented on the Python side by a bridge-backed adapter.

Why this exists:
The bundled Rithmic package in this workspace is the official .NET API and
sample source, not a Python websocket/protobuf client. So the right path is to
build around the official API surface instead of guessing a wire protocol.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Optional

logger = logging.getLogger(__name__)


TickCallback = Callable[[float, int, Optional[float]], None]


@dataclass
class BrokerCapabilities:
    market_data: bool = False
    order_entry: bool = False
    history: bool = False
    paper: bool = False
    live: bool = False


class BrokerAdapter(ABC):
    def __init__(self):
        self.on_tick: Optional[TickCallback] = None
        self.on_fill: Optional[Callable] = None
        self.on_order_update: Optional[Callable] = None
        self.connected = False
        self.authenticated = False

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def capabilities(self) -> BrokerCapabilities:
        raise NotImplementedError

    @abstractmethod
    async def connect(self):
        raise NotImplementedError

    @abstractmethod
    async def subscribe_market_data(self):
        raise NotImplementedError

    @abstractmethod
    async def listen_ticks(self):
        raise NotImplementedError

    @abstractmethod
    async def place_market_order(self, side: str, quantity: int) -> str:
        raise NotImplementedError

    @abstractmethod
    async def listen_orders(self):
        raise NotImplementedError

    @abstractmethod
    async def disconnect(self):
        raise NotImplementedError


class StubBrokerAdapter(BrokerAdapter):
    """A non-trading stub adapter for Linux/dev environments."""

    def __init__(self, mode: str = "stub"):
        super().__init__()
        self.mode = mode
        self._stop = asyncio.Event()

    @property
    def name(self) -> str:
        return "stub"

    @property
    def capabilities(self) -> BrokerCapabilities:
        return BrokerCapabilities(
            market_data=False,
            order_entry=False,
            history=False,
            paper=False,
            live=False,
        )

    async def connect(self):
        self.connected = True
        self.authenticated = True
        logger.warning(
            "Stub broker connected. No live market data or order routing is available in this mode."
        )

    async def subscribe_market_data(self):
        logger.warning("Stub broker cannot subscribe to market data.")

    async def listen_ticks(self):
        await self._stop.wait()

    async def place_market_order(self, side: str, quantity: int) -> str:
        raise RuntimeError(
            "Stub broker cannot place real orders. "
            "Use the Rithmic .NET bridge on a supported Windows/.NET runtime."
        )

    async def listen_orders(self):
        await self._stop.wait()

    async def disconnect(self):
        self.connected = False
        self.authenticated = False
        self._stop.set()

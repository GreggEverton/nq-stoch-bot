"""
Async client for the future local Rithmic .NET bridge process.

Design:
- start a bridge executable with stdin/stdout pipes
- send newline-delimited JSON commands
- receive responses/events
- forward tick events to the bot callback
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Dict, Optional

from bridge_protocol import BridgeMessage, cmd

logger = logging.getLogger(__name__)


class RithmicBridgeProcessClient:
    def __init__(self, executable: str, args: Optional[list[str]] = None):
        self.executable = executable
        self.args = args or []
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.pending: Dict[str, asyncio.Future] = {}
        self.event_queue: asyncio.Queue = asyncio.Queue()
        self.on_tick = None
        self.on_fill = None
        self.on_order_update = None
        self.connected = False
        self.authenticated = False
        self._reader_task: Optional[asyncio.Task] = None

    async def start(self):
        logger.info("Starting Rithmic bridge process: %s %s", self.executable, " ".join(self.args))
        self.proc = await asyncio.create_subprocess_exec(
            self.executable,
            *self.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._reader_task = asyncio.create_task(self._reader_loop())

    async def stop(self):
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()
            await self.proc.wait()
        if self._reader_task:
            self._reader_task.cancel()
        self.connected = False
        self.authenticated = False

    async def request(self, command: str, **payload):
        if not self.proc or not self.proc.stdin:
            raise RuntimeError("Bridge process is not running")

        message = cmd(command, **payload)
        fut = asyncio.get_event_loop().create_future()
        self.pending[message.request_id] = fut
        self.proc.stdin.write((message.to_json() + "\n").encode())
        await self.proc.stdin.drain()
        return await fut

    async def _reader_loop(self):
        assert self.proc and self.proc.stdout
        while True:
            line = await self.proc.stdout.readline()
            if not line:
                break
            raw = line.decode().strip()
            if not raw:
                continue
            try:
                msg = BridgeMessage.from_json(raw)
            except Exception:
                logger.warning("Bridge emitted non-protocol line: %s", raw)
                continue

            if msg.type == "response":
                fut = self.pending.pop(msg.request_id, None)
                if fut and not fut.done():
                    fut.set_result(msg.payload)
            elif msg.type == "event":
                await self._handle_event(msg.payload)

    async def _handle_event(self, payload: dict):
        event = payload.get("event")
        if event == "tick" and self.on_tick:
            self.on_tick(
                payload["price"],
                payload.get("size", 1),
                payload.get("timestamp"),
            )
        elif event == "order_update" and self.on_order_update:
            cb = self.on_order_update
            if asyncio.iscoroutinefunction(cb):
                await cb(payload)
            else:
                cb(payload)
        elif event == "fill" and self.on_fill:
            cb = self.on_fill
            if asyncio.iscoroutinefunction(cb):
                await cb(payload)
            else:
                cb(payload)
        else:
            await self.event_queue.put(payload)

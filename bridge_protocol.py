"""
Shared bridge message schema helpers for Python <-> Rithmic .NET bridge.

Transport assumption for first implementation:
- newline-delimited JSON over stdin/stdout for a local child process bridge

This keeps the first integration simple and easy to debug on a Windows host.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional
import json
import uuid


PROTOCOL_VERSION = 1


def new_request_id() -> str:
    return uuid.uuid4().hex


@dataclass
class BridgeMessage:
    type: str
    payload: Dict[str, Any]
    request_id: Optional[str] = None
    protocol_version: int = PROTOCOL_VERSION

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @staticmethod
    def from_json(line: str) -> "BridgeMessage":
        raw = json.loads(line)
        return BridgeMessage(
            type=raw["type"],
            payload=raw.get("payload", {}),
            request_id=raw.get("request_id"),
            protocol_version=raw.get("protocol_version", PROTOCOL_VERSION),
        )


def cmd(command: str, **payload: Any) -> BridgeMessage:
    return BridgeMessage(type="command", request_id=new_request_id(), payload={"command": command, **payload})


def evt(event: str, **payload: Any) -> BridgeMessage:
    return BridgeMessage(type="event", payload={"event": event, **payload})


def rsp(request_id: str, ok: bool, **payload: Any) -> BridgeMessage:
    return BridgeMessage(type="response", request_id=request_id, payload={"ok": ok, **payload})

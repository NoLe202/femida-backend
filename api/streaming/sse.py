from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any


def sse_event(event: str, data: Any) -> str:
    """
    Server-Sent Events formatting.
    We send JSON payloads for stability/extensibility on the frontend.
    """
    payload = data
    if not isinstance(payload, str):
        payload = json.dumps(payload, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


@dataclass(frozen=True)
class KeepAlive:
    interval_seconds: float = 15.0

    def should_ping(self, last_ping_ts: float) -> bool:
        return (time.time() - last_ping_ts) >= self.interval_seconds


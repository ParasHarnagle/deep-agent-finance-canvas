"""Minimal SSE utilities for lc_workflows."""

import json
import time
from typing import Any


def sse_event(event_type: str, data: Any) -> str:
    """Format a server-sent event."""
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event_type}\ndata: {payload}\n\n"


def sse_keepalive() -> str:
    """SSE comment to keep connection alive."""
    return f": keepalive {time.time()}\n\n"

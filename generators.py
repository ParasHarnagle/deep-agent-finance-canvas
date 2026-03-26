"""SSE generators for lc_workflow endpoints.

Event shapes match the main /chat endpoint::

    event: delta
    data: {"delta": "...", "type": "text_delta"}

    event: tool
    data: {"tool_name": "...", "status": "start|end"}

    event: heartbeat
    data: {"time": 1719000000}

    event: hitl_request
    data: {"thread_id": "...", ...}

    event: end
    data: {"message": "Stream completed", "thread_id": "...", ...}

    event: error
    data: {"error": {"message": "..."}}
"""

import time
import asyncio
import logging
import uuid
from pathlib import Path
from typing import Any, Optional, AsyncGenerator

from langchain_core.messages import SystemMessage, HumanMessage

from .config import get_lc_settings, get_skill_path
from .sse import sse_event

logger = logging.getLogger(__name__)


async def read_generator(
    query: str,
    agent: Any,
    thread_id: Optional[str] = None,
    formatter_model: Any = None,
) -> AsyncGenerator[str, None]:
    """Stream a read-only workflow response via SSE.

    When *formatter_model* is provided the pipeline runs in two phases:

    1. **Reasoning** (Sonnet) — tool calls + data retrieval.  Tool events
       are streamed to the client; text output is collected silently.
    2. **Formatting** (Haiku) — the raw reasoning output is passed to a
       cheaper model loaded with ``response_format/SKILL.md`` which
       streams the final ``<mao-widget>`` HTML to the client.

    When *formatter_model* is ``None`` the generator behaves exactly as
    before (single-model, all text deltas streamed directly).
    """
    settings = get_lc_settings()
    thread_id = thread_id or str(uuid.uuid4())
    start = time.time()
    raw_output = ""
    final_text = ""
    last_hb = time.time()

    try:
        # ── Phase 1: Reasoning agent (Sonnet) ──────────────────────────
        async for event in agent.astream(query, thread_id=thread_id):
            now = time.time()
            if now - last_hb > settings.heartbeat_interval:
                yield sse_event("heartbeat", {"time": int(now)})
                last_hb = now

            etype = event["type"]
            if etype == "delta":
                raw_output += event["content"]
                # Always stream Sonnet reasoning text to the client
                final_text += event["content"]
                yield sse_event("delta", {"delta": event["content"], "type": "text_delta"})
            elif etype == "tool_start":
                yield sse_event("tool", {"tool_name": event["name"], "status": "start"})
            elif etype == "tool_end":
                yield sse_event("tool", {"tool_name": event["name"], "status": "end"})
            elif etype == "done":
                break

        # ── Phase 2: Formatter model ─────────────────────────────────
        if formatter_model is not None and raw_output.strip():
            # Signal phase transition to the frontend
            yield sse_event("phase", {"phase": 2, "label": "Formatted Response"})
            # Small yield to ensure phase event flushes before deltas
            await asyncio.sleep(0.05)

            skill_md = Path(get_skill_path("response_format")) / "SKILL.md"
            if not skill_md.exists():
                logger.error("[Phase2] SKILL.md NOT FOUND at %s", skill_md)
                yield sse_event("error", {"error": {"message": "Formatter SKILL.md missing"}})
            else:
                format_system = skill_md.read_text(encoding="utf-8").strip()
                logger.info(
                    "[Phase2] System prompt: %d chars | Raw input: %d chars",
                    len(format_system), len(raw_output),
                )

                fmt_messages = [
                    SystemMessage(content=format_system),
                    HumanMessage(
                        content=(
                            f"Original user query: {query}\n\n"
                            f"Data and analysis from the reasoning agent:\n\n{raw_output}"
                        )
                    ),
                ]

                phase2_chars = 0
                async for chunk in formatter_model.astream(fmt_messages):
                    text = ""
                    if hasattr(chunk, "text"):
                        text = chunk.text or ""
                    elif hasattr(chunk, "content"):
                        c = chunk.content
                        if isinstance(c, str):
                            text = c
                        elif isinstance(c, list):
                            text = "".join(
                                p.get("text", "") for p in c if isinstance(p, dict)
                            )
                    if text:
                        phase2_chars += len(text)
                        final_text += text
                        yield sse_event("delta", {"delta": text, "type": "text_delta"})

                logger.info("[Phase2] Streamed %d chars total", phase2_chars)

                now = time.time()
                if now - last_hb > settings.heartbeat_interval:
                    yield sse_event("heartbeat", {"time": int(now)})
                    last_hb = now

    except Exception as exc:
        logger.exception("[lc_wf_read] Stream error: %s", exc)
        yield sse_event("error", {"error": {"message": str(exc)}})

    yield sse_event("end", {
        "message": "Stream completed",
        "input": query,
        "output": final_text,
        "thread_id": thread_id,
        "response_time": round(time.time() - start, 2),
    })


async def create_generator(
    query: str,
    agent: Any,
    thread_id: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """Stream a create workflow response with HITL support."""
    settings = get_lc_settings()
    thread_id = thread_id or str(uuid.uuid4())
    start = time.time()
    final_text = ""
    last_hb = time.time()

    try:
        async for event in agent.astream(query, thread_id=thread_id):
            now = time.time()
            if now - last_hb > settings.heartbeat_interval:
                yield sse_event("heartbeat", {"time": int(now)})
                last_hb = now

            etype = event["type"]
            if etype == "delta":
                final_text += event["content"]
                yield sse_event("delta", {"delta": event["content"], "type": "text_delta"})
            elif etype == "hitl_request":
                yield sse_event("hitl_request", {
                    "thread_id": event.get("thread_id", thread_id),
                    **event["data"],
                })
            elif etype == "tool_start":
                yield sse_event("tool", {"tool_name": event["name"], "status": "start"})
            elif etype == "tool_end":
                yield sse_event("tool", {"tool_name": event["name"], "status": "end"})
            elif etype == "done":
                break
    except Exception as exc:
        logger.exception("[lc_wf_create] Stream error: %s", exc)
        yield sse_event("error", {"error": {"message": str(exc)}})

    yield sse_event("end", {
        "message": "Stream completed",
        "input": query,
        "output": final_text,
        "thread_id": thread_id,
        "response_time": round(time.time() - start, 2),
    })


async def resume_generator(
    agent: Any,
    thread_id: str,
    approval_data: dict,
) -> AsyncGenerator[str, None]:
    """Resume a HITL workflow after user approval / rejection."""
    start = time.time()
    final_text = ""
    settings = get_lc_settings()
    last_hb = time.time()

    try:
        async for event in agent.aresume(approval_data, thread_id=thread_id):
            now = time.time()
            if now - last_hb > settings.heartbeat_interval:
                yield sse_event("heartbeat", {"time": int(now)})
                last_hb = now

            etype = event["type"]
            if etype == "delta":
                final_text += event["content"]
                yield sse_event("delta", {"delta": event["content"], "type": "text_delta"})
            elif etype == "hitl_request":
                yield sse_event("hitl_request", {
                    "thread_id": thread_id,
                    **event["data"],
                })
            elif etype == "done":
                break
    except Exception as exc:
        logger.exception("[lc_wf_resume] Stream error: %s", exc)
        yield sse_event("error", {"error": {"message": str(exc)}})

    yield sse_event("end", {
        "message": "Stream completed",
        "input": "(resumed)",
        "output": final_text,
        "thread_id": thread_id,
        "response_time": round(time.time() - start, 2),
    })

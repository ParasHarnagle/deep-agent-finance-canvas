"""
FastAPI routes for lc_workflow endpoints.

Request body matches the main ``/chat`` endpoint::

    {
        "input": "Show me AR aging",
        "client_id": "YOUR_CLIENT_ID",
        "client_type": "ns",
        "session_id": "...",
        "user_id": "...",
        "chat_transaction_id": "..."   # optional
    }

Headers (same as /chat)::

    mcp_ns_token: <NetSuite MCP JWT>   # stored via extract_and_store_token

Endpoints:
    POST /lc_wf/read    — Read-only workflow (SSE stream)
    POST /lc_wf/create  — Create record with HITL (SSE stream)
    POST /lc_wf/update  — Update record with HITL (SSE stream)
"""

import os
import uuid
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .config import get_lc_settings
from .sse import sse_event
from .agents import create_read_agent, create_create_agent, create_update_agent
from .generators import read_generator, create_generator, resume_generator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/lc_wf", tags=["lc_workflows"])

# In-memory agent cache keyed by thread_id for HITL resume.
# In production replace with Redis / DynamoDB backed store.
_agent_cache: dict = {}


# ---------------------------------------------------------------------------
# Model factory
# ---------------------------------------------------------------------------

def _get_model():
    """
    Create a chat model instance.

    Tries ChatBedrockConverse first (for AWS deployments).
    Falls back to ChatAnthropic for local development.
    """
    settings = get_lc_settings()
    try:
        from langchain_aws import ChatBedrockConverse

        return ChatBedrockConverse(
            model=settings.model_id,
            region_name=settings.aws_region,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
    except Exception:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model="claude-sonnet-4-5-20250929",
            api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )


def _get_formatter_model():
    """Create a second model for response formatting.

    Haiku is commented out for now — using Sonnet for both phases.
    """
    settings = get_lc_settings()
    try:
        from langchain_aws import ChatBedrockConverse

        # ── Use Sonnet for formatting (same as reasoning model) ──
        return ChatBedrockConverse(
            model=settings.model_id,  # Sonnet, not Haiku
            region_name=settings.aws_region,
            temperature=settings.temperature,
            max_tokens=settings.formatter_max_tokens,
        )
        # ── Haiku formatter (commented out) ──
        # return ChatBedrockConverse(
        #     model=settings.formatter_model_id,
        #     region_name=settings.aws_region,
        #     temperature=settings.temperature,
        #     max_tokens=settings.formatter_max_tokens,
        # )
    except Exception:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model="claude-sonnet-4-5-20250929",  # Sonnet, not Haiku
            api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
            temperature=settings.temperature,
            max_tokens=settings.formatter_max_tokens,
        )
        # ── Haiku fallback (commented out) ──
        # return ChatAnthropic(
        #     model="claude-3-5-haiku-20241022",
        #     api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        #     temperature=settings.temperature,
        #     max_tokens=settings.formatter_max_tokens,
        # )


# ---------------------------------------------------------------------------
# Token extraction (mirrors /chat flow)
# ---------------------------------------------------------------------------

def _extract_mcp_token(request: Request, body: Dict[str, Any]) -> None:
    """
    Extract ``mcp_*_token`` headers and store them to disk so the MCP
    orchestrator can read them later.  Mirrors the flow in
    ``app/api/routes/chat.py`` for LOCAL_DEV environments.
    """
    try:
        # ensure_mcp_imports() must run first so that ``utils.token_manager``
        # is available without triggering the full utils/__init__.py chain.
        from ._import_fix import ensure_mcp_imports
        ensure_mcp_imports()

        from utils.token_manager import extract_and_store_token

        headers = dict(request.headers)
        client_id = body.get("client_id", "")
        session_id = body.get("session_id", "")
        client_type = body.get("client_type", "ns")

        extract_and_store_token(
            headers=headers,
            client_id=client_id,
            session_id=session_id,
            client_type=client_type,
        )
        logger.info("[routes] MCP token extracted for client_type=%s", client_type)
    except Exception:
        logger.exception("[routes] Token extraction failed")


# ---------------------------------------------------------------------------
# MCP tool factory
# ---------------------------------------------------------------------------

def _build_mcp_tools(body: Dict[str, Any]) -> Optional[List[Any]]:
    """
    Build real MCP tools from request body parameters.

    Expects ``client_id``, ``session_id``, ``client_type``, and ``user_id``
    in the request body.  Returns ``None`` when any are missing (causes
    agent factories to fall back to mock tools for local dev).
    """
    client_id = body.get("client_id")
    session_id = body.get("session_id")
    client_type = body.get("client_type")
    user_id = body.get("user_id")  # optional, same as /chat

    if not all([client_id, session_id, client_type]):
        logger.info("[routes] MCP params incomplete — using mock tools")
        return None

    try:
        from ._import_fix import ensure_mcp_imports
        ensure_mcp_imports()

        from execution_layer.mcp import create_mcp_orchestrator_tool
        from .mcp_adapter import adapt_mcp_tools

        agent_tools = create_mcp_orchestrator_tool(
            client_id=client_id,
            session_id=session_id,
            client_type=client_type,
            user_id=user_id,
            region="us-east-1",
        )
        lc_tools = adapt_mcp_tools(agent_tools)
        logger.info(
            "[routes] Created %d MCP tools for client_type=%s",
            len(lc_tools),
            client_type,
        )
        return lc_tools
    except Exception:
        logger.exception("[routes] Failed to create MCP tools — falling back to mocks")
        return None


# ---------------------------------------------------------------------------
# Shared SSE headers (same as /chat)
# ---------------------------------------------------------------------------

_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


# ---------------------------------------------------------------------------
# Read endpoint
# ---------------------------------------------------------------------------

@router.post("/read")
async def lc_wf_read(request: Request):
    """Read-only workflow — streams structured data answers via SSE."""
    body = await request.json()
    query = body.get("input") or body.get("query", "")
    thread_id = body.get("session_id") or body.get("thread_id")

    # Store MCP tokens from headers (mirrors /chat flow)
    _extract_mcp_token(request, body)

    # ------------------------------------------------------------------
    # Dynamic context: few-shot, episodic memory, client prompt
    # ------------------------------------------------------------------
    prompt_variables = None
    episodic_tool = None
    try:
        from .context_loader import load_dynamic_context, create_episodic_memory_lc_tool

        client_id = body.get("client_id", "")
        client_type = body.get("client_type", "ns")
        session_id = body.get("session_id", "")
        chat_id = body.get("chat_transaction_id", "")

        if client_id and session_id:
            ctx = await load_dynamic_context(
                query=query,
                client_id=client_id,
                client_type=client_type,
                session_id=session_id,
                chat_id=chat_id,
            )
            prompt_variables = {
                "CURRENT_DATE": ctx["current_date"],
                "HISTORY": ctx["formatted_history_fin"],
                "FEW_SHOT": ctx["few_shot_examples"],
                "PERSISTENT_MEMORY_SQL": ctx["episodic_context"],
                "CLIENT_SPECIFIC_PROMPT": ctx["client_specific_prompt"],
            }
            episodic_tool = create_episodic_memory_lc_tool(ctx.get("episodic_memory_store"))
            logger.info("[routes] Dynamic context loaded for %s/%s", client_type, client_id[:8])
    except Exception:
        logger.exception("[routes] Dynamic context loading failed — agent runs without it")

    model = _get_model()
    formatter = _get_formatter_model()
    mcp_tools = _build_mcp_tools(body)

    extra_tools = [episodic_tool] if episodic_tool else None
    agent = create_read_agent(
        model=model,
        mcp_tools=mcp_tools,
        extra_tools=extra_tools,
        prompt_variables=prompt_variables,
    )

    return StreamingResponse(
        read_generator(query=query, agent=agent, thread_id=thread_id, formatter_model=formatter),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


# ---------------------------------------------------------------------------
# Create endpoint (HITL)
# ---------------------------------------------------------------------------

@router.post("/create")
async def lc_wf_create(request: Request):
    """Create workflow — draft → HITL approval → execute via SSE."""
    body = await request.json()

    # Resume from HITL interrupt
    resume_thread = body.get("thread_id") or body.get("session_id")
    if body.get("resume") and resume_thread:
        thread_id = resume_thread
        approval_data = body.get("approval", {})
        agent = _agent_cache.get(thread_id)
        if not agent:
            return StreamingResponse(
                _error_stream("No active session found for this thread_id. Please start a new request."),
                media_type="text/event-stream",
                headers=_SSE_HEADERS,
            )
        return StreamingResponse(
            resume_generator(agent=agent, thread_id=thread_id, approval_data=approval_data),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )

    # New create request
    query = body.get("input") or body.get("query", "")
    thread_id = body.get("session_id") or body.get("thread_id") or str(uuid.uuid4())

    # Store MCP tokens from headers (mirrors /chat flow)
    _extract_mcp_token(request, body)

    model = _get_model()
    mcp_tools = _build_mcp_tools(body)
    agent = create_create_agent(model=model, mcp_tools=mcp_tools)
    _agent_cache[thread_id] = agent

    return StreamingResponse(
        create_generator(query=query, agent=agent, thread_id=thread_id),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


# ---------------------------------------------------------------------------
# Update endpoint (HITL)
# ---------------------------------------------------------------------------

@router.post("/update")
async def lc_wf_update(request: Request):
    """Update workflow — fetch current → HITL approval → execute via SSE."""
    body = await request.json()

    # Resume from HITL interrupt
    resume_thread = body.get("thread_id") or body.get("session_id")
    if body.get("resume") and resume_thread:
        thread_id = resume_thread
        approval_data = body.get("approval", {})
        agent = _agent_cache.get(thread_id)
        if not agent:
            return StreamingResponse(
                _error_stream("No active session found for this thread_id. Please start a new request."),
                media_type="text/event-stream",
                headers=_SSE_HEADERS,
            )
        return StreamingResponse(
            resume_generator(agent=agent, thread_id=thread_id, approval_data=approval_data),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )

    # New update request
    query = body.get("input") or body.get("query", "")
    thread_id = body.get("session_id") or body.get("thread_id") or str(uuid.uuid4())

    # Store MCP tokens from headers (mirrors /chat flow)
    _extract_mcp_token(request, body)

    model = _get_model()
    mcp_tools = _build_mcp_tools(body)
    agent = create_update_agent(model=model, mcp_tools=mcp_tools)
    _agent_cache[thread_id] = agent

    return StreamingResponse(
        create_generator(query=query, agent=agent, thread_id=thread_id),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _error_stream(message: str):
    yield sse_event("error", {"error": {"message": message}})
    yield sse_event("end", {"message": message})

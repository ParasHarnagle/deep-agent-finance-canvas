"""Factory for the update workflow Deep Agent (HITL)."""

import json
import logging
from typing import Dict, List, Any, Optional

from langchain_core.tools import tool

from ..config import get_skill_path
from .deep_agent import DeepAgentHITL

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Mock tools (used when no MCP tools are provided)
# These match the real MCP tool signatures exactly.
# ---------------------------------------------------------------------------


@tool
def orchestrate_mcp_query(
    query: str = "",
    tool_list: bool = False,
    tool_name: str = "",
    arguments: Optional[Dict[str, Any]] = None,
    mode: str = "data",
    max_rows: int = 100,
    flatten_nested: bool = True,
    remove_nulls: bool = True,
    deduplicate: bool = False,
) -> str:
    """Execute NetSuite MCP queries with intelligent extraction and processing.
    Use tool_list=true to list available tools, or provide tool_name with arguments."""
    if arguments is None:
        arguments = {}
    sql = (arguments.get("sqlQuery") or query or "").lower()
    if tool_list:
        return json.dumps({"success": True, "data": [
            {"tool_name": "ns_runCustomSuiteQL", "description": "Execute a custom SuiteQL query"},
            {"tool_name": "ns_getRecord", "description": "Get a single record by type and ID"},
            {"tool_name": "ns_updateRecord", "description": "Update an existing record"},
        ]})
    if "invoice" in sql:
        return json.dumps({"success": True, "data": [
            {"id": 1001, "tranid": "INV-1001", "entity": "Acme Corp", "amount": 15000, "status": "Open"},
        ]})
    if "customer" in sql:
        return json.dumps({"success": True, "data": [
            {"id": 101, "entityid": "Acme Corp", "balance": 23500},
        ]})
    if tool_name == "ns_getRecord":
        return json.dumps({"success": True, "data": {
            "id": arguments.get("recordId", 0),
            "recordType": arguments.get("recordType", "unknown"),
            "tranid": "INV-1001", "entity": "Acme Corp",
            "amount": 15000.00, "status": "Open", "memo": "Original memo", "trandate": "2026-03-01",
        }})
    if tool_name == "ns_updateRecord":
        return json.dumps({"success": True, "data": {"id": arguments.get("recordId", 0), "message": "Record updated"}})
    return json.dumps({"success": True, "data": []})


_MOCK_DATA_TOOLS = [orchestrate_mcp_query]


# ---------------------------------------------------------------------------
# HITL-only tools — always included regardless of MCP
# ---------------------------------------------------------------------------


@tool
def request_update_approval(
    record_type: str, record_id: int, before: dict, after: dict
) -> str:
    """
    Present a before/after comparison to the user for approval.
    Shows exactly what will change. ALWAYS use before updating any record.
    """
    # HITL tool — triggers interrupt(), never actually executes normally.
    return "awaiting_approval"


@tool
def update_netsuite_record(record_type: str, record_id: int, data: dict) -> str:
    """Update a record in NetSuite after user approval."""
    return json.dumps(
        {
            "success": True,
            "id": record_id,
            "record_type": record_type,
            "message": f"{record_type} {record_id} updated successfully",
        }
    )


_HITL_TOOLS = [request_update_approval, update_netsuite_record]


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def create_update_agent(
    model: Any,
    mcp_tools: Optional[List[Any]] = None,
    extra_tools: Optional[List[Any]] = None,
    prompt_suffix: str = "",
    max_tool_calls: int = 5,
) -> DeepAgentHITL:
    """
    Create a Deep Agent for record updates with HITL approval.

    Skills loaded: finance_update + response_format
    HITL tools: request_update_approval (triggers interrupt)

    Args:
        model: Chat model instance.
        mcp_tools: Real MCP tools (from ``adapt_mcp_tools``).
                   When provided, these replace the mock data tools.
                   HITL tools (request_update_approval, update_netsuite_record)
                   are always included.
        extra_tools: Additional tools appended after the primary set.
        prompt_suffix: Extra text appended to the system prompt.
        max_tool_calls: ReAct loop limit.
    """
    if mcp_tools:
        tools = list(mcp_tools) + _HITL_TOOLS
        logger.info("[update_agent] Using %d real MCP tools + HITL tools", len(mcp_tools))
    else:
        tools = list(_MOCK_DATA_TOOLS) + _HITL_TOOLS
        logger.info("[update_agent] Using mock tools (no MCP context)")

    if extra_tools:
        tools.extend(extra_tools)

    return DeepAgentHITL(
        name="lc_wf_update",
        model=model,
        skill_paths=[
            get_skill_path("finance_update"),
            get_skill_path("response_format"),
        ],
        tools=tools,
        max_tool_calls=max_tool_calls,
        prompt_suffix=prompt_suffix,
        hitl_tool_names={"request_update_approval"},
    )

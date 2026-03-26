"""Factory for the create workflow Deep Agent (HITL)."""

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
            {"tool_name": "ns_createRecord", "description": "Create a new record"},
        ]})
    if "customer" in sql:
        return json.dumps({"success": True, "data": [
            {"id": 101, "entityid": "Acme Corp", "companyname": "Acme Corporation"},
            {"id": 102, "entityid": "Tech Ltd", "companyname": "Tech Limited"},
            {"id": 103, "entityid": "Global Inc", "companyname": "Global Incorporated"},
        ]})
    if "item" in sql:
        return json.dumps({"success": True, "data": [
            {"id": 501, "itemid": "WIDGET-A", "displayname": "Widget Type A", "rate": 25.00},
            {"id": 502, "itemid": "WIDGET-B", "displayname": "Widget Type B", "rate": 45.00},
        ]})
    if "account" in sql:
        return json.dumps({"success": True, "data": [
            {"id": 1, "acctnumber": "1000", "acctname": "Accounts Receivable"},
            {"id": 54, "acctnumber": "4000", "acctname": "Revenue"},
        ]})
    if tool_name == "ns_createRecord":
        return json.dumps({"success": True, "data": {"id": 12345, "recordType": arguments.get("recordType", "unknown")}})
    return json.dumps({"success": True, "data": []})


_MOCK_DATA_TOOLS = [orchestrate_mcp_query]


# ---------------------------------------------------------------------------
# HITL-only tools — always included regardless of MCP
# ---------------------------------------------------------------------------


@tool
def request_create_approval(record_type: str, draft: dict) -> str:
    """
    Present a draft record to the user for approval before creation.
    The user will review fields and either approve or reject with modifications.
    ALWAYS use this tool before creating any record.
    """
    # This is a HITL tool — it triggers interrupt(), never actually executes.
    return "awaiting_approval"


@tool
def create_netsuite_record(record_type: str, data: dict) -> str:
    """Create a record in NetSuite after user approval."""
    return json.dumps(
        {
            "success": True,
            "id": 12345,
            "record_type": record_type,
            "message": f"{record_type} created successfully with ID 12345",
        }
    )


_HITL_TOOLS = [request_create_approval, create_netsuite_record]


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def create_create_agent(
    model: Any,
    mcp_tools: Optional[List[Any]] = None,
    extra_tools: Optional[List[Any]] = None,
    prompt_suffix: str = "",
    max_tool_calls: int = 5,
) -> DeepAgentHITL:
    """
    Create a Deep Agent for record creation with HITL approval.

    Skills loaded: finance_create + response_format
    HITL tools: request_create_approval (triggers interrupt)

    Args:
        model: Chat model instance.
        mcp_tools: Real MCP tools (from ``adapt_mcp_tools``).
                   When provided, these replace the mock data tools.
                   HITL tools (request_create_approval, create_netsuite_record)
                   are always included.
        extra_tools: Additional tools appended after the primary set.
        prompt_suffix: Extra text appended to the system prompt.
        max_tool_calls: ReAct loop limit.
    """
    if mcp_tools:
        tools = list(mcp_tools) + _HITL_TOOLS
        logger.info("[create_agent] Using %d real MCP tools + HITL tools", len(mcp_tools))
    else:
        tools = list(_MOCK_DATA_TOOLS) + _HITL_TOOLS
        logger.info("[create_agent] Using mock tools (no MCP context)")

    if extra_tools:
        tools.extend(extra_tools)

    return DeepAgentHITL(
        name="lc_wf_create",
        model=model,
        skill_paths=[
            get_skill_path("finance_create"),
            get_skill_path("response_format"),
        ],
        tools=tools,
        max_tool_calls=max_tool_calls,
        prompt_suffix=prompt_suffix,
        hitl_tool_names={"request_create_approval"},
    )

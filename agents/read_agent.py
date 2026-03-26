"""Factory for the read workflow Deep Agent."""

import json
import logging
from typing import Dict, List, Any, Optional

from langchain_core.tools import tool

from ..config import get_skill_path, get_lc_settings
from .deep_agent import DeepAgent

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Mock tools for local testing (used when no MCP tools are provided)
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
    Use tool_list=true to list available tools, or provide tool_name with arguments.
    Modes: 'data' returns rows, 'prepare' stores in CI for large datasets."""
    if arguments is None:
        arguments = {}

    if tool_list:
        return json.dumps({
            "success": True,
            "data": [
                {"tool_name": "ns_listAllReports", "description": "List all available standard reports"},
                {"tool_name": "ns_runReport", "description": "Run a standard report by reportId"},
                {"tool_name": "ns_runCustomSuiteQL", "description": "Execute a custom SuiteQL query"},
                {"tool_name": "ns_runSavedSearch", "description": "Execute a saved search"},
                {"tool_name": "ns_getRecord", "description": "Get a single record by type and ID"},
                {"tool_name": "ns_listSavedSearches", "description": "List available saved searches"},
                {"tool_name": "ns_getSubsidiaries", "description": "List subsidiaries"},
            ]
        })

    sql = (arguments.get("sqlQuery") or query or "").lower()
    if tool_name == "ns_listAllReports":
        return json.dumps({
            "success": True,
            "data": [
                {"reportId": -200, "title": "Income Statement", "has_subsidiary_filter": True},
                {"reportId": 292, "title": "Trial Balance", "has_subsidiary_filter": True},
                {"reportId": -201, "title": "Balance Sheet", "has_subsidiary_filter": True},
                {"reportId": -203, "title": "Cash Flow Statement", "has_subsidiary_filter": True},
            ]
        })

    if "aging" in sql or "receivable" in sql:
        return json.dumps({
            "success": True,
            "data": [
                {"bucket": "0-30 days", "amount": 124500, "count": 45},
                {"bucket": "31-60 days", "amount": 87300, "count": 23},
                {"bucket": "61-90 days", "amount": 45200, "count": 12},
                {"bucket": "90+ days", "amount": 85100, "count": 8},
            ],
            "metadata": {"tool_name": tool_name, "total_rows_available": 4, "data_truncated": False}
        })
    if "invoice" in sql:
        return json.dumps({
            "success": True,
            "data": [
                {"id": "INV-1001", "customer": "Acme Corp", "amount": 15000, "status": "Open", "due_date": "2026-04-15"},
                {"id": "INV-1002", "customer": "Tech Ltd", "amount": 8500, "status": "Overdue", "due_date": "2026-03-01"},
                {"id": "INV-1003", "customer": "Global Inc", "amount": 22000, "status": "Open", "due_date": "2026-04-30"},
            ],
            "metadata": {"tool_name": tool_name, "total_rows_available": 3, "data_truncated": False}
        })
    if "revenue" in sql or "income" in sql or tool_name == "ns_runReport":
        return json.dumps({
            "success": True,
            "data": [
                {"account": "Revenue", "amount": 1450000, "type": "Income"},
                {"account": "Cost of Goods Sold", "amount": 880000, "type": "COGS"},
                {"account": "Operating Expenses", "amount": 320000, "type": "Expense"},
                {"account": "Net Income", "amount": 250000, "type": "Summary"},
            ],
            "metadata": {"tool_name": tool_name, "total_rows_available": 4, "data_truncated": False}
        })

    return json.dumps({
        "success": True,
        "data": [{"message": "No data found for this query."}],
        "metadata": {"tool_name": tool_name, "total_rows_available": 0, "data_truncated": False}
    })


@tool
def analyze_dataset(
    dataset_id: str,
    analysis_code: str,
    analysis_query: str = "",
) -> str:
    """Run pandas analysis on a prepared dataset. Use after orchestrate_mcp_query with mode='prepare'."""
    return json.dumps({
        "success": True,
        "result": {"message": "Mock: analysis_code executed on dataset " + dataset_id},
    })


_MOCK_TOOLS = [orchestrate_mcp_query, analyze_dataset]


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def create_read_agent(
    model: Any,
    mcp_tools: Optional[List[Any]] = None,
    extra_tools: Optional[List[Any]] = None,
    prompt_suffix: str = "",
    max_tool_calls: int = 15,
    prompt_variables: Optional[Dict[str, str]] = None,
) -> DeepAgent:
    """
    Create a Deep Agent for read-only workflows.

    Skills loaded: finance_read + response_format

    Args:
        model: Chat model instance.
        mcp_tools: Real MCP tools (from ``adapt_mcp_tools``).
                   When provided, these replace the mock tools.
                   When ``None``, mock tools are used for local dev.
        extra_tools: Additional tools appended after the primary set
                     (e.g. episodic memory write tool).
        prompt_suffix: Extra text appended to the system prompt.
        max_tool_calls: ReAct loop limit.
        prompt_variables: Dict of ``{{KEY}} → value`` substitutions for the
                          SKILL.md template (few-shot, episodic, etc.).
    """
    if mcp_tools:
        tools = list(mcp_tools)
        logger.info("[read_agent] Using %d real MCP tools", len(mcp_tools))
    else:
        tools = list(_MOCK_TOOLS)
        logger.info("[read_agent] Using mock tools (no MCP context)")

    if extra_tools:
        tools.extend(extra_tools)

    return DeepAgent(
        name="lc_wf_read",
        model=model,
        skill_paths=[
            get_skill_path("finance_read"),
        ],
        tools=tools,
        max_tool_calls=max_tool_calls,
        prompt_suffix=prompt_suffix,
        prompt_variables=prompt_variables,
    )

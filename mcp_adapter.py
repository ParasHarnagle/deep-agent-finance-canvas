"""
MCP → LangChain Tool Adapter
=============================
Converts ``agent_squad.AgentTool`` objects (returned by
``create_mcp_orchestrator_tool``) into LangChain ``StructuredTool`` instances
that LangGraph's ``model.bind_tools()`` understands.

Usage::

    from execution_layer.mcp import create_mcp_orchestrator_tool
    from lc_workflows.mcp_adapter import adapt_mcp_tools

    agent_tools = create_mcp_orchestrator_tool(client_id, session_id, "ns", user_id)
    lc_tools   = adapt_mcp_tools(agent_tools)
    # lc_tools is List[StructuredTool] — pass straight to DeepAgent(tools=...)
"""

import logging
from typing import Any, Dict, List, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, create_model

logger = logging.getLogger(__name__)

# JSON schema type → Python type
_JSON_TYPE_MAP: Dict[str, type] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "object": dict,
    "array": list,
}


def _build_args_schema(
    tool_name: str,
    properties: Dict[str, Dict],
    required: List[str],
) -> type:
    """
    Dynamically build a Pydantic model from the AgentTool's JSON-schema-like
    ``properties`` dict so that LangChain can advertise the schema to the LLM.
    """
    fields: dict = {}
    for field_name, field_spec in properties.items():
        py_type = _JSON_TYPE_MAP.get(field_spec.get("type", "string"), Any)
        desc = field_spec.get("description", "")
        if field_name in required:
            fields[field_name] = (py_type, Field(description=desc))
        else:
            fields[field_name] = (
                Optional[py_type],
                Field(default=None, description=desc),
            )

    # create_model returns a proper Pydantic BaseModel subclass
    return create_model(f"{tool_name}_Args", **fields)


def adapt_agent_tool(agent_tool: Any) -> StructuredTool:
    """
    Convert a single ``agent_squad.AgentTool`` into a LangChain
    ``StructuredTool``.

    AgentTool._wrap_function always returns an async wrapper, so we pass
    the func as ``coroutine`` so LangChain invokes it with ``await``.
    """
    schema = _build_args_schema(
        agent_tool.name,
        agent_tool.properties or {},
        agent_tool.required or [],
    )

    tool = StructuredTool(
        name=agent_tool.name,
        description=agent_tool.func_description,
        args_schema=schema,
        coroutine=agent_tool.func,
    )

    logger.info(
        "[mcp_adapter] Adapted tool %s (%d params)",
        agent_tool.name,
        len(agent_tool.properties or {}),
    )
    return tool


def adapt_mcp_tools(agent_tools_container: Any) -> List[StructuredTool]:
    """
    Convert an ``AgentTools`` container (as returned by
    ``create_mcp_orchestrator_tool``) into a list of LangChain
    ``StructuredTool`` instances.

    Args:
        agent_tools_container: ``AgentTools`` object with ``.tools`` list.

    Returns:
        List of ``StructuredTool`` ready for ``DeepAgent(tools=...)``.
    """
    converted: List[StructuredTool] = []
    for at in agent_tools_container.tools:
        try:
            converted.append(adapt_agent_tool(at))
        except Exception:
            logger.exception("[mcp_adapter] Failed to adapt tool %s", at.name)

    logger.info(
        "[mcp_adapter] Adapted %d / %d MCP tools",
        len(converted),
        len(agent_tools_container.tools),
    )
    return converted

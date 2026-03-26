"""
LangChain Workflows (lc_workflows)
===================================

Isolated workflow agent system using Deep Agents pattern on LangGraph.
Designed to be stitched into the MAO FastAPI app via the routes module.

Architecture:
    - Deep Agents with SKILL.md-based prompt composition
    - LangGraph StateGraph for agent execution
    - SSE streaming to plain React frontend
    - HITL via LangGraph interrupt() for create/update workflows
    - Dynamic HTML rendering in sandboxed iframes
    - MCP tool adapter converts AgentTool → LangChain StructuredTool

Stitching into MAO:
    from lc_workflows.routes import router
    app.include_router(router)

Standalone testing:
    cd lc_workflows && python server.py

Using real MCP tools (pass these in the POST body):
    {
        "query": "Show AR aging",
        "client_id": "...",
        "session_id": "...",
        "client_type": "ns",
        "user_id": "..."
    }
"""

#!/usr/bin/env python3
"""Quick smoke test for the import fix."""
from lc_workflows._import_fix import ensure_mcp_imports
ensure_mcp_imports()
from execution_layer.mcp import create_mcp_orchestrator_tool
print("SUCCESS:", type(create_mcp_orchestrator_tool))

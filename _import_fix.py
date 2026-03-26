"""
Import chain fix for loading execution_layer.mcp without triggering
the full app → Settings() chain.

The problematic import chain:
  execution_layer.mcp → mcp_client → token_provider → utils.token_manager
      → utils/__init__.py   ← imports strands_agent → app.services → app.agents (crash)

Fix: Register ``utils`` as a bare package (skip __init__.py) and pre-load
``utils.token_manager`` and ``utils.time_profile`` so that downstream code
finds them in ``sys.modules`` without running the heavy ``__init__.py``.

Usage:
    from lc_workflows._import_fix import ensure_mcp_imports
    ensure_mcp_imports()
    from execution_layer.mcp import create_mcp_orchestrator_tool
"""

import importlib.util
import logging
import os
import sys
import types

logger = logging.getLogger(__name__)

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_done = False


def _load_submodule(parent_name: str, mod_name: str, file_path: str):
    """Load a single .py file directly into sys.modules."""
    fqn = f"{parent_name}.{mod_name}" if parent_name else mod_name
    if fqn in sys.modules:
        return sys.modules[fqn]
    spec = importlib.util.spec_from_file_location(fqn, file_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[fqn] = mod
    spec.loader.exec_module(mod)
    return mod


def ensure_mcp_imports():
    """Pre-load modules to break the circular import chain.

    After calling this function, ``from execution_layer.mcp import
    create_mcp_orchestrator_tool`` will succeed.
    """
    global _done
    if _done:
        return

    # Load .env so we pick up app, environment, LOCAL_DEV, AWS creds, etc.
    # Mirrors what app/main.py does at startup.
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    # Fallbacks only if .env is missing; real values come from .env
    os.environ.setdefault("app", "my-deep-agent-app")
    os.environ.setdefault("environment", "dev")
    os.environ.setdefault("LOCAL_DEV", "true")

    utils_dir = os.path.join(_BASE, "utils")
    mcp_dir = os.path.join(_BASE, "mcp_client")

    # 1. Register ``mcp_client`` as a bare package — skips __init__.py which
    #    re-exports from factory and triggers a circular import chain.
    if "mcp_client" not in sys.modules:
        pkg = types.ModuleType("mcp_client")
        pkg.__path__ = [mcp_dir]
        pkg.__package__ = "mcp_client"
        sys.modules["mcp_client"] = pkg

    # 2. Register ``utils`` as a bare package — skips __init__.py which imports
    #    strands_agent and cascades through the entire app.
    if "utils" not in sys.modules:
        pkg = types.ModuleType("utils")
        pkg.__path__ = [utils_dir]
        pkg.__package__ = "utils"
        sys.modules["utils"] = pkg

    # 3. Pre-load leaf submodules (no problematic deps)
    _load_submodule("mcp_client", "types",
                    os.path.join(mcp_dir, "types.py"))
    _load_submodule("mcp_client", "token_validator",
                    os.path.join(mcp_dir, "token_validator.py"))

    # 4. Pre-load utils submodules needed by mcp_client / orchestrator
    _load_submodule("utils", "token_manager",
                    os.path.join(utils_dir, "token_manager.py"))
    _load_submodule("utils", "time_profile",
                    os.path.join(utils_dir, "time_profile.py"))

    # 5. Pre-load the rest of mcp_client in dependency order
    _load_submodule("mcp_client", "config",
                    os.path.join(mcp_dir, "config.py"))
    _load_submodule("mcp_client", "token_provider",
                    os.path.join(mcp_dir, "token_provider.py"))
    _load_submodule("mcp_client", "endpoints",
                    os.path.join(mcp_dir, "endpoints.py"))
    _load_submodule("mcp_client", "session_store",
                    os.path.join(mcp_dir, "session_store.py"))
    _load_submodule("mcp_client", "protocol",
                    os.path.join(mcp_dir, "protocol.py"))
    _load_submodule("mcp_client", "factory",
                    os.path.join(mcp_dir, "factory.py"))

    # Re-export on the package so ``from mcp_client.factory import ...`` works
    mcp_pkg = sys.modules["mcp_client"]
    mcp_pkg.make_mcp_client = sys.modules["mcp_client.factory"].make_mcp_client

    _done = True
    logger.info("[_import_fix] MCP import chain pre-loaded successfully")

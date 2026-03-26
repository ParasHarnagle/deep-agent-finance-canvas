"""
Dynamic context loader — few-shot prompts, episodic memory, client-specific prompt.

Mirrors the injection pipeline in ``app/agents/finance_agent.py →
setup_finance_supervisor_system_ct()`` but adapted for the lc_workflows
LangGraph-based agents.

Usage::

    from lc_workflows.context_loader import load_dynamic_context, create_episodic_memory_lc_tool

    ctx = await load_dynamic_context(
        query=query, client_id=client_id, client_type=client_type,
        session_id=session_id, chat_id=chat_id,
    )
    # ctx["few_shot_examples"]       → str  (formatted few-shot examples)
    # ctx["episodic_context"]         → str  (semantic episodic memory)
    # ctx["formatted_history_fin"]    → str  (recent session episodes, JSON)
    # ctx["client_specific_prompt"]   → str  (S3 text)
    # ctx["current_date"]             → str  (YYYY-MM-DD)
    # ctx["episodic_memory_store"]    → EpisodicMemoryStore | None

    tool = create_episodic_memory_lc_tool(ctx["episodic_memory_store"])
"""

import importlib
import importlib.util
import json
import logging
import os
import sys
import types
from datetime import datetime
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------------------
# Import shimming (extends _import_fix pattern)
# ---------------------------------------------------------------------------

_context_imports_done = False


def _load_submodule(parent_name: str, mod_name: str, file_path: str):
    """Load a single .py file into sys.modules under *parent_name.mod_name*."""
    fqn = f"{parent_name}.{mod_name}" if parent_name else mod_name
    if fqn in sys.modules:
        return sys.modules[fqn]
    spec = importlib.util.spec_from_file_location(fqn, file_path)
    if spec is None:
        raise ImportError(f"Cannot find module spec for {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[fqn] = mod
    spec.loader.exec_module(mod)
    return mod


def _ensure_bare_package(name: str, path: str):
    """Register a namespace package without executing its __init__.py."""
    if name not in sys.modules:
        pkg = types.ModuleType(name)
        pkg.__path__ = [path]
        pkg.__package__ = name
        sys.modules[name] = pkg


def ensure_context_imports():
    """Pre-load modules needed by the context loader.

    Shims:
    - ``app.services`` as a bare package (avoids response_generators cascade)
    - ``db_doc`` as a bare namespace (no __init__.py in source)
    Then loads only the leaf modules we need.
    """
    global _context_imports_done
    if _context_imports_done:
        return
    # Ensure core env vars (same as _import_fix)
    from ._import_fix import ensure_mcp_imports
    ensure_mcp_imports()

    app_dir = os.path.join(_BASE, "app")
    services_dir = os.path.join(app_dir, "services")
    db_doc_dir = os.path.join(_BASE, "db_doc")

    # --- app (light __init__.py — safe to let run) ---
    if "app" not in sys.modules:
        _ensure_bare_package("app", app_dir)

    # --- app.services — skip __init__ (imports response_generators → heavy) ---
    _ensure_bare_package("app.services", services_dir)

    # --- db_doc (no __init__.py in repo) ---
    _ensure_bare_package("db_doc", db_doc_dir)

    # --- Leaf modules (dependency order) ---
    _load_submodule(
        "db_doc", "ingestion_persistent_mem",
        os.path.join(db_doc_dir, "ingestion_persistent_mem.py"),
    )
    _load_submodule(
        "db_doc", "fewshot_vec_s3",
        os.path.join(db_doc_dir, "fewshot_vec_s3.py"),
    )
    _load_submodule(
        "app.services", "fewshot_service",
        os.path.join(services_dir, "fewshot_service.py"),
    )
    _load_submodule(
        "app.services", "episodicmemory_store",
        os.path.join(services_dir, "episodicmemory_store.py"),
    )

    _context_imports_done = True


# ---------------------------------------------------------------------------
# Episodic context retrieval (inlined from app/tools/episodic_memory_tool.py
# to avoid importing agent_squad at module level)
# ---------------------------------------------------------------------------

async def _get_episodic_context(
    episodic_store: Any,
    query: str,
    top_k: int = 2,
    min_similarity: float = 0.7,
) -> str:
    """Retrieve and format similar episodic memories for prompt injection."""
    try:
        similar_episodes = episodic_store.retrieve_similar_episodes(
            query, top_k=top_k, min_similarity=min_similarity,
        )
        if not similar_episodes and min_similarity > 0.5:
            logger.info(
                "No episodic hits at min_similarity=%.2f; retrying at 0.5",
                min_similarity,
            )
            similar_episodes = episodic_store.retrieve_similar_episodes(
                query, top_k=top_k, min_similarity=0.5,
            )
        if not similar_episodes:
            logger.info("No similar episodic memories found.")
            return ""

        parts = ["Similar past reasoning episodes:"]
        for i, ep in enumerate(similar_episodes, 1):
            parts.append(
                f"\nEpisode {i} (similarity: {ep.get('similarity_score', 0):.2f}):\n"
                f"Query: {ep.get('user_query', '')}\n"
                f"Memory: {json.dumps(ep.get('episode_memory', []), indent=2)}"
            )
        return "\n".join(parts)
    except Exception as exc:
        logger.warning("Episodic context retrieval failed: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# Client-specific prompt from S3
# ---------------------------------------------------------------------------

def _read_text_from_s3(s3_path: str) -> str:
    """Read a UTF-8 text object from ``s3://bucket/key``."""
    import boto3
    from urllib.parse import urlparse

    parsed = urlparse(s3_path)
    if parsed.scheme != "s3":
        raise ValueError(f"Invalid S3 URI: {s3_path}")
    bucket = parsed.netloc
    key = parsed.path.lstrip("/")
    s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-east-1"))
    obj = s3.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read().decode("utf-8")


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def load_dynamic_context(
    query: str,
    client_id: str,
    client_type: str,
    session_id: str,
    chat_id: str,
) -> Dict[str, Any]:
    """Load few-shot, episodic memory, and client prompt — same data the /chat
    endpoint injects into ``{{FEW_SHOT}}``, ``{{HISTORY}}``,
    ``{{PERSISTENT_MEMORY_SQL}}``, and ``{{CLIENT_SPECIFIC_PROMPT}}``.

    Returns a dict suitable for passing as ``prompt_variables`` to
    ``DeepAgent``.

    Every section is best-effort: failures log a warning and return an empty
    string so the agent can still run.
    """
    ensure_context_imports()

    app_name = os.environ.get("app", "my-deep-agent-app")
    environment = os.environ.get("environment", "dev")
    current_date = datetime.utcnow().strftime("%Y-%m-%d")

    ctx: Dict[str, Any] = {
        "few_shot_examples": "",
        "episodic_context": "",
        "formatted_history_fin": "",
        "client_specific_prompt": "",
        "current_date": current_date,
        "episodic_memory_store": None,
    }

    # ------------------------------------------------------------------
    # 1. Episodic memory store + session history
    # ------------------------------------------------------------------
    episodic_store = None
    try:
        from app.services.episodicmemory_store import EpisodicMemoryStore

        episodic_store = EpisodicMemoryStore(
            user_input=query,
            client_id=client_id,
            client_type=client_type,
            session_id=session_id,
            chat_id=chat_id,
            agent_name="fin",
        )
        ctx["episodic_memory_store"] = episodic_store

        recent_eps = episodic_store.get_recent_episodes_for_session(session_id, n=3)
        ctx["formatted_history_fin"] = json.dumps(recent_eps, ensure_ascii=False, indent=2)
        logger.info(
            "[context_loader] Loaded %d recent episodes for session %s",
            len(recent_eps), session_id,
        )
    except Exception as exc:
        logger.warning("[context_loader] Episodic session history failed: %s", exc)

    # ------------------------------------------------------------------
    # 2. Few-shot examples (vector similarity search)
    # ------------------------------------------------------------------
    try:
        from app.services.fewshot_service import load_and_retrieve_few_shots

        s3_fewshot_uri = (
            f"s3://{app_name}-{environment}-{client_id}-bucket"
            f"/FewShots/{client_type}/kb-few-shot.json"
        )
        few_shot_examples, few_shot_meta = load_and_retrieve_few_shots(
            client_id=client_id,
            client_type=client_type,
            query=query,
            s3_fewshot_uri=s3_fewshot_uri,
            top_k=3,
            min_similarity=0.0,
        )
        ctx["few_shot_examples"] = few_shot_examples
        if few_shot_meta.get("success"):
            logger.info(
                "[context_loader] Few-shot: %d examples (%.0f ms)",
                few_shot_meta["examples_count"],
                few_shot_meta["total_time_ms"],
            )
        else:
            logger.warning(
                "[context_loader] Few-shot retrieval unsuccessful: %s",
                few_shot_meta.get("error"),
            )
    except Exception as exc:
        logger.warning("[context_loader] Few-shot loading failed: %s", exc)

    # ------------------------------------------------------------------
    # 3. Semantic episodic context (vector similarity)
    # ------------------------------------------------------------------
    if episodic_store:
        ctx["episodic_context"] = await _get_episodic_context(
            episodic_store, query, top_k=2, min_similarity=0.7,
        )

    # ------------------------------------------------------------------
    # 4. Client-specific prompt from S3
    # ------------------------------------------------------------------
    try:
        s3_prompt_uri = (
            f"s3://{app_name}-{environment}-{client_id}-bucket"
            f"/ClientSpecificPrompts/{client_type}/client-prompt.txt"
        )
        ctx["client_specific_prompt"] = _read_text_from_s3(s3_prompt_uri)
        logger.info(
            "[context_loader] Client prompt loaded (%d chars)",
            len(ctx["client_specific_prompt"]),
        )
    except Exception as exc:
        logger.warning("[context_loader] Client-specific prompt failed: %s", exc)

    return ctx


# ---------------------------------------------------------------------------
# Episodic memory WRITE tool (LangChain StructuredTool)
# ---------------------------------------------------------------------------

def create_episodic_memory_lc_tool(episodic_memory_store: Any):
    """Wrap ``EpisodicMemoryStore.store_episode()`` as a LangChain
    ``StructuredTool`` so the DeepAgent can persist episodes at runtime.

    Returns ``None`` if the store is not available.
    """
    if episodic_memory_store is None:
        return None

    from langchain_core.tools import StructuredTool
    from pydantic import BaseModel, Field

    class StoreEpisodicMemoryInput(BaseModel):
        user_query: str = Field(description="The original user question")
        episode_memory: str = Field(
            description="JSON string of the complete episode memory data"
        )
        agent_confidence_score: float = Field(
            description="Confidence score for the final response (0.0 to 1.0)",
            ge=0.0,
            le=1.0,
        )

    async def _store(
        user_query: str,
        episode_memory: str,
        agent_confidence_score: float,
    ) -> str:
        try:
            import ast as _ast

            if isinstance(episode_memory, str):
                try:
                    data = json.loads(episode_memory)
                except json.JSONDecodeError:
                    data = _ast.literal_eval(episode_memory)
            else:
                data = episode_memory

            result = episodic_memory_store.store_episode(
                user_input=user_query,
                episode_memory=data,
                Agent_confidence_Score=agent_confidence_score,
            )
            return json.dumps({
                "success": True,
                "episode_id": result.get("episode_id"),
                "message": "Episodic memory stored successfully",
            })
        except Exception as exc:
            return json.dumps({
                "success": False,
                "error": f"Failed to store episodic memory: {exc}",
            })

    return StructuredTool.from_function(
        coroutine=_store,
        name="store_episodic_memory",
        description=(
            "Store the current reasoning episode in episodic memory for "
            "future learning. Pass the complete episode data as a JSON string."
        ),
        args_schema=StoreEpisodicMemoryInput,
    )

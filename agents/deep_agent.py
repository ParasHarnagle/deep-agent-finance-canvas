"""
Deep Agent — LangGraph-based agent with Skills pattern.

Implements the Agent Skills Specification (agentskills.io):
- Skills are folders containing SKILL.md instruction files
- System prompt is composed by loading and concatenating skills
- Uses LangGraph StateGraph for ReAct execution loop
- DeepAgentHITL adds interrupt()-based human-in-the-loop support

Streaming uses ``astream_events(version="v2")`` and reads ``chunk.text``
on each ``AIMessageChunk``.  The ``.text`` property is provided by
``langchain-core`` and transparently handles both plain-string content
(``ChatAnthropic``) and Bedrock content-block lists
(``ChatBedrockConverse``), so no manual extraction is needed.
"""

import json
import logging
import operator
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, TypedDict, Annotated

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    AIMessageChunk,
    SystemMessage,
    ToolMessage,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

class AgentState(TypedDict):
    """State schema for the Deep Agent graph."""

    messages: Annotated[Sequence[BaseMessage], operator.add]
    tool_call_count: int


# ---------------------------------------------------------------------------
# Base Deep Agent (read-only workflows)
# ---------------------------------------------------------------------------

class DeepAgent:
    """
    Base Deep Agent: loads skills → composes system prompt → runs ReAct loop.

    Usage::

        agent = DeepAgent(
            name="reader",
            model=ChatBedrockConverse(...),
            skill_paths=["./skills/finance_read", "./skills/response_format"],
            tools=[execute_suiteql, ...],
        )
        async for event in agent.astream("Show me AR aging"):
            print(event)
    """

    def __init__(
        self,
        name: str,
        model: Any,
        skill_paths: List[str],
        tools: List[Any] = None,
        max_tool_calls: int = 5,
        prompt_suffix: str = "",
        prompt_variables: Optional[Dict[str, str]] = None,
    ):
        self.name = name
        self.tools = tools or []
        self.max_tool_calls = max_tool_calls

        # 1. Load skills into system prompt
        self.system_prompt = self._load_skills(skill_paths)
        if prompt_suffix:
            self.system_prompt += "\n\n" + prompt_suffix

        # 2. Replace {{VARIABLE}} placeholders with dynamic context
        if prompt_variables:
            self.system_prompt = self._apply_prompt_variables(
                self.system_prompt, prompt_variables
            )

        # 3. Bind tools to model
        self.model = model.bind_tools(self.tools) if self.tools else model

        # 4. Build graph
        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()

    # ------------------------------------------------------------------ skills
    def _load_skills(self, skill_paths: List[str]) -> str:
        """Load and concatenate SKILL.md files from each skill directory."""
        sections: list[str] = []
        for sp in skill_paths:
            skill_md = Path(sp) / "SKILL.md"
            if skill_md.exists():
                content = skill_md.read_text(encoding="utf-8").strip()
                sections.append(content)
                logger.info(
                    "[DeepAgent:%s] Loaded skill %s (%d chars)",
                    self.name,
                    skill_md,
                    len(content),
                )
            else:
                logger.warning(
                    "[DeepAgent:%s] SKILL.md not found at %s", self.name, skill_md
                )
        return "\n\n---\n\n".join(sections)

    # -------------------------------------------------------- prompt variables
    @staticmethod
    def _apply_prompt_variables(template: str, variables: Dict[str, str]) -> str:
        """Replace ``{{KEY}}`` placeholders with values from *variables*.

        Uses the same mustache-style convention as agent_squad's
        ``custom_system_prompt.variables`` dict.  Unknown placeholders
        are left in place.
        """
        result = template
        for key, value in variables.items():
            placeholder = "{{" + key + "}}"
            result = result.replace(placeholder, value or "")
        return result
        return "\n\n---\n\n".join(sections)

    # ------------------------------------------------------------------ graph
    def _build_graph(self):
        graph = StateGraph(AgentState)

        graph.add_node("agent", self._agent_node)
        if self.tools:
            graph.add_node("tools", self._tool_node)
            graph.add_edge(START, "agent")
            graph.add_conditional_edges(
                "agent", self._route, {"tools": "tools", END: END}
            )
            graph.add_edge("tools", "agent")
        else:
            graph.add_edge(START, "agent")
            graph.add_edge("agent", END)

        return graph.compile(checkpointer=self.checkpointer)

    # ------------------------------------------------------------------ nodes
    async def _agent_node(self, state: AgentState) -> dict:
        """Invoke the LLM with system prompt + conversation."""
        messages = [SystemMessage(content=self.system_prompt)] + list(
            state["messages"]
        )
        response = await self.model.ainvoke(messages)
        new_tc = (
            len(response.tool_calls)
            if hasattr(response, "tool_calls") and response.tool_calls
            else 0
        )
        return {
            "messages": [response],
            "tool_call_count": state.get("tool_call_count", 0) + new_tc,
        }

    async def _tool_node(self, state: AgentState) -> dict:
        """Execute every pending tool call."""
        last = state["messages"][-1]
        results: list[ToolMessage] = []

        for tc in last.tool_calls if hasattr(last, "tool_calls") else []:
            tool = next((t for t in self.tools if t.name == tc["name"]), None)
            if tool:
                try:
                    result = await tool.ainvoke(tc["args"])
                except Exception as exc:
                    result = f"Tool error: {exc}"
                results.append(
                    ToolMessage(content=str(result), tool_call_id=tc["id"])
                )
            else:
                results.append(
                    ToolMessage(
                        content=f"Unknown tool: {tc['name']}", tool_call_id=tc["id"]
                    )
                )
        return {"messages": results}

    # ------------------------------------------------------------------ routing
    def _route(self, state: AgentState) -> str:
        last = state["messages"][-1]
        has_calls = hasattr(last, "tool_calls") and last.tool_calls
        tc_count = state.get("tool_call_count", 0)
        over_limit = tc_count >= self.max_tool_calls
        if over_limit:
            logger.warning(
                "[DeepAgent:%s] Tool call limit reached (%d/%d) — ending loop",
                self.name, tc_count, self.max_tool_calls,
            )
            return END
        if not has_calls:
            return END
        return "tools"

    # ------------------------------------------------------------------ stream
    async def astream(self, query: str, thread_id: str = "default"):
        """
        Stream agent execution.  Yields dicts::

            {"type": "delta",      "content": "text chunk"}
            {"type": "tool_start", "name": "tool_name"}
            {"type": "tool_end",   "name": "tool_name"}
            {"type": "done"}

        Uses ``chunk.text`` (a LangChain property on ``AIMessageChunk``)
        which transparently handles both ``ChatAnthropic`` (str content)
        and ``ChatBedrockConverse`` (list-of-content-blocks).
        """
        config = {"configurable": {"thread_id": thread_id}}
        initial = {
            "messages": [HumanMessage(content=query)],
            "tool_call_count": 0,
        }

        async for event in self.graph.astream_events(
            initial, config, version="v2"
        ):
            kind = event["event"]
            if kind == "on_chat_model_stream":
                chunk = event["data"].get("chunk")
                if chunk:
                    text = chunk.text
                    if text:
                        yield {"type": "delta", "content": text}
            elif kind == "on_tool_start":
                yield {"type": "tool_start", "name": event.get("name", "")}
            elif kind == "on_tool_end":
                yield {"type": "tool_end", "name": event.get("name", "")}

        yield {"type": "done"}


# ---------------------------------------------------------------------------
# HITL variant (create / update workflows)
# ---------------------------------------------------------------------------

class DeepAgentHITL(DeepAgent):
    """
    Deep Agent with Human-in-the-Loop support.

    Tool calls whose names appear in ``hitl_tool_names`` trigger a LangGraph
    ``interrupt()`` instead of executing.  The caller receives the interrupt
    payload, forwards it to the frontend, and resumes after user approval
    via ``aresume()``.
    """

    def __init__(self, *args, hitl_tool_names: set = None, **kwargs):
        self.hitl_tool_names = hitl_tool_names or set()
        super().__init__(*args, **kwargs)

    # Override tool node to intercept HITL tools ---------------------------
    async def _tool_node(self, state: AgentState) -> dict:
        last = state["messages"][-1]
        results: list[ToolMessage] = []

        for tc in last.tool_calls if hasattr(last, "tool_calls") else []:
            if tc["name"] in self.hitl_tool_names:
                # ---- HITL: pause graph and surface to frontend ----
                approval = interrupt(
                    {
                        "tool_name": tc["name"],
                        "tool_call_id": tc["id"],
                        "draft": tc["args"],
                    }
                )
                # When graph resumes, `approval` contains the user response
                results.append(
                    ToolMessage(
                        content=(
                            json.dumps(approval)
                            if isinstance(approval, dict)
                            else str(approval)
                        ),
                        tool_call_id=tc["id"],
                    )
                )
            else:
                # ---- Normal execution ----
                tool = next((t for t in self.tools if t.name == tc["name"]), None)
                if tool:
                    try:
                        result = await tool.ainvoke(tc["args"])
                    except Exception as exc:
                        result = f"Tool error: {exc}"
                    results.append(
                        ToolMessage(content=str(result), tool_call_id=tc["id"])
                    )
                else:
                    results.append(
                        ToolMessage(
                            content=f"Unknown tool: {tc['name']}",
                            tool_call_id=tc["id"],
                        )
                    )

        return {"messages": results}

    # Override stream to detect interrupts ----------------------------------
    async def astream(self, query: str, thread_id: str = "default"):
        """
        Stream with HITL support.  Additional yield type::

            {"type": "hitl_request", "data": {...}, "thread_id": "..."}
        """
        config = {"configurable": {"thread_id": thread_id}}
        initial = {
            "messages": [HumanMessage(content=query)],
            "tool_call_count": 0,
        }

        async for event in self.graph.astream_events(
            initial, config, version="v2"
        ):
            kind = event["event"]
            if kind == "on_chat_model_stream":
                chunk = event["data"].get("chunk")
                if chunk:
                    text = chunk.text
                    if text:
                        yield {"type": "delta", "content": text}
            elif kind == "on_tool_start":
                yield {"type": "tool_start", "name": event.get("name", "")}
            elif kind == "on_tool_end":
                yield {"type": "tool_end", "name": event.get("name", "")}

        # Check if graph was interrupted (HITL)
        state = await self.graph.aget_state(config)
        if state.next:  # pending nodes → graph is suspended
            for task in state.tasks:
                if hasattr(task, "interrupts") and task.interrupts:
                    for intr in task.interrupts:
                        yield {
                            "type": "hitl_request",
                            "data": intr.value,
                            "thread_id": thread_id,
                        }

        yield {"type": "done"}

    async def aresume(self, approval_data: Any, thread_id: str):
        """Resume after HITL interrupt with the user's approval / rejection."""
        config = {"configurable": {"thread_id": thread_id}}

        async for event in self.graph.astream_events(
            Command(resume=approval_data), config, version="v2"
        ):
            kind = event["event"]
            if kind == "on_chat_model_stream":
                chunk = event["data"].get("chunk")
                if chunk:
                    text = chunk.text
                    if text:
                        yield {"type": "delta", "content": text}
            elif kind == "on_tool_start":
                yield {"type": "tool_start", "name": event.get("name", "")}
            elif kind == "on_tool_end":
                yield {"type": "tool_end", "name": event.get("name", "")}

        # Another HITL interrupt may follow (e.g. retry with corrections)
        state = await self.graph.aget_state(config)
        if state.next:
            for task in state.tasks:
                if hasattr(task, "interrupts") and task.interrupts:
                    for intr in task.interrupts:
                        yield {
                            "type": "hitl_request",
                            "data": intr.value,
                            "thread_id": thread_id,
                        }

        yield {"type": "done"}

"""Test script to discover how LangGraph streams tokens from ChatBedrockConverse."""
import asyncio
import operator
from typing import TypedDict, Annotated, Sequence

from langchain_aws import ChatBedrockConverse
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver


class AgentState(TypedDict):
    messages: Annotated[Sequence, operator.add]


model = ChatBedrockConverse(
    model="us.anthropic.claude-sonnet-4-5-20250929-v1:0",
    region_name="us-east-1",
    temperature=0.1,
    max_tokens=100,
)


async def agent_node(state: AgentState):
    msgs = [SystemMessage(content="You are helpful.")] + list(state["messages"])
    response = await model.ainvoke(msgs)
    return {"messages": [response]}


graph = StateGraph(AgentState)
graph.add_node("agent", agent_node)
graph.add_edge(START, "agent")
graph.add_edge("agent", END)
compiled = graph.compile(checkpointer=MemorySaver())


async def main():
    initial = {"messages": [HumanMessage(content="Say hello in one word")]}

    # --- Test 1: astream_events v2 ---
    print("=== astream_events v2 ===")
    config1 = {"configurable": {"thread_id": "t1"}}
    async for event in compiled.astream_events(initial, config1, version="v2"):
        kind = event["event"]
        if kind == "on_chat_model_stream":
            chunk = event["data"].get("chunk")
            if chunk:
                c = chunk.content
                t = getattr(chunk, "text", "N/A")
                print(f"  content type={type(c).__name__} val={repr(c)[:200]}")
                print(f"  .text={repr(t)[:200]}")
        elif kind in ("on_chat_model_start", "on_chat_model_end"):
            print(f"  [{kind}]")

    # --- Test 2: astream with stream_mode="messages" ---
    print("\n=== astream stream_mode='messages' ===")
    config2 = {"configurable": {"thread_id": "t2"}}
    async for msg, metadata in compiled.astream(initial, config2, stream_mode="messages"):
        if hasattr(msg, "content"):
            c = msg.content
            t = getattr(msg, "text", "N/A")
            print(f"  msg={type(msg).__name__} content type={type(c).__name__} val={repr(c)[:200]}")
            print(f"  .text={repr(t)[:100]}")


asyncio.run(main())

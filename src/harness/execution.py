"""Run an agent configuration on a two-node graph.

The configuration supplies the model, the system prompt, and the tools.
This module does not import a particular investigation.
"""

from __future__ import annotations

import logging
import re
import time

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from observability.run_tracker import finish_run, record_step
from observability.tracing import aggregate_metrics, llm_call_event, tool_call_events

logger = logging.getLogger(__name__)


def build_agent(agent: dict, run_id: str | None = None):
    """Compile the graph for one agent dictionary."""
    bound = agent["llm"].bind_tools(agent["tools"])
    system_prompt = agent["system_prompt"]
    label = run_id or "-"
    tool_node = ToolNode(agent["tools"])

    def call_model(state: MessagesState):
        # The system prompt is sent on every call. It is not stored in the conversation,
        # so it is not duplicated as a message the tools have to echo back.
        messages = [SystemMessage(content=system_prompt), *state["messages"]]
        logger.info("run %s node agent started", label)
        logger.info("run %s model invocation started", label)
        logger.debug("run %s model request %s", label, messages)
        response = bound.invoke(messages)
        return {"messages": [response]}

    def run_tools(state: MessagesState):
        logger.info("run %s node tools started", label)
        return tool_node.invoke(state)

    graph = StateGraph(MessagesState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    logger.info("run %s graph initialized nodes=agent,tools", label)
    return graph.compile()


def run_agent(
    run: dict,
    request: str,
    agent: dict,
    *,
    recursion_limit: int = 30,
    finalize: bool = True,
    subagent_name: str | None = None,
    delegation_tool_call_id: str | None = None,
) -> dict:
    """Stream the graph and record each step before the next one starts.

    finalize is false when this graph is one specialist inside a run the caller finishes.
    subagent_name marks the model and tool events that belong to that specialist.
    delegation_tool_call_id ties those events to the delegation that assigned the task.
    """
    run_id = run["run_id"]
    graph = build_agent(agent, run_id)
    system_prompt = agent["system_prompt"]
    started = time.perf_counter()
    # Separate from the list passed into the graph. The stream must not see later appends.
    history = [HumanMessage(content=request)]
    calls_by_id = {}
    input_tokens = 0
    output_tokens = 0
    saw_every_token_count = True
    saw_a_model_call = False
    final_response = None

    try:
        stream = graph.stream(
            {"messages": [HumanMessage(content=request)]},
            config={"recursion_limit": recursion_limit},
            stream_mode="updates",
        )
        step_started = time.perf_counter()
        for update in stream:
            latency_ms = int((time.perf_counter() - step_started) * 1000)
            node, payload = next(iter(update.items()))
            messages = payload["messages"]
            if not isinstance(messages, list):
                messages = [messages]

            if node == "agent":
                response = messages[-1]
                event = llm_call_event(response, history, system_prompt, latency_ms)
                saw_a_model_call = True
                if "input_tokens" in event and "output_tokens" in event:
                    input_tokens += event["input_tokens"]
                    output_tokens += event["output_tokens"]
                else:
                    saw_every_token_count = False
                for call in response.tool_calls or []:
                    calls_by_id[call["id"]] = call
                if not response.tool_calls:
                    final_response = response.content
                if subagent_name:
                    event["subagent_name"] = subagent_name
                if delegation_tool_call_id:
                    event["delegation_tool_call_id"] = delegation_tool_call_id
                record_step(run, event)
                history.append(response)
                logger.info("run %s node agent completed latency_ms=%s", run_id, latency_ms)
                calls = response.tool_calls or []
                if calls:
                    logger.info("run %s selected tools %s", run_id, ", ".join(call["name"] for call in calls))
                    logger.debug(
                        "run %s selected tool arguments %s",
                        run_id,
                        [{"name": call["name"], "args": call["args"]} for call in calls],
                    )
                if "input_tokens" in event and "output_tokens" in event:
                    logger.info(
                        "run %s token usage input=%s output=%s",
                        run_id,
                        event["input_tokens"],
                        event["output_tokens"],
                    )
                logger.debug("run %s model response %s", run_id, event["output"])
                logger.info("run %s routing to %s", run_id, "tools" if calls else "end")
            elif node == "tools":
                for event in tool_call_events(messages, calls_by_id, latency_ms):
                    if subagent_name:
                        event["subagent_name"] = subagent_name
                    if delegation_tool_call_id:
                        event["delegation_tool_call_id"] = delegation_tool_call_id
                    record_step(run, event)
                history.extend(messages)
                logger.info("run %s node tools completed", run_id)
                logger.info("run %s routing to agent", run_id)
            step_started = time.perf_counter()
    except Exception as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        text = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        logger.error("run %s investigation failed: %s", run["run_id"], text)
        if not finalize:
            raise RuntimeError(text) from None
        finish_run(
            run,
            status="failed",
            error=text,
            final_response=final_response,
            metrics=aggregate_metrics(
                duration_ms, saw_a_model_call, saw_every_token_count, input_tokens, output_tokens
            ),
        )
        return run

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info("run %s investigation completed duration_ms=%s", run["run_id"], duration_ms)
    if finalize:
        finish_run(
            run,
            status="completed",
            final_response=final_response,
            metrics=aggregate_metrics(
                duration_ms, saw_a_model_call, saw_every_token_count, input_tokens, output_tokens
            ),
        )
    return run

"""A SOC investigator built with LangChain Deep Agents.

Files the agent writes stay in the graph state. This module does not open
the project tree, golden cases, experiment notes, or earlier run files.
"""

import logging
import time

from langchain_core.callbacks import BaseCallbackHandler

from deepagents import create_deep_agent
from deepagents.backends import StateBackend

from harness.llm import get_llm
from observability.run_tracker import record_step
from observability.tracing import plain_message
from soc.prompts import SOC_SYSTEM_PROMPT
from soc.tools import SOC_TOOLS

logger = logging.getLogger(__name__)


def soc_deep_agent(llm=None):
    """The native deep agent, the SOC prompt, and the eleven investigation tools.

    The file workspace is the graph's own state, not a directory on disk.
    """
    model = get_llm("gpt-4.1") if llm is None else llm
    agent = create_deep_agent(
        model=model,
        tools=list(SOC_TOOLS),
        system_prompt=SOC_SYSTEM_PROMPT,
        backend=StateBackend(),
    )
    logger.info("deep agent initialized backend=state soc_tools=%s", len(SOC_TOOLS))
    return agent


class _RunTrace(BaseCallbackHandler):
    """Record the messages and tool calls the deep agent actually runs."""

    def __init__(self, run: dict):
        self.run = run
        self.model_started = {}
        self.tool_started = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self.model_started[run_id] = (time.perf_counter(), messages)

    def on_llm_end(self, response, *, run_id, **kwargs):
        started, messages = self.model_started.pop(run_id, (time.perf_counter(), []))
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        event = {
            "type": "llm_call",
            "input": [plain_message(item) for batch in messages for item in batch],
            "output": {
                "content": message.content,
                "tool_calls": [
                    {"name": call["name"], "id": call["id"], "args": call["args"]}
                    for call in (message.tool_calls or [])
                ],
            },
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "status": "ok",
        }
        if usage.get("input_tokens") is not None and usage.get("output_tokens") is not None:
            event["input_tokens"] = usage["input_tokens"]
            event["output_tokens"] = usage["output_tokens"]
        record_step(self.run, event)

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self.tool_started[run_id] = (time.perf_counter(), kwargs.get("name") or serialized.get("name"), input_str)

    def on_tool_end(self, output, *, run_id, **kwargs):
        started, name, tool_input = self.tool_started.pop(run_id, (time.perf_counter(), kwargs.get("name"), None))
        record_step(
            self.run,
            {
                "type": "tool_call",
                "tool_name": name or kwargs.get("name"),
                "input": tool_input,
                "output": getattr(output, "content", output),
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "status": "ok",
            },
        )


def run_deep_agent(run: dict, request: str, agent, *, recursion_limit: int = 30) -> str | None:
    """Run one deep agent and return its last reply. The caller finishes the run."""
    trace = _RunTrace(run)
    final = None
    for update in agent.stream(
        {"messages": [{"role": "user", "content": request}]},
        config={"recursion_limit": recursion_limit, "callbacks": [trace]},
        stream_mode="updates",
    ):
        node, payload = next(iter(update.items()))
        if node != "model" or not payload or "messages" not in payload:
            continue
        message = payload["messages"][-1]
        if not getattr(message, "tool_calls", None):
            final = message.content
    logger.info("run %s deep agent returned", run["run_id"])
    return final

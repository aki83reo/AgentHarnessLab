"""The native deep agent keeps its own workspace and records the calls it makes."""

from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from deep_agents_lab.agent import run_deep_agent, soc_deep_agent
from observability.run_tracker import start_run
from soc.tools import SOC_TOOLS

NATIVE_TOOLS = {"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep", "execute", "task"}
AGENT_SOURCE = Path("src/deep_agents_lab/agent.py").read_text()
# The graph copies the chat model, so the offered tool names are kept here.
BOUND_TOOLS = []


class ScriptedChat(BaseChatModel):
    responses: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        BOUND_TOOLS[:] = [tool.name for tool in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=self.responses.pop(0))])

    @property
    def _llm_type(self) -> str:
        return "scripted"


@pytest.fixture
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)
    return tmp_path


def test_native_agent_registers_framework_tools_and_stays_off_disk(runs_dir):
    BOUND_TOOLS.clear()
    model = ScriptedChat(responses=[AIMessage(content="ready")])
    agent = soc_deep_agent(llm=model)
    names = set(agent.nodes["tools"].bound.tools_by_name)
    assert {tool.name for tool in SOC_TOOLS} <= names
    assert NATIVE_TOOLS <= names
    assert "write_todos" not in names
    assert "read_skill" not in names
    assert "delegate_task" not in names
    assert {"model", "tools"} <= set(agent.nodes)
    assert "PatchToolCallsMiddleware.before_agent" in agent.nodes
    assert "skills=" not in AGENT_SOURCE
    assert "memory=" not in AGENT_SOURCE
    assert "FilesystemBackend" not in AGENT_SOURCE
    assert "harness.execution" not in AGENT_SOURCE
    assert "harness.planner" not in AGENT_SOURCE
    assert "harness.skill_loader" not in AGENT_SOURCE
    assert "harness.subagent" not in AGENT_SOURCE
    # The model sees the state-backed tools. A shell is not offered.
    updates = list(
        agent.stream(
            {"messages": [{"role": "user", "content": "list tools"}]},
            config={"recursion_limit": 4},
            stream_mode="updates",
        )
    )
    assert [next(iter(update)) for update in updates] == [
        "PatchToolCallsMiddleware.before_agent",
        "model",
        "_ParentNotifierMiddleware.after_agent",
    ]
    assert model.responses == []
    assert "execute" not in BOUND_TOOLS
    assert "task" in BOUND_TOOLS
    assert "get_alert" in BOUND_TOOLS


def test_mocked_run_records_the_model_request_and_the_tool_call(runs_dir):
    model = ScriptedChat(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_alert", "args": {"alert_id": "alt_20261118_001"}, "id": "call_1", "type": "tool_call"}],
                usage_metadata={"input_tokens": 11, "output_tokens": 4, "total_tokens": 15},
            ),
            AIMessage(
                content="report",
                usage_metadata={"input_tokens": 20, "output_tokens": 6, "total_tokens": 26},
            ),
        ]
    )
    agent = soc_deep_agent(llm=model)
    run = start_run(
        alert_id="alt_20261118_001",
        model="gpt-4.1",
        investigation_as_of="2026-11-18T14:35:00Z",
        user_input="investigate",
        agent_version="deep_agents_v1",
    )
    final = run_deep_agent(run, "investigate the alert", agent, recursion_limit=8)
    kinds = [event["type"] for event in run["trace"]]
    assert kinds == ["llm_call", "tool_call", "llm_call"]
    assert final == "report"
    first = run["trace"][0]
    assert first["input_tokens"] == 11
    assert first["output_tokens"] == 4
    assert first["output"]["tool_calls"][0]["name"] == "get_alert"
    assert any(item["content"] == "investigate the alert" for item in first["input"])
    tool = run["trace"][1]
    assert tool["tool_name"] == "get_alert"
    assert "alt_20261118_001" in str(tool["output"])
    assert run["trace"][2]["output"]["content"] == "report"
    assert run["status"] == "running"

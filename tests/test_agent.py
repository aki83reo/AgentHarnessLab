"""The baseline graph runs on a scripted model. These tests do not call an API."""

import json
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

from harness.execution import build_agent, run_agent
from observability.run_tracker import start_run
from soc.agent import soc_agent

ALERT = "alt_20261118_001"
CUTOFF = "2026-11-18T14:35:00Z"
REQUEST = f"Investigate SOC alert {ALERT}. The investigation cutoff is {CUTOFF}."


class ScriptedModel:
    """Return prepared model messages. bind_tools keeps the same object."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.calls.append(messages)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def tool_call(name, args, call_id):
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def usage(input_tokens, output_tokens):
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def use_temp_runs(monkeypatch, tmp_path):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)


def test_build_agent_starts_at_the_model_and_can_call_tools():
    graph = build_agent(soc_agent(llm=ScriptedModel([])))
    view = graph.get_graph()
    assert "agent" in view.nodes
    assert "tools" in view.nodes
    edges = {(edge.source, edge.target) for edge in view.edges}
    assert ("__start__", "agent") in edges
    assert ("agent", "tools") in edges
    assert ("tools", "agent") in edges
    assert ("agent", "__end__") in edges


def test_a_tool_request_is_executed_and_returned_to_the_model():
    model = ScriptedModel(
        [
            AIMessage(content="", tool_calls=[tool_call("get_alert", {"alert_id": ALERT}, "call_1")]),
            AIMessage(content="Investigation summary\nVerdict: inconclusive", usage_metadata=usage(11, 5)),
        ]
    )
    graph = build_agent(soc_agent(llm=model))
    result = graph.invoke(
        {"messages": [("user", REQUEST)]},
        config={"recursion_limit": 10},
    )

    tool_messages = [message for message in result["messages"] if isinstance(message, ToolMessage)]
    assert tool_messages[0].tool_call_id == "call_1"
    assert ALERT in tool_messages[0].content
    assert model.calls[1][-1] is tool_messages[0]
    assert result["messages"][-1].content.startswith("Investigation summary")
    assert result["messages"][-1].tool_calls == []


def test_several_tool_calls_in_one_response_all_run():
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    tool_call("get_alert", {"alert_id": ALERT}, "call_alert"),
                    tool_call("get_user_profile", {"user_id": "usr_maya_chen"}, "call_user"),
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    graph = build_agent(soc_agent(llm=model))
    result = graph.invoke({"messages": [("user", REQUEST)]}, config={"recursion_limit": 10})

    returned = [message for message in result["messages"] if isinstance(message, ToolMessage)]
    assert [message.tool_call_id for message in returned] == ["call_alert", "call_user"]
    assert [message.name for message in returned] == ["get_alert", "get_user_profile"]
    seen_by_model = [message.tool_call_id for message in model.calls[1] if isinstance(message, ToolMessage)]
    assert seen_by_model == ["call_alert", "call_user"]


def test_failed_execution_keeps_the_trace(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[tool_call("get_alert", {"alert_id": ALERT}, "call_1")],
                usage_metadata=usage(8, 2),
            ),
            RuntimeError("model unavailable"),
        ]
    )
    run = start_run(ALERT, "fake", CUTOFF, REQUEST, "baseline")
    run_agent(run, REQUEST, soc_agent(llm=model), recursion_limit=10)

    saved = json.loads((tmp_path / "baseline" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved["status"] == "failed"
    assert saved["error"] == "model unavailable"
    assert [event["type"] for event in saved["trace"]] == ["llm_call", "tool_call"]
    assert saved["trace"][1]["tool_name"] == "get_alert"
    assert saved["trace"][1]["tool_call_id"] == "call_1"
    assert saved["trace"][1]["latency_ms"] is not None
    assert saved["metrics"]["input_tokens"] == 8
    assert saved["metrics"]["output_tokens"] == 2
    assert saved["final_response"] is None


def test_recursion_limit_keeps_the_steps_already_recorded(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)

    class AlwaysCalls:
        def __init__(self):
            self.count = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.count += 1
            return AIMessage(
                content="",
                id=f"ai-{self.count}",
                tool_calls=[tool_call("get_alert", {"alert_id": ALERT}, f"call-{self.count}")],
            )

    run = start_run(ALERT, "fake", CUTOFF, REQUEST, "baseline")
    run_agent(run, REQUEST, soc_agent(llm=AlwaysCalls()), recursion_limit=4)

    assert run["status"] == "failed"
    assert "recursion" in run["error"].lower()
    assert run["trace"]
    assert (tmp_path / "baseline" / f"{run['run_id']}.json").is_file()


def test_completed_run_records_tokens_and_the_final_answer(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[tool_call("get_alert", {"alert_id": ALERT}, "call_1")],
                usage_metadata=usage(10, 3),
            ),
            AIMessage(
                content="Investigation summary\nVerdict: inconclusive",
                usage_metadata=usage(20, 7),
            ),
        ]
    )
    run = start_run(ALERT, "fake", CUTOFF, REQUEST, "baseline")
    run_agent(run, REQUEST, soc_agent(llm=model))

    assert run["status"] == "completed"
    assert run["final_response"] == "Investigation summary\nVerdict: inconclusive"
    assert run["metrics"]["input_tokens"] == 30
    assert run["metrics"]["output_tokens"] == 10
    assert run["metrics"]["duration_ms"] >= 0
    assert run["trace"][0]["input_tokens"] == 10
    assert run["trace"][1]["output"]["alert_id"] == ALERT
    saved = json.loads((tmp_path / "baseline" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved == run


def test_agent_source_does_not_read_the_answer_key():
    agent_source = Path("src/soc/agent.py").read_text(encoding="utf-8")
    harness_source = Path("src/harness/execution.py").read_text(encoding="utf-8")
    assert "load_golden_cases" not in agent_source
    assert "load_golden_cases" not in harness_source
    assert "soc.prompts" not in harness_source
    assert "soc.tools" not in harness_source

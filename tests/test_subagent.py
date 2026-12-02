"""One specialist runs inside a parent run. These tests do not call an API."""

import json
import threading
import time
from pathlib import Path

from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from harness.subagent import delegate_task_tool, run_subagent, subagent_catalog
from observability.run_tracker import start_run

IDENTITY_GUIDANCE = "Identity guidance that belongs only to this specialist."
ENDPOINT_GUIDANCE = "Endpoint guidance that the identity specialist must not see."
CUTOFF = "2026-11-18T14:35:00Z"


class ScriptedModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.tools = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.calls.append(messages)
        return self.responses.pop(0)


def tool_call(name, args, call_id):
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def usage(input_tokens, output_tokens):
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def write_skill(root: Path, name: str, body: str) -> None:
    directory = root / name
    directory.mkdir(parents=True)
    directory.joinpath("SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Test skill {name}.\n---\n\n{body}\n",
        encoding="utf-8",
    )


@tool
def lookup_login(user_id: str) -> str:
    """Return one login row for a test user."""
    return "login_0004"


@tool
def lookup_process(device_id: str) -> str:
    """Return one process row for a test device."""
    return "ep_0001"


@tool
def delegate_task(subagent_name: str, task: str, context: str) -> str:
    """A specialist must not receive this tool."""
    return "recursive"


def findings_text(name):
    return json.dumps(
        {
            "subagent_name": name,
            "findings": [{"statement": "A row was retrieved.", "evidence_ids": ["login_0004"]}],
            "missing_evidence": ["device trust was not retrieved"],
            "unresolved_questions": ["Was the device managed?"],
            "recommended_followup": ["Review the device."],
        }
    )


def specialist(name, skill_name, tools):
    return {
        "name": name,
        "description": "Test specialist.",
        "model_name": "gpt-4.1",
        "instructions": f"{name} reports evidence and does not decide the verdict.",
        "skill_name": skill_name,
        "tools": tools,
    }


def test_one_specialist_uses_its_own_context_and_leaves_the_parent_running(tmp_path, monkeypatch):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)
    skills = tmp_path / "skills"
    write_skill(skills, "identity-investigation", IDENTITY_GUIDANCE)
    write_skill(skills, "endpoint-investigation", ENDPOINT_GUIDANCE)
    identity_model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[tool_call("lookup_login", {"user_id": "usr_test"}, "call_1")],
                usage_metadata=usage(4, 1),
            ),
            AIMessage(content=findings_text("identity-investigator"), usage_metadata=usage(6, 2)),
        ]
    )
    endpoint_model = ScriptedModel(
        [AIMessage(content=findings_text("endpoint-investigator"), usage_metadata=usage(3, 1))]
    )
    prepared = [identity_model, endpoint_model]
    requested_models = []

    def fake_get_llm(model=None):
        requested_models.append(model)
        return prepared.pop(0)

    monkeypatch.setattr("harness.subagent.get_llm", fake_get_llm)
    run = start_run("alt_test", "gpt-4.1", CUTOFF, "parent investigation", "subagent_test")
    identity = specialist("identity-investigator", "identity-investigation", [lookup_login])
    findings = run_subagent(
        identity,
        "Investigate authentication.",
        {"user_id": "usr_test"},
        CUTOFF,
        skills,
        run,
    )

    assert requested_models[0] == "gpt-4.1"
    assert [tool.name for tool in identity_model.tools] == ["lookup_login"]
    assert "lookup_process" not in [tool.name for tool in identity_model.tools]
    assert findings["subagent_name"] == "identity-investigator"
    assert findings["findings"][0]["evidence_ids"] == ["login_0004"]
    assert "messages" not in findings
    assert run["status"] == "running"
    assert run["completed_at"] is None
    assert run["final_response"] is None

    types = [event["type"] for event in run["trace"]]
    assert types[:2] == ["subagent_started", "skill_loaded"]
    assert types[-1] == "subagent_completed"
    assert run["trace"][1]["input"]["skill_name"] == "identity-investigation"
    tagged = [event for event in run["trace"] if event["type"] in {"llm_call", "tool_call"}]
    assert tagged
    assert {event["subagent_name"] for event in tagged} == {"identity-investigator"}
    assert run["trace"][-1]["output"] == findings

    first_request = "\n".join(str(message.content) for message in identity_model.calls[0])
    assert IDENTITY_GUIDANCE in first_request
    assert ENDPOINT_GUIDANCE not in first_request
    assert len(identity_model.calls[0]) == 2

    endpoint = specialist("endpoint-investigator", "endpoint-investigation", [lookup_process])
    run_subagent(endpoint, "Investigate the host.", {"device_id": "dev_test"}, CUTOFF, skills, run)
    second_request = "\n".join(str(message.content) for message in endpoint_model.calls[0])
    assert ENDPOINT_GUIDANCE in second_request
    assert IDENTITY_GUIDANCE not in second_request
    assert "login_0004" not in second_request
    assert run["status"] == "running"
    saved = json.loads((tmp_path / "subagent_test" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved["status"] == "running"


def test_subagent_source_stays_domain_independent():
    source = Path("src/harness/subagent.py").read_text(encoding="utf-8")
    assert "soc.prompts" not in source
    assert "soc.tools" not in source
    assert "load_golden_cases" not in source


def invoke_delegate(delegate, subagent_name, task, context, call_id):
    message = delegate.invoke(
        {
            "args": {"subagent_name": subagent_name, "task": task, "context": context},
            "name": "delegate_task",
            "type": "tool_call",
            "id": call_id,
        }
    )
    return message.content


def test_delegation_preserves_the_alert_and_keeps_the_parent_open(tmp_path, monkeypatch):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)
    skills = tmp_path / "skills"
    write_skill(skills, "identity-investigation", IDENTITY_GUIDANCE)
    write_skill(skills, "endpoint-investigation", ENDPOINT_GUIDANCE)
    identity_model = ScriptedModel(
        [AIMessage(content=findings_text("identity-investigator"), usage_metadata=usage(5, 2))]
    )
    endpoint_model = ScriptedModel(
        [AIMessage(content=findings_text("endpoint-investigator"), usage_metadata=usage(3, 1))]
    )
    prepared = [identity_model, endpoint_model]

    def fake_get_llm(model=None):
        assert model == "gpt-4.1"
        return prepared.pop(0)

    monkeypatch.setattr("harness.subagent.get_llm", fake_get_llm)
    identity = specialist("identity-investigator", "identity-investigation", [lookup_login, delegate_task])
    endpoint = specialist("endpoint-investigator", "endpoint-investigation", [lookup_process])
    identity["instructions"] = "IDENTITY_PROMPT_TEXT"
    endpoint["instructions"] = "ENDPOINT_PROMPT_TEXT"
    catalog = subagent_catalog([identity, endpoint])
    assert "identity-investigator: Test specialist." in catalog
    assert "IDENTITY_PROMPT_TEXT" not in catalog
    assert IDENTITY_GUIDANCE not in catalog

    run = start_run("alt_real", "gpt-4.1", CUTOFF, "parent", "delegation_test")
    delegate = delegate_task_tool(
        [identity, endpoint],
        skills,
        {"alert_id": "alt_real", "user_id": "usr_real"},
        CUTOFF,
        run,
    )
    raw = invoke_delegate(
        delegate,
        "identity-investigator",
        "Investigate authentication.",
        json.dumps({
            "alert_id": "alt_other",
            "user_id": "usr_other",
            "investigation_as_of": "1999-01-01T00:00:00Z",
            "note": "session detail",
        }),
        "call_delegate",
    )
    findings = json.loads(raw)

    assert findings["subagent_name"] == "identity-investigator"
    assert findings["findings"][0]["evidence_ids"] == ["login_0004"]
    assert "messages" not in findings
    assert [tool.name for tool in identity_model.tools] == ["lookup_login"]
    request = "\n".join(str(message.content) for message in identity_model.calls[0])
    assert "alt_real" in request
    assert "usr_real" in request
    assert CUTOFF in request
    assert "session detail" in request
    assert "alt_other" not in request
    assert "usr_other" not in request
    assert "1999-01-01T00:00:00Z" not in request
    assert IDENTITY_GUIDANCE in request
    assert ENDPOINT_GUIDANCE not in request
    assert len(identity_model.calls[0]) == 2

    started = next(event for event in run["trace"] if event["type"] == "delegation_started")
    completed = next(event for event in run["trace"] if event["type"] == "delegation_completed")
    specialist_events = [
        event for event in run["trace"] if event.get("delegation_tool_call_id") == "call_delegate"
    ]
    assert started["tool_call_id"] == "call_delegate"
    assert completed["tool_call_id"] == "call_delegate"
    assert completed["output"] == findings
    assert {event["type"] for event in specialist_events} >= {
        "subagent_started",
        "skill_loaded",
        "llm_call",
        "subagent_completed",
    }
    assert run["status"] == "running"
    assert run["completed_at"] is None
    assert run["final_response"] is None

    invoke_delegate(delegate, "endpoint-investigator", "Investigate the host.", "{}", "call_endpoint")
    second = "\n".join(str(message.content) for message in endpoint_model.calls[0])
    assert ENDPOINT_GUIDANCE in second
    assert IDENTITY_GUIDANCE not in second
    assert "login_0004" not in second

    rejected = invoke_delegate(delegate, "missing", "Investigate.", "{}", "call_missing")
    assert rejected == "Unknown specialist 'missing'."
    failed = next(event for event in run["trace"] if event["type"] == "delegation_failed")
    assert failed["tool_call_id"] == "call_missing"
    assert run["status"] == "running"
    saved = json.loads((tmp_path / "delegation_test" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved["status"] == "running"


def test_delegated_specialists_run_one_at_a_time(tmp_path, monkeypatch):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)
    skills = tmp_path / "skills"
    write_skill(skills, "identity-investigation", IDENTITY_GUIDANCE)
    write_skill(skills, "endpoint-investigation", ENDPOINT_GUIDANCE)

    class SlowModel:
        def __init__(self, content):
            self.content = content
            self.tools = []

        def bind_tools(self, tools):
            self.tools = list(tools)
            return self

        def invoke(self, messages):
            time.sleep(0.05)
            return AIMessage(content=self.content, usage_metadata=usage(2, 1))

    prepared = [
        SlowModel(findings_text("identity-investigator")),
        SlowModel(findings_text("endpoint-investigator")),
    ]
    prepared_lock = threading.Lock()

    def fake_get_llm(model=None):
        with prepared_lock:
            return prepared.pop(0)

    monkeypatch.setattr("harness.subagent.get_llm", fake_get_llm)
    identity = specialist("identity-investigator", "identity-investigation", [lookup_login])
    endpoint = specialist("endpoint-investigator", "endpoint-investigation", [lookup_process])
    run = start_run("alt_real", "gpt-4.1", CUTOFF, "parent", "delegation_test")
    delegate = delegate_task_tool([identity, endpoint], skills, {"alert_id": "alt_real"}, CUTOFF, run)

    threads = [
        threading.Thread(
            target=invoke_delegate,
            args=(delegate, "identity-investigator", "First task.", "{}", "call_a"),
        ),
        threading.Thread(
            target=invoke_delegate,
            args=(delegate, "endpoint-investigator", "Second task.", "{}", "call_b"),
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    def span(name):
        indexes = [index for index, event in enumerate(run["trace"]) if event.get("subagent_name") == name]
        return min(indexes), max(indexes)

    first = span("identity-investigator")
    second = span("endpoint-investigator")
    assert first[1] < second[0] or second[1] < first[0]
    assert run["status"] == "running"

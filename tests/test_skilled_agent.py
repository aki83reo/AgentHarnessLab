"""The execution agent sees skill names first and loads one skill when it asks."""

from pathlib import Path

from langchain_core.messages import AIMessage

from harness.execution import run_agent
from harness.skill_loader import discover_skills, read_skill_tool, skill_catalog
from observability.run_tracker import record_step, start_run
from soc.agent import soc_agent

ALERT = "alt_20261118_001"
CUTOFF = "2026-11-18T14:35:00Z"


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
        return self.responses.pop(0)


def tool_call(name, args, call_id):
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def usage(input_tokens, output_tokens):
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def write_skill(folder: Path, name: str, description: str, body: str) -> None:
    folder.mkdir(parents=True)
    folder.joinpath("SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n",
        encoding="utf-8",
    )


def use_temp_runs(monkeypatch, tmp_path):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)


def test_catalog_shows_metadata_and_hides_instructions(tmp_path):
    write_skill(tmp_path / "alpha", "alpha", "First skill.", "ALPHA_GUIDANCE_TEXT")
    write_skill(tmp_path / "beta", "beta", "Second skill.", "BETA_GUIDANCE_TEXT")

    catalog = skill_catalog(discover_skills(tmp_path))

    assert "alpha: First skill." in catalog
    assert "beta: Second skill." in catalog
    assert "read_skill" in catalog
    assert "ALPHA_GUIDANCE_TEXT" not in catalog
    assert "BETA_GUIDANCE_TEXT" not in catalog


def test_read_skill_returns_instructions_and_records_the_load(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    write_skill(tmp_path / "skills" / "alpha", "alpha", "First skill.", "ALPHA_GUIDANCE_TEXT")
    run = start_run(ALERT, "fake", CUTOFF, "look", "skills_v1")
    loaded = read_skill_tool(tmp_path / "skills", run)

    text = loaded.invoke(
        {"args": {"skill_name": "alpha"}, "name": "read_skill", "type": "tool_call", "id": "call_1"}
    )

    assert text.content == "ALPHA_GUIDANCE_TEXT"
    assert run["trace"][-1]["type"] == "skill_loaded"
    assert run["trace"][-1]["tool_call_id"] == "call_1"
    assert run["trace"][-1]["input"] == {"skill_name": "alpha"}
    assert not any(event["type"] == "tool_call" for event in run["trace"])


def test_unknown_skill_is_rejected_without_a_loaded_event(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    write_skill(tmp_path / "skills" / "alpha", "alpha", "First skill.", "ALPHA_GUIDANCE_TEXT")
    run = start_run(ALERT, "fake", CUTOFF, "look", "skills_v1")
    loaded = read_skill_tool(tmp_path / "skills", run)

    text = loaded.invoke(
        {
            "args": {"skill_name": "../outside"},
            "name": "read_skill",
            "type": "tool_call",
            "id": "call_9",
        }
    )

    assert text.content == "Unknown skill '../outside'."
    assert run["trace"] == []


def test_unselected_skill_stays_out_of_the_model_context(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    write_skill(tmp_path / "skills" / "alpha", "alpha", "First skill.", "ALPHA_GUIDANCE_TEXT")
    write_skill(tmp_path / "skills" / "beta", "beta", "Second skill.", "BETA_GUIDANCE_TEXT")
    skills = discover_skills(tmp_path / "skills")
    catalog = skill_catalog(skills)
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[tool_call("read_skill", {"skill_name": "alpha"}, "call_1")],
                usage_metadata=usage(5, 2),
            ),
            AIMessage(content="done", usage_metadata=usage(8, 3)),
        ]
    )
    run = start_run(ALERT, "fake", CUTOFF, catalog, "skills_v1")
    record_step(run, {"type": "skill_discovered", "output": skills, "status": "ok"})
    agent = soc_agent(llm=model)
    agent["tools"] = [*agent["tools"], read_skill_tool(tmp_path / "skills", run)]

    run_agent(run, catalog, agent)

    first_request = "\n".join(str(message.content) for message in model.calls[0])
    assert "alpha: First skill." in first_request
    assert "ALPHA_GUIDANCE_TEXT" not in first_request
    assert "BETA_GUIDANCE_TEXT" not in first_request
    second_request = "\n".join(str(message.content) for message in model.calls[1])
    assert "ALPHA_GUIDANCE_TEXT" in second_request
    assert "BETA_GUIDANCE_TEXT" not in second_request
    loaded = [event for event in run["trace"] if event["type"] == "skill_loaded"]
    tool_calls = [event for event in run["trace"] if event["type"] == "tool_call"]
    assert len(loaded) == 1
    assert loaded[0]["tool_call_id"] == "call_1"
    assert tool_calls[0]["tool_call_id"] == "call_1"
    assert len(tool_calls) == 1

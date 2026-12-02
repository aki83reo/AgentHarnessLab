"""The skill-aware planner accepts only catalog names, and only those skills are loaded."""

import json
from pathlib import Path

import pytest

from harness.planner import create_plan
from harness.skill_loader import load_selected_skills
from observability.run_tracker import start_run

ALERT = {"alert_id": "alt_example"}
CUTOFF = "2026-11-18T14:35:00Z"
TOOLS = [{"name": "get_alert", "description": "Retrieve one alert."}]


class PlannerModel:
    """Return one prepared planner response."""

    def __init__(self, content):
        self.content = content
        self.tool_calls = []
        self.usage_metadata = {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6}
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return self


def plan_json(selected):
    return json.dumps(
        {
            "investigation_objective": "Find what happened.",
            "tasks": [{"task_id": "task_001", "objective": "Collect the sign-in records."}],
            "selected_skills": selected,
        }
    )


def use_temp_runs(monkeypatch, tmp_path):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)


def write_skill(folder: Path, name: str, description: str, body: str) -> None:
    folder.mkdir(parents=True)
    folder.joinpath("SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n",
        encoding="utf-8",
    )


def test_unknown_skill_selection_is_rejected(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    run = start_run("alt_example", "fake", CUTOFF, "plan", "skills_v3")
    skills = [{"name": "alpha", "description": "First skill."}]
    model = PlannerModel(plan_json([{"name": "missing", "reason": "It might help."}]))

    with pytest.raises(ValueError, match="not an available skill"):
        create_plan(model, "plan the alert", ALERT, TOOLS, CUTOFF, run, skills)


def test_empty_skill_selection_is_valid(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    run = start_run("alt_example", "fake", CUTOFF, "plan", "skills_v3")
    skills = [{"name": "alpha", "description": "First skill."}]
    model = PlannerModel(plan_json([]))

    plan = create_plan(model, "plan the alert", ALERT, TOOLS, CUTOFF, run, skills)

    assert plan["selected_skills"] == []
    request = model.calls[0][-1].content
    assert "First skill." in request
    selected = [event for event in run["trace"] if event["type"] == "skill_selected"]
    assert selected[0]["output"] == []


def test_only_the_selected_skill_is_loaded(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    write_skill(tmp_path / "alpha", "alpha", "First skill.", "ALPHA_GUIDANCE_TEXT")
    write_skill(tmp_path / "beta", "beta", "Second skill.", "BETA_GUIDANCE_TEXT")
    run = start_run("alt_example", "fake", CUTOFF, "plan", "skills_v3")
    skills = [
        {"name": "alpha", "description": "First skill."},
        {"name": "beta", "description": "Second skill."},
    ]
    model = PlannerModel(plan_json([{"name": "alpha", "reason": "The alert is about sign-in."}]))

    plan = create_plan(model, "plan the alert", ALERT, TOOLS, CUTOFF, run, skills)
    request = model.calls[0][-1].content
    assert "ALPHA_GUIDANCE_TEXT" not in request
    assert "BETA_GUIDANCE_TEXT" not in request
    loaded = load_selected_skills(tmp_path, plan["selected_skills"], run)

    assert [item["name"] for item in loaded] == ["alpha"]
    assert loaded[0]["instructions"] == "ALPHA_GUIDANCE_TEXT"
    assert "BETA_GUIDANCE_TEXT" not in loaded[0]["instructions"]
    harness_loads = [event for event in run["trace"] if event["type"] == "skill_loaded"]
    assert harness_loads[0]["loaded_by"] == "harness"
    assert harness_loads[0]["input"]["skill_name"] == "alpha"

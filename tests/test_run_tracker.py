"""Run files can be created, updated, finished, and failed without calling a model."""

import json

from observability.run_tracker import finish_run, record_step, start_run


def use_temp_runs(monkeypatch, tmp_path):
    monkeypatch.setattr("observability.run_tracker.RUNS_DIR", tmp_path)


def test_start_run_writes_a_unique_running_record(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    first = start_run("alt_20261118_001", "gpt-4o-mini", "2026-11-18T14:35:00Z", "look", "baseline")
    second = start_run("alt_20261118_001", "gpt-4o-mini", "2026-11-18T14:35:00Z", "look", "planner")

    assert first["run_id"] != second["run_id"]
    saved = json.loads((tmp_path / "baseline" / f"{first['run_id']}.json").read_text(encoding="utf-8"))
    other = json.loads((tmp_path / "planner" / f"{second['run_id']}.json").read_text(encoding="utf-8"))
    assert saved == first
    assert other == second
    assert saved["alert_id"] == "alt_20261118_001"
    assert saved["agent_version"] == "baseline"
    assert other["agent_version"] == "planner"
    assert saved["status"] == "running"
    assert saved["completed_at"] is None
    assert saved["trace"] == []
    assert saved["metrics"] == {}
    assert saved["model"] == "gpt-4o-mini"


def test_record_step_appends_the_event_that_was_given(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    run = start_run("alt_20261118_001", "gpt-4o-mini", "2026-11-18T14:35:00Z", "look", "baseline")
    event = {
        "type": "llm_call",
        "input": "look",
        "output": {
            "tool_calls": [
                {"name": "get_alert", "id": "call_1", "args": {"alert_id": "alt_20261118_001"}}
            ]
        },
        "tool_name": "get_alert",
        "tool_call_id": "call_1",
        "latency_ms": 42,
        "input_tokens": None,
        "output_tokens": None,
        "status": "ok",
    }
    record_step(run, event)
    record_step(run, {"type": "verification", "input": "check the trace", "status": "ok"})

    saved = json.loads((tmp_path / "baseline" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved == run
    assert saved["status"] == "running"
    assert saved["trace"][0] == event
    assert event["step_id"]
    assert event["timestamp"]
    assert event["latency_ms"] == 42
    assert event["input_tokens"] is None
    assert event["tool_call_id"] == "call_1"
    assert saved["trace"][1]["type"] == "verification"


def test_finish_run_stores_the_response_and_measured_metrics(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    run = start_run("alt_20261118_001", "gpt-4o-mini", "2026-11-18T14:35:00Z", "look", "baseline")
    record_step(run, {"type": "llm_call", "input": "look", "latency_ms": 10, "status": "ok"})
    finished = finish_run(
        run,
        status="tool_selection_completed",
        final_response={"content": "", "tool_calls": []},
        metrics={"latency_ms": 10, "input_tokens": 20, "output_tokens": 5},
    )

    assert finished is run
    assert run["status"] == "tool_selection_completed"
    assert run["completed_at"]
    assert run["metrics"]["input_tokens"] == 20
    saved = json.loads((tmp_path / "baseline" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved == run


def test_failed_run_keeps_the_trace_and_the_error(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    run = start_run("alt_20261118_001", "gpt-4o-mini", "2026-11-18T14:35:00Z", "look", "baseline")
    record_step(run, {"type": "llm_call", "input": "look", "status": "error"})
    finish_run(run, status="failed", error="model unavailable")

    saved = json.loads((tmp_path / "baseline" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved["status"] == "failed"
    assert saved["error"] == "model unavailable"
    assert len(saved["trace"]) == 1
    assert saved["metrics"] == {}


def test_an_unfinished_run_stays_running_with_its_trace(tmp_path, monkeypatch):
    use_temp_runs(monkeypatch, tmp_path)
    run = start_run("alt_20261118_001", "gpt-4o-mini", "2026-11-18T14:35:00Z", "look", "baseline")
    record_step(
        run,
        {
            "type": "tool_call",
            "tool_name": "get_alert",
            "tool_call_id": "call_1",
            "input": {"alert_id": "alt_20261118_001"},
            "output": {"alert_id": "alt_20261118_001"},
            "status": "ok",
        },
    )

    saved = json.loads((tmp_path / "baseline" / f"{run['run_id']}.json").read_text(encoding="utf-8"))
    assert saved["status"] == "running"
    assert saved["completed_at"] is None
    assert saved["trace"][0]["tool_name"] == "get_alert"
    assert saved["trace"][0]["tool_call_id"] == "call_1"
    assert saved["trace"][0]["output"]["alert_id"] == "alt_20261118_001"

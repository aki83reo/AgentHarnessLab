"""Keep one run dictionary and write it to JSON after every change.

The file is runs/<agent_version>/<run_id>.json. The dictionary stays in memory,
so later steps do not read the file back. A run that stops before finish_run
stays on disk with status "running" and the steps already saved.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

# src/observability/run_tracker.py -> repository root / runs.
RUNS_DIR = Path(__file__).resolve().parents[2] / "runs"
logger = logging.getLogger(__name__)
# Two tools in one step can save the same run together. One write at a time.
_save_lock = threading.Lock()


def run_path(run: dict) -> Path:
    return RUNS_DIR / run["agent_version"] / f"{run['run_id']}.json"


def now() -> str:
    """UTC time, written the same way on every run."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def save_run(run: dict) -> None:
    """Replace the run file. A crash mid-write leaves the previous file intact."""
    with _save_lock:
        path = run_path(run)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)


def start_run(
    alert_id: str,
    model: str,
    investigation_as_of: str,
    user_input: str,
    agent_version: str,
) -> dict:
    """Create a running record and return it."""
    run = {
        "run_id": str(uuid.uuid4()),
        "alert_id": alert_id,
        "agent_version": agent_version,
        "model": model,
        "investigation_as_of": investigation_as_of,
        "status": "running",
        "started_at": now(),
        "completed_at": None,
        "input": user_input,
        "trace": [],
        "final_response": None,
        "error": None,
        "metrics": {},
    }
    save_run(run)
    logger.info("run %s created status=running file=%s", run["run_id"], run_path(run))
    return run


def record_step(run: dict, event: dict) -> dict:
    """Add a step id and time, append the event, and save the run.

    The event can be any trace the caller measured: a model call, a tool call,
    or a later check. Fields the caller leaves out stay absent. Token counts
    are recorded only when the caller supplies them.
    """
    event["step_id"] = str(uuid.uuid4())
    event["timestamp"] = now()
    run["trace"].append(event)
    save_run(run)
    logger.info("run %s trace persisted type=%s", run["run_id"], event.get("type"))
    return run


def finish_run(
    run: dict,
    *,
    final_response: object = None,
    metrics: dict | None = None,
    status: str = "completed",
    error: str | None = None,
) -> dict:
    """Write the ending status, the response, and any metrics the caller measured."""
    run["status"] = status
    run["completed_at"] = now()
    run["final_response"] = final_response
    run["error"] = error
    if metrics is not None:
        run["metrics"] = metrics
    save_run(run)
    logger.info("run %s status=%s file=%s", run["run_id"], run["status"], run_path(run))
    return run

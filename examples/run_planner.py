"""Generate one investigation plan for Maya's alert. The plan is not executed."""

import json
import logging
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.llm import get_llm  # noqa: E402
from harness.planner import create_plan  # noqa: E402
from observability.run_tracker import finish_run, record_step, start_run  # noqa: E402
from soc.prompts import SOC_PLANNER_PROMPT  # noqa: E402
from soc.tools import SOC_TOOLS, get_alert  # noqa: E402

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
REQUEST = (
    "Plan the investigation of SOC alert alt_20261118_001. "
    "The investigation cutoff is 2026-11-18T14:35:00Z."
)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    llm = get_llm()
    model_name = getattr(llm, "model_name", None) or getattr(llm, "model", "unknown")
    run = start_run(
        alert_id=ALERT_ID,
        model=str(model_name),
        investigation_as_of=AS_OF,
        user_input=REQUEST,
        agent_version="planning_preview",
    )

    started = time.perf_counter()
    alert = get_alert.invoke({"alert_id": ALERT_ID})
    record_step(
        run,
        {
            "type": "tool_call",
            "tool_name": "get_alert",
            "input": {"alert_id": ALERT_ID},
            "output": alert,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "status": "error" if isinstance(alert, dict) and "error" in alert else "ok",
        },
    )
    if isinstance(alert, dict) and "error" in alert:
        finish_run(run, status="failed", error=str(alert["error"]))
        print(f"run_id: {run['run_id']}")
        print(f"status: {run['status']}")
        print(f"error: {alert['error']}")
        return

    descriptions = [{"name": tool.name, "description": tool.description} for tool in SOC_TOOLS]
    try:
        plan = create_plan(llm, SOC_PLANNER_PROMPT, alert, descriptions, AS_OF, run)
    except Exception as exc:
        text = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        finish_run(run, status="failed", error=text, metrics=_measured(run, started))
        print(f"run_id: {run['run_id']}")
        print(f"status: {run['status']}")
        print(f"error: {text}")
        print(f"file: runs/{run['agent_version']}/{run['run_id']}.json")
        return

    finish_run(run, status="completed", final_response=plan, metrics=_measured(run, started))
    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print("plan:")
    print(json.dumps(plan, indent=2))
    print("metrics:")
    print(run["metrics"])
    print(f"file: runs/{run['agent_version']}/{run['run_id']}.json")


def _measured(run: dict, started: float) -> dict:
    """Tokens from recorded model calls. Duration covers this script's work."""
    llm_calls = [event for event in run["trace"] if event["type"] == "llm_call"]
    complete = bool(llm_calls) and all(
        "input_tokens" in event and "output_tokens" in event for event in llm_calls
    )
    return {
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "input_tokens": sum(event["input_tokens"] for event in llm_calls) if complete else None,
        "output_tokens": sum(event["output_tokens"] for event in llm_calls) if complete else None,
    }


if __name__ == "__main__":
    main()

"""Run the identity specialist once. This example owns the investigation run."""

import json
import logging
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.subagent import run_subagent  # noqa: E402
from observability.run_tracker import finish_run, record_step, start_run  # noqa: E402
from soc.subagents import IDENTITY_INVESTIGATOR  # noqa: E402
from soc.tools import get_alert  # noqa: E402

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
SKILLS_DIR = Path(__file__).resolve().parents[1] / "src" / "soc" / "skills"
TASK = (
    "Investigate authentication, MFA, normal user behaviour, and device trust "
    "for this alert. Stay within the investigation cutoff."
)
# Published gpt-4.1 rates. This is an estimate, not an invoice.
INPUT_USD_PER_TOKEN = 2.00 / 1_000_000
OUTPUT_USD_PER_TOKEN = 8.00 / 1_000_000
logger = logging.getLogger("run_subagent")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    run = start_run(
        alert_id=ALERT_ID,
        model=IDENTITY_INVESTIGATOR["model_name"],
        investigation_as_of=AS_OF,
        user_input=TASK,
        agent_version="subagent_identity_preview",
    )
    started = time.perf_counter()
    findings = None
    failure = None
    try:
        alert_started = time.perf_counter()
        alert = get_alert.invoke({"alert_id": ALERT_ID})
        record_step(
            run,
            {
                "type": "tool_call",
                "tool_name": "get_alert",
                "input": {"alert_id": ALERT_ID},
                "output": alert,
                "latency_ms": int((time.perf_counter() - alert_started) * 1000),
                "status": "error" if isinstance(alert, dict) and "error" in alert else "ok",
            },
        )
        if isinstance(alert, dict) and "error" in alert:
            raise RuntimeError(str(alert["error"]))
        context = {
            "alert_id": alert.get("alert_id"),
            "user_id": alert.get("user_id"),
            "device_id": alert.get("device_id"),
            "session_id": alert.get("session_id"),
            "source_ip": alert.get("source_ip"),
        }
        findings = run_subagent(
            IDENTITY_INVESTIGATOR,
            TASK,
            context,
            AS_OF,
            SKILLS_DIR,
            run,
        )
    except Exception as exc:
        failure = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        logger.error("run %s identity specialist failed: %s", run["run_id"], failure)

    llm_calls = [event for event in run["trace"] if event["type"] == "llm_call"]
    tool_calls = [event for event in run["trace"] if event["type"] == "tool_call"]
    complete = bool(llm_calls) and all(
        "input_tokens" in event and "output_tokens" in event for event in llm_calls
    )
    input_tokens = sum(event["input_tokens"] for event in llm_calls) if complete else None
    output_tokens = sum(event["output_tokens"] for event in llm_calls) if complete else None
    estimated_cost = None
    if input_tokens is not None and output_tokens is not None:
        estimated_cost = round(
            input_tokens * INPUT_USD_PER_TOKEN + output_tokens * OUTPUT_USD_PER_TOKEN,
            6,
        )
    metrics = {
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tool_calls": len(tool_calls),
        "estimated_cost_usd": estimated_cost,
    }
    finish_run(
        run,
        status="failed" if failure else "completed",
        final_response=findings,
        error=failure,
        metrics=metrics,
    )
    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print(f"file: runs/{run['agent_version']}/{run['run_id']}.json")
    print("findings:")
    print(json.dumps(findings, indent=2))
    print("tool sequence:")
    for event in tool_calls:
        print(f"  {event.get('tool_name')} {event.get('input')}")
    print("per-call tokens:")
    for event in llm_calls:
        print(
            f"  input={event.get('input_tokens')} output={event.get('output_tokens')} "
            f"latency_ms={event.get('latency_ms')}"
        )
    print("metrics:")
    print(run["metrics"])
    if run["error"]:
        print(f"error: {run['error']}")


if __name__ == "__main__":
    main()

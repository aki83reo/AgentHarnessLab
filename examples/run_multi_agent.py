"""One coordinator assigns specialists. The model chooses who to assign."""

import json
import logging
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.execution import run_agent  # noqa: E402
from harness.llm import get_llm  # noqa: E402
from harness.subagent import delegate_task_tool, subagent_catalog  # noqa: E402
from observability.run_tracker import finish_run, record_step, start_run  # noqa: E402
from soc.subagents import SUBAGENTS  # noqa: E402
from soc.tools import get_alert  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
SKILLS_DIR = ROOT / "src" / "soc" / "skills"
PLAN_SOURCE = ROOT / "runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json"
RECURSION_LIMIT = 30
# Published gpt-4.1 rates. This is an estimate, not an invoice.
INPUT_USD_PER_TOKEN = 2.00 / 1_000_000
OUTPUT_USD_PER_TOKEN = 8.00 / 1_000_000
COORDINATOR_PROMPT = (
    "You are the investigation coordinator. "
    "You do not retrieve evidence yourself. Specialists investigate and return findings. "
    "Assign work with delegate_task. Choose the specialist and the task from the descriptions "
    "and the investigation plan. "
    "Read each specialist's findings before you assign the next task. "
    "When findings leave a relevant question unresolved, assign that question to a specialist "
    "whose description covers it. "
    "Correlate evidence IDs across specialists. "
    "Then write the final investigation report and the verdict. "
    "The verdict is true_positive, false_positive, or inconclusive. "
    "Cite exact evidence IDs. Do not invent evidence IDs."
)
logger = logging.getLogger("run_multi_agent")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    saved = json.loads(PLAN_SOURCE.read_text(encoding="utf-8"))
    plan = next(event["output"] for event in saved["trace"] if event["type"] == "plan_created")
    request_text = "Investigate SOC alert alt_20261118_001. The investigation cutoff is 2026-11-18T14:35:00Z."
    run = start_run(
        alert_id=ALERT_ID,
        model="gpt-4.1",
        investigation_as_of=AS_OF,
        user_input=request_text + " Reused plan from " + saved["run_id"] + ".",
        agent_version="subagents_v1",
    )
    started = time.perf_counter()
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
        record_step(
            run,
            {"type": "plan_reused", "output": plan, "status": "ok", "source_run_id": saved["run_id"]},
        )
        alert_context = {
            "alert_id": alert.get("alert_id"),
            "user_id": alert.get("user_id"),
            "device_id": alert.get("device_id"),
            "session_id": alert.get("session_id"),
            "source_ip": alert.get("source_ip"),
        }
        coordinator = {
            "llm": get_llm("gpt-4.1"),
            "system_prompt": COORDINATOR_PROMPT,
            "tools": [delegate_task_tool(SUBAGENTS, SKILLS_DIR, alert_context, AS_OF, run)],
        }
        request = "\n\n".join(
            [
                request_text,
                "Retrieved alert:\n" + json.dumps(alert, indent=2),
                "Investigation plan:\n" + json.dumps(plan, indent=2),
                subagent_catalog(SUBAGENTS),
                (
                    "You choose which specialists to assign, what each task says, "
                    "and whether another assignment is needed."
                ),
            ]
        )
        logger.info("run %s coordinator started", run["run_id"])
        run_agent(run, request, coordinator, recursion_limit=RECURSION_LIMIT, finalize=False)
    except Exception as exc:
        failure = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        logger.error("run %s multi-agent investigation failed: %s", run["run_id"], failure)

    report = _report(run, started, failure)
    finish_run(
        run,
        status="failed" if failure else "completed",
        final_response=report["final_response"],
        error=failure,
        metrics=report["metrics"],
    )
    _print_report(run, report)


def _report(run: dict, started: float, failure: str | None) -> dict:
    llm_calls = [event for event in run["trace"] if event["type"] == "llm_call"]
    coordinator_calls = [event for event in llm_calls if not event.get("subagent_name")]
    specialist_calls = [event for event in llm_calls if event.get("subagent_name")]
    counted = coordinator_calls + specialist_calls
    complete = bool(counted) and all(
        "input_tokens" in event and "output_tokens" in event for event in counted
    )
    input_tokens = sum(event["input_tokens"] for event in counted) if complete else None
    output_tokens = sum(event["output_tokens"] for event in counted) if complete else None
    estimated_cost = None
    if input_tokens is not None and output_tokens is not None:
        estimated_cost = round(
            input_tokens * INPUT_USD_PER_TOKEN + output_tokens * OUTPUT_USD_PER_TOKEN,
            6,
        )
    final_response = None
    if coordinator_calls and not failure:
        final_response = coordinator_calls[-1]["output"]["content"]
    return {
        "final_response": final_response,
        "coordinator_calls": coordinator_calls,
        "specialist_calls": specialist_calls,
        "metrics": {
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "coordinator_llm_calls": len(coordinator_calls),
            "specialist_llm_calls": len(specialist_calls),
            "estimated_cost_usd": estimated_cost,
        },
    }


def _print_report(run: dict, report: dict) -> None:
    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print(f"file: runs/{run['agent_version']}/{run['run_id']}.json")
    print("coordinator llm calls:")
    for event in report["coordinator_calls"]:
        print(
            f"  input={event.get('input_tokens')} output={event.get('output_tokens')} "
            f"latency_ms={event.get('latency_ms')}"
        )
    print("specialist llm calls:")
    for event in report["specialist_calls"]:
        print(
            f"  {event.get('subagent_name')} input={event.get('input_tokens')} "
            f"output={event.get('output_tokens')} latency_ms={event.get('latency_ms')}"
        )
    print("delegations:")
    for event in run["trace"]:
        if event["type"] == "delegation_started":
            print(f"  {event.get('subagent_name')} {event.get('input')}")
    print("skills loaded:")
    for event in run["trace"]:
        if event["type"] == "skill_loaded":
            print(f"  {event.get('subagent_name')} {event.get('input')}")
    print("investigation tools:")
    seen = {}
    for event in run["trace"]:
        if event["type"] != "tool_call" or event.get("tool_name") == "delegate_task":
            continue
        if event.get("tool_name") == "get_alert" and not event.get("subagent_name"):
            print(f"  alert retrieval {event.get('tool_name')} {event.get('input')}")
            continue
        print(f"  {event.get('subagent_name')} {event.get('tool_name')} {event.get('input')}")
        key = (event.get("tool_name"), json.dumps(event.get("input"), sort_keys=True))
        seen.setdefault(key, []).append(event.get("subagent_name"))
    duplicates = {key: names for key, names in seen.items() if len(names) > 1}
    print("duplicate investigation calls:")
    if not duplicates:
        print("  none")
    for (tool_name, arguments), names in duplicates.items():
        print(f"  {tool_name} {arguments} by {names}")
    print("specialist findings:")
    for event in run["trace"]:
        if event["type"] == "delegation_completed":
            print(f"  {event.get('subagent_name')}")
            print(json.dumps(event.get("output"), indent=2))
    print("final report:")
    print(run["final_response"])
    print("metrics:")
    print(run["metrics"])
    if run["error"]:
        print(f"error: {run['error']}")


if __name__ == "__main__":
    main()

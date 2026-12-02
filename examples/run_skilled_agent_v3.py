"""Investigate one alert. The planner selects skills, and those instructions are loaded."""

import json
import logging
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.execution import run_agent  # noqa: E402
from harness.planner import create_plan  # noqa: E402
from harness.skill_loader import discover_skills, load_selected_skills, read_skill_tool, skill_catalog  # noqa: E402
from observability.run_tracker import finish_run, record_step, start_run  # noqa: E402
from soc.agent import soc_agent  # noqa: E402
from soc.prompts import SOC_SKILL_PLANNER_PROMPT  # noqa: E402
from soc.tools import get_alert  # noqa: E402

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
RECURSION_LIMIT = 30
SKILLS_DIR = Path(__file__).resolve().parents[1] / "src" / "soc" / "skills"
REQUEST = (
    "Investigate SOC alert alt_20261118_001. "
    "The investigation cutoff is 2026-11-18T14:35:00Z."
)
# Published gpt-4o-mini rates. This is an estimate, not an invoice.
INPUT_USD_PER_TOKEN = 0.15 / 1_000_000
OUTPUT_USD_PER_TOKEN = 0.60 / 1_000_000
logger = logging.getLogger("run_skilled_agent_v3")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    agent = soc_agent()
    llm = agent["llm"]
    model_name = getattr(llm, "model_name", None) or getattr(llm, "model", "unknown")
    run = start_run(
        alert_id=ALERT_ID,
        model=str(model_name),
        investigation_as_of=AS_OF,
        user_input=REQUEST,
        agent_version="skills_v3",
    )
    started = time.perf_counter()
    failure = None
    try:
        skills = discover_skills(SKILLS_DIR)
        record_step(run, {"type": "skill_discovered", "output": skills, "status": "ok"})
        logger.info(
            "run %s skills discovered: %s",
            run["run_id"],
            ", ".join(skill["name"] for skill in skills),
        )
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
            failure = str(alert["error"])
        else:
            # The planner keeps the investigation tools. read_skill is bound for execution.
            descriptions = [
                {"name": tool.name, "description": tool.description} for tool in agent["tools"]
            ]
            plan = create_plan(
                llm, SOC_SKILL_PLANNER_PROMPT, alert, descriptions, AS_OF, run, skills
            )
            loaded = load_selected_skills(SKILLS_DIR, plan["selected_skills"], run)
            agent["tools"] = [*agent["tools"], read_skill_tool(SKILLS_DIR, run)]
            skill_text = "\n\n".join(
                f"## {item['name']}\nReason: {item['reason']}\n\n{item['instructions']}"
                for item in loaded
            )
            logger.info("run %s execution started", run["run_id"])
            execution_request = "\n\n".join(
                [
                    REQUEST,
                    "Retrieved alert:\n" + json.dumps(alert, indent=2),
                    "Investigation plan:\n" + json.dumps(plan, indent=2),
                    "Selected skill instructions:\n\n" + skill_text,
                    skill_catalog(skills),
                    (
                        "Use this plan as guidance. You choose which tools to call, "
                        "what arguments to pass, and the order. Investigate additional "
                        "relevant evidence when the plan does not cover it. "
                        "Call read_skill for an additional skill when new evidence shows "
                        "that its description applies and its instructions are not included above."
                    ),
                ]
            )
            run_agent(run, execution_request, agent, recursion_limit=RECURSION_LIMIT)
    except Exception as exc:
        failure = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        logger.error("run %s skilled investigation failed: %s", run["run_id"], failure)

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
    if run["status"] == "running":
        finish_run(run, status="failed", error=failure, metrics=metrics)
    else:
        finish_run(
            run,
            status=run["status"],
            final_response=run["final_response"],
            error=run["error"],
            metrics=metrics,
        )
    logger.info(
        "run %s combined input_tokens=%s output_tokens=%s tool_calls=%s duration_ms=%s estimated_cost_usd=%s",
        run["run_id"],
        input_tokens,
        output_tokens,
        len(tool_calls),
        metrics["duration_ms"],
        estimated_cost,
    )

    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print("skills:")
    for event in run["trace"]:
        if event["type"] == "skill_discovered":
            print("  discovered", ", ".join(skill["name"] for skill in event["output"]))
        elif event["type"] == "skill_selected":
            print("  selected", json.dumps(event["output"]))
        elif event["type"] == "skill_loaded":
            print(
                f"  loaded {event['input']['skill_name']} by {event.get('loaded_by')} "
                f"{event.get('tool_call_id') or ''}"
            )
    print("plan:")
    for event in run["trace"]:
        if event["type"] == "plan_created":
            print(json.dumps(event["output"], indent=2))
    print("tool sequence:")
    for event in tool_calls:
        print(f"  {event.get('tool_name')} {event.get('tool_call_id')} {event.get('input')}")
    print("final report:")
    print(run["final_response"])
    print("metrics:")
    print(run["metrics"])
    print(f"file: runs/{run['agent_version']}/{run['run_id']}.json")
    if run["error"]:
        print(f"error: {run['error']}")


if __name__ == "__main__":
    main()

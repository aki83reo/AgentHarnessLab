"""Run one investigation with the native Deep Agent. This file is not a live run."""

import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deep_agents_lab.agent import run_deep_agent, soc_deep_agent  # noqa: E402
from observability.run_tracker import finish_run, start_run  # noqa: E402

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
RECURSION_LIMIT = 30
REQUEST = (
    "Investigate SOC alert alt_20261118_001. "
    "The investigation cutoff is 2026-11-18T14:35:00Z."
)
# Published gpt-4.1 rates. This is an estimate, not an invoice.
INPUT_USD_PER_TOKEN = 2.00 / 1_000_000
OUTPUT_USD_PER_TOKEN = 8.00 / 1_000_000


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    agent = soc_deep_agent()
    run = start_run(
        alert_id=ALERT_ID,
        model="gpt-4.1",
        investigation_as_of=AS_OF,
        user_input=REQUEST,
        agent_version="deep_agents_v1",
    )
    started = time.perf_counter()
    try:
        final = run_deep_agent(run, REQUEST, agent, recursion_limit=RECURSION_LIMIT)
    except Exception as error:
        finish_run(run, status="failed", error=type(error).__name__)
        raise
    duration_ms = int((time.perf_counter() - started) * 1000)
    calls = [event for event in run["trace"] if event["type"] == "llm_call"]
    counted = [event for event in calls if "input_tokens" in event and "output_tokens" in event]
    input_tokens = sum(event["input_tokens"] for event in counted) if len(counted) == len(calls) else None
    output_tokens = sum(event["output_tokens"] for event in counted) if input_tokens is not None else None
    metrics = {
        "duration_ms": duration_ms,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": None,
    }
    if input_tokens is not None:
        metrics["estimated_cost_usd"] = round(
            input_tokens * INPUT_USD_PER_TOKEN + output_tokens * OUTPUT_USD_PER_TOKEN,
            6,
        )
    finish_run(run, final_response=final, metrics=metrics)
    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print("tool sequence:")
    for event in run["trace"]:
        if event["type"] == "tool_call":
            print(f"  {event.get('tool_name')} {event.get('input')}")
    print("final report:")
    print(run["final_response"])
    print("metrics:")
    print(run["metrics"])


if __name__ == "__main__":
    main()

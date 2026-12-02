"""Run one baseline investigation. The model chooses the tools."""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.execution import run_agent  # noqa: E402
from observability.run_tracker import start_run  # noqa: E402
from soc.agent import soc_agent  # noqa: E402

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
RECURSION_LIMIT = 30
REQUEST = (
    "Investigate SOC alert alt_20261118_001. "
    "The investigation cutoff is 2026-11-18T14:35:00Z."
)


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
        agent_version=agent["name"],
    )
    run_agent(run, REQUEST, agent, recursion_limit=RECURSION_LIMIT)

    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print("tool sequence:")
    for event in run["trace"]:
        if event["type"] == "tool_call":
            print(f"  {event.get('tool_name')} {event.get('tool_call_id')} {event.get('input')}")
    print("final report:")
    print(run["final_response"])
    print("metrics:")
    print(run["metrics"])
    if run["error"]:
        print(f"error: {run['error']}")


if __name__ == "__main__":
    main()

"""Ask the model which tool it would call. Do not run that tool.

This checks that the model client starts, that all eleven tools can be bound,
and that the run file records the call. It is not an investigation.
"""

import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.llm import get_llm  # noqa: E402
from observability.run_tracker import finish_run, record_step, start_run  # noqa: E402
from soc.tools import SOC_TOOLS  # noqa: E402

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
REQUEST = (
    "Investigate SOC alert alt_20261118_001 using available investigation tools. "
    "The investigation cutoff is 2026-11-18T14:35:00Z."
)


def visible_error(exc: BaseException) -> str:
    """Drop anything that looks like an API key before it is printed or saved."""
    text = str(exc)
    return re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", text)


def main() -> None:
    llm = get_llm()
    bound = llm.bind_tools(SOC_TOOLS)
    model_name = getattr(llm, "model_name", None) or getattr(llm, "model", "unknown")
    run = start_run(
        alert_id=ALERT_ID,
        model=str(model_name),
        investigation_as_of=AS_OF,
        user_input=REQUEST,
        agent_version="baseline",
    )
    print(f"run_id: {run['run_id']}")
    print(f"model: {model_name}")
    print(f"tools bound: {len(SOC_TOOLS)}")

    started = time.perf_counter()
    try:
        # tool_choice is left unset so the model picks a tool on its own.
        response = bound.invoke(REQUEST)
    except Exception as exc:
        message = visible_error(exc)
        latency_ms = int((time.perf_counter() - started) * 1000)
        record_step(
            run,
            {
                "type": "llm_call",
                "input": REQUEST,
                "output": None,
                "latency_ms": latency_ms,
                "input_tokens": None,
                "output_tokens": None,
                "status": "error",
            },
        )
        finish_run(run, status="failed", error=message, metrics={"latency_ms": latency_ms})
        print(f"model call failed: {message}")
        return

    latency_ms = int((time.perf_counter() - started) * 1000)
    usage = response.usage_metadata or {}
    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    tool_calls = list(response.tool_calls or [])

    print("response content:")
    print(response.content)
    print("tool calls:")
    for call in tool_calls:
        print(f"  name: {call.get('name')}")
        print(f"  id: {call.get('id')}")
        print(f"  args: {call.get('args')}")
    print(f"latency_ms: {latency_ms}")
    print(f"input_tokens: {input_tokens}")
    print(f"output_tokens: {output_tokens}")

    record_step(
        run,
        {
            "type": "llm_call",
            "input": REQUEST,
            "output": {"content": response.content, "tool_calls": tool_calls},
            "latency_ms": latency_ms,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "status": "ok",
        },
    )
    finish_run(
        run,
        status="tool_selection_completed",
        final_response={"content": response.content, "tool_calls": tool_calls},
        metrics={
            "latency_ms": latency_ms,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    )
    print("status: tool_selection_completed")


if __name__ == "__main__":
    main()

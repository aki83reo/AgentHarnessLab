"""Replay one saved plan with gpt-4.1. The planner is not called again."""

import json
import logging
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from harness.execution import run_agent  # noqa: E402
from harness.llm import get_llm  # noqa: E402
from harness.skill_loader import discover_skills, load_selected_skills, read_skill_tool, skill_catalog  # noqa: E402
from observability.run_tracker import finish_run, record_step, start_run  # noqa: E402
from soc.agent import soc_agent  # noqa: E402
from soc.tools import get_alert  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"
RECURSION_LIMIT = 30
SKILLS_DIR = ROOT / "src" / "soc" / "skills"
EXECUTION_MODEL = "gpt-4.1"
# Published gpt-4.1 rates. This is an estimate, not an invoice.
INPUT_USD_PER_TOKEN = 2.00 / 1_000_000
OUTPUT_USD_PER_TOKEN = 8.00 / 1_000_000
REQUEST = (
    "Investigate SOC alert alt_20261118_001. "
    "The investigation cutoff is 2026-11-18T14:35:00Z."
)
SKILL_ACTIVATION = (
    "Before executing investigation tasks, review the available skill descriptions "
    "and identify which skills apply. Load applicable skills using read_skill before "
    "performing their associated investigation tasks. Reassess available skills whenever "
    "new evidence reveals an additional investigation area. Treat the investigation plan "
    "as initial guidance, not as a limit on the investigation. Do not load unrelated skills."
)
SOURCES = {
    "skills_v2_gpt41": ROOT / "runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json",
    "skills_v3_gpt41": ROOT / "runs/skills_v3/549c8bb8-bd21-4d49-be81-37c8942fe163.json",
    "planning_v1_gpt41": ROOT / "runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json",
}
FORBIDDEN_SKILL_TEXT = [
    "read_skill",
    "data-exfiltration",
    "endpoint-investigation",
    "identity-investigation",
    "Available investigation skills",
    "Selected skill instructions",
]
logger = logging.getLogger("run_saved_plan")


class ExecutionModel:
    """The harness binds tools on this object. The first call checks that request."""

    def __init__(self, inner, required_text, forbidden_text=None, require_read_skill=True):
        self.inner = inner
        self.model_name = inner.model_name
        self.required_text = required_text
        self.forbidden_text = forbidden_text or []
        self.require_read_skill = require_read_skill
        self.tool_names = []
        self.payload_names = []

    def bind_tools(self, tools):
        self.tool_names = [tool.name for tool in tools]
        bound = self.inner.bind_tools(tools)
        payload = getattr(bound, "kwargs", {}).get("tools", [])
        names = []
        for item in payload:
            if isinstance(item, dict):
                function = item.get("function") or item
                names.append(function.get("name"))
            else:
                names.append(getattr(item, "name", None))
        self.payload_names = names
        return CheckingBound(bound, self)


class CheckingBound:
    def __init__(self, bound, parent):
        self.bound = bound
        self.parent = parent
        self.checked = False

    def invoke(self, messages, **kwargs):
        if not self.checked:
            text = "\n".join(str(getattr(message, "content", "")) for message in messages)
            missing = [part for part in self.parent.required_text if part not in text]
            present = [part for part in self.parent.forbidden_text if part in text]
            has_read_skill = (
                "read_skill" in self.parent.tool_names or "read_skill" in self.parent.payload_names
            )
            skill_check_failed = has_read_skill != self.parent.require_read_skill
            if missing or present or skill_check_failed:
                raise RuntimeError(
                    "model request check failed "
                    f"missing={missing} present={present} tools={self.parent.tool_names} "
                    f"payload={self.parent.payload_names}"
                )
            self.checked = True
            logger.info(
                "model request checked tools=%s payload_has_read_skill=%s",
                ", ".join(self.parent.tool_names),
                "read_skill" in self.parent.payload_names,
            )
        return self.bound.invoke(messages, **kwargs)


def execution_request(version, alert, plan, skills, loaded):
    if version == "planning_v1_gpt41":
        return "\n\n".join(
            [
                REQUEST,
                "Retrieved alert:\n" + json.dumps(alert, indent=2),
                "Investigation plan:\n" + json.dumps(plan, indent=2),
                (
                    "Use this plan as guidance. You choose which tools to call, "
                    "what arguments to pass, and the order. Investigate additional "
                    "relevant evidence when the plan does not cover it."
                ),
            ]
        )
    if version == "skills_v2_gpt41":
        catalog = ["Available investigation skills:"]
        for skill in skills:
            catalog.append(f"- {skill['name']}: {skill['description']}")
        catalog.append(SKILL_ACTIVATION)
        return "\n\n".join(
            [
                REQUEST,
                "Retrieved alert:\n" + json.dumps(alert, indent=2),
                "Investigation plan:\n" + json.dumps(plan, indent=2),
                "\n".join(catalog),
                (
                    "Use this plan as guidance. You choose which tools to call, "
                    "what arguments to pass, and the order. Investigate additional "
                    "relevant evidence when the plan does not cover it."
                ),
            ]
        )
    skill_text = "\n\n".join(
        f"## {item['name']}\nReason: {item['reason']}\n\n{item['instructions']}" for item in loaded
    )
    return "\n\n".join(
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


def main() -> None:
    version = sys.argv[1]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    saved = json.loads(SOURCES[version].read_text(encoding="utf-8"))
    plan = next(event["output"] for event in saved["trace"] if event["type"] == "plan_created")
    skills = [] if version == "planning_v1_gpt41" else discover_skills(SKILLS_DIR)
    if version == "planning_v1_gpt41":
        required = ["Use this plan as guidance."]
        forbidden = FORBIDDEN_SKILL_TEXT
        require_read_skill = False
    else:
        required = [skill["name"] + ": " + skill["description"] for skill in skills]
        forbidden = []
        require_read_skill = True
        if version == "skills_v3_gpt41":
            required.append(
                "Historical incidents provide context but do not independently confirm a current compromise."
            )
    agent = soc_agent()
    mini = get_llm()
    execution = ChatOpenAI_same_key(mini)
    agent["llm"] = ExecutionModel(
        execution,
        required,
        forbidden_text=forbidden,
        require_read_skill=require_read_skill,
    )
    run = start_run(
        alert_id=ALERT_ID,
        model=EXECUTION_MODEL,
        investigation_as_of=AS_OF,
        user_input=REQUEST + " Reused plan from " + saved["run_id"] + ".",
        agent_version=version,
    )
    started = time.perf_counter()
    failure = None
    try:
        loaded = []
        if version != "planning_v1_gpt41":
            record_step(run, {"type": "skill_discovered", "output": skills, "status": "ok"})
        if version == "skills_v3_gpt41":
            record_step(run, {"type": "skill_selected", "output": plan["selected_skills"], "status": "ok"})
            loaded = load_selected_skills(SKILLS_DIR, plan["selected_skills"], run)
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
        record_step(run, {"type": "plan_reused", "output": plan, "status": "ok", "source_run_id": saved["run_id"]})
        if version == "planning_v1_gpt41":
            agent["tools"] = list(agent["tools"])
        else:
            agent["tools"] = [*agent["tools"], read_skill_tool(SKILLS_DIR, run)]
        request = execution_request(version, alert, plan, skills, loaded)
        missing = [part for part in required if part not in request]
        present = [part for part in forbidden if part in request]
        if missing or present:
            raise RuntimeError(f"execution request check failed missing={missing} present={present}")
        if require_read_skill and "read_skill" not in request:
            raise RuntimeError("execution request is missing read_skill")
        logger.info("run %s execution started model=%s", run["run_id"], EXECUTION_MODEL)
        run_agent(run, request, agent, recursion_limit=RECURSION_LIMIT)
    except Exception as exc:
        failure = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        logger.error("run %s comparison failed: %s", run["run_id"], failure)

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
    print(f"run_id: {run['run_id']}")
    print(f"status: {run['status']}")
    print(f"file: runs/{run['agent_version']}/{run['run_id']}.json")
    print("metrics:")
    print(run["metrics"])
    if run["error"]:
        print(f"error: {run['error']}")


def ChatOpenAI_same_key(mini):
    """Same client settings as the lab model, with the execution model name changed."""
    from langchain_openai import ChatOpenAI

    api_key = getattr(mini, "openai_api_key", None)
    key = api_key.get_secret_value() if hasattr(api_key, "get_secret_value") else api_key
    logger.info("execution model initialized name=%s", EXECUTION_MODEL)
    return ChatOpenAI(model=EXECUTION_MODEL, api_key=key, temperature=0)


if __name__ == "__main__":
    main()

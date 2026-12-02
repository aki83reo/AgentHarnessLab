"""Ask a model for an investigation plan. The plan is not executed."""

from __future__ import annotations

import json
import logging
import re
import time

from langchain_core.messages import HumanMessage, SystemMessage

from observability.run_tracker import record_step
from observability.tracing import llm_call_event

logger = logging.getLogger(__name__)


def create_plan(
    llm,
    system_prompt: str,
    alert: dict,
    tool_descriptions: list,
    investigation_as_of: str,
    run: dict,
    skills: list | None = None,
) -> dict:
    """Call the model once, store the call, and store the parsed plan.

    The model receives the alert, the cutoff, and tool descriptions. It does
    not receive tools it can call. When skills are supplied, it also receives
    their names and descriptions and must return selected_skills. The caller
    finishes the run.
    """
    run_id = run["run_id"]
    request = {
        "alert": alert,
        "investigation_as_of": investigation_as_of,
        "available_tools": tool_descriptions,
    }
    allowed_skills = None
    if skills is not None:
        request["available_skills"] = [
            {"name": skill["name"], "description": skill["description"]} for skill in skills
        ]
        allowed_skills = {skill["name"] for skill in skills}
    history = [HumanMessage(content=json.dumps(request, indent=2))]
    messages = [SystemMessage(content=system_prompt), *history]
    logger.info("run %s planner started", run_id)
    logger.debug("run %s planner request %s", run_id, messages)

    started = time.perf_counter()
    try:
        response = llm.invoke(messages)
    except Exception as exc:
        text = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        logger.error("run %s planner failed: %s", run_id, text)
        raise

    latency_ms = int((time.perf_counter() - started) * 1000)
    event = llm_call_event(response, history, system_prompt, latency_ms)
    record_step(run, event)
    if "input_tokens" in event and "output_tokens" in event:
        logger.info(
            "run %s token usage input=%s output=%s",
            run_id,
            event["input_tokens"],
            event["output_tokens"],
        )
    logger.debug("run %s planner response %s", run_id, event["output"])
    logger.info("run %s planner model completed latency_ms=%s", run_id, latency_ms)

    content = response.content if isinstance(response.content, str) else ""
    try:
        plan = _parse_plan(content, allowed_skills)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.error("run %s planner failed: %s", run_id, exc)
        raise
    record_step(run, {"type": "plan_created", "output": plan, "status": "ok"})
    if allowed_skills is not None:
        record_step(run, {"type": "skill_selected", "output": plan["selected_skills"], "status": "ok"})
        chosen = ", ".join(item["name"] for item in plan["selected_skills"]) or "(none)"
        logger.info("run %s planner selected skills %s", run_id, chosen)
    logger.info(
        "run %s planner tasks %s",
        run_id,
        "; ".join(f"{task['task_id']}: {task['objective']}" for task in plan["tasks"]),
    )
    return plan


def _parse_plan(content: str, allowed_skills: set | None = None) -> dict:
    """Read the JSON object the prompt asked for."""
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    plan = json.loads(text)
    if not isinstance(plan, dict):
        raise ValueError("Planner response must be a JSON object.")
    objective = plan.get("investigation_objective")
    tasks = plan.get("tasks")
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("investigation_objective must be a non-empty string.")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list.")
    seen = set()
    for index, task in enumerate(tasks):
        if not isinstance(task, dict):
            raise ValueError(f"tasks[{index}] must be an object.")
        task_id = task.get("task_id")
        task_objective = task.get("objective")
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError(f"tasks[{index}].task_id must be a non-empty string.")
        if not isinstance(task_objective, str) or not task_objective.strip():
            raise ValueError(f"tasks[{index}].objective must be a non-empty string.")
        if task_id in seen:
            raise ValueError(f"Duplicate task_id {task_id!r}.")
        seen.add(task_id)
    if allowed_skills is None:
        return plan
    selected = plan.get("selected_skills")
    if not isinstance(selected, list):
        raise ValueError("selected_skills must be a list.")
    chosen = set()
    for index, item in enumerate(selected):
        if not isinstance(item, dict):
            raise ValueError(f"selected_skills[{index}] must be an object.")
        name = item.get("name")
        reason = item.get("reason")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"selected_skills[{index}].name must be a non-empty string.")
        if name not in allowed_skills:
            raise ValueError(f"selected_skills[{index}] name {name!r} is not an available skill.")
        if name in chosen:
            raise ValueError(f"Duplicate selected skill {name!r}.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"selected_skills[{index}].reason must be a non-empty string.")
        chosen.add(name)
    return plan

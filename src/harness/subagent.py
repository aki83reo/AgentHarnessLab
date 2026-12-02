"""Run one specialist configuration.

The caller owns the investigation run. This module records the specialist's
steps and returns its findings. It does not finish that run.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from typing import Annotated

from langchain_core.tools import InjectedToolCallId, tool

from harness.execution import run_agent
from harness.llm import get_llm
from harness.skill_loader import load_skill
from observability.run_tracker import record_step

logger = logging.getLogger(__name__)

FINDING_FIELDS = (
    "subagent_name",
    "findings",
    "missing_evidence",
    "unresolved_questions",
    "recommended_followup",
)


def run_subagent(
    subagent: dict,
    task: str,
    alert_context: object,
    investigation_as_of: str,
    skills_dir,
    run: dict,
    delegation_tool_call_id: str | None = None,
) -> dict:
    """Investigate one assigned task and return the specialist's findings."""
    name = subagent["name"]
    record_step(run, _specialist_event(
        "subagent_started",
        name,
        delegation_tool_call_id,
        input={"task": task, "investigation_as_of": investigation_as_of},
        status="ok",
    ))
    try:
        llm = get_llm(subagent["model_name"])
        instructions = load_skill(skills_dir, subagent["skill_name"])
        record_step(run, _specialist_event(
            "skill_loaded",
            name,
            delegation_tool_call_id,
            loaded_by="subagent",
            input={"skill_name": subagent["skill_name"]},
            status="ok",
        ))
        # A specialist investigates. It does not receive the delegation tool.
        tools = [item for item in subagent["tools"] if getattr(item, "name", None) != "delegate_task"]
        agent = {
            "llm": llm,
            "system_prompt": subagent["instructions"],
            "tools": tools,
        }
        request = _context(subagent, task, alert_context, investigation_as_of, instructions)
        run_agent(
            run,
            request,
            agent,
            finalize=False,
            subagent_name=name,
            delegation_tool_call_id=delegation_tool_call_id,
        )
        findings = _findings(name, run)
    except Exception as exc:
        text = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        record_step(run, _specialist_event(
            "subagent_completed",
            name,
            delegation_tool_call_id,
            status="error",
            error=text,
        ))
        logger.error("run %s subagent %s failed: %s", run["run_id"], name, text)
        raise RuntimeError(text) from None

    record_step(run, _specialist_event(
        "subagent_completed",
        name,
        delegation_tool_call_id,
        output=findings,
        status="ok",
    ))
    logger.info("run %s subagent %s completed", run["run_id"], name)
    return findings


def subagent_catalog(subagents: list[dict]) -> str:
    """Names and descriptions only. Prompts and skill instructions stay out."""
    lines = ["Available specialists:"]
    for subagent in subagents:
        lines.append(f"- {subagent['name']}: {subagent['description']}")
    return "\n".join(lines)


def delegate_task_tool(subagents: list[dict], skills_dir, alert_context, investigation_as_of: str, run: dict):
    """A tool the main agent can call to assign one task to a registered specialist."""
    by_name = {}
    for subagent in subagents:
        if subagent["name"] in by_name:
            raise ValueError(f"More than one specialist is named {subagent['name']!r}.")
        by_name[subagent["name"]] = subagent
    # One specialist at a time, even when several delegations arrive together.
    execution_lock = threading.Lock()

    @tool
    def delegate_task(
        subagent_name: str,
        task: str,
        context: str,
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> str:
        """Assign one task to a registered specialist and return that specialist's findings.

        subagent_name is the specialist's registered name. task is the assigned
        investigation task. context is extra detail as text or a JSON object.
        The original alert and the investigation cutoff stay in force.
        """
        with execution_lock:
            return _delegate(
                by_name,
                skills_dir,
                alert_context,
                investigation_as_of,
                run,
                subagent_name,
                task,
                context,
                tool_call_id,
            )

    return delegate_task


def _specialist_event(event_type: str, name: str, delegation_tool_call_id: str | None, **fields) -> dict:
    event = {"type": event_type, "subagent_name": name}
    if delegation_tool_call_id:
        event["delegation_tool_call_id"] = delegation_tool_call_id
    event.update(fields)
    return event


def _delegate(
    by_name: dict,
    skills_dir,
    alert_context,
    investigation_as_of: str,
    run: dict,
    subagent_name: str,
    task: str,
    context: str,
    tool_call_id: str,
) -> str:
    subagent = by_name.get(subagent_name)
    if subagent is None:
        text = f"Unknown specialist {subagent_name!r}."
        record_step(run, {
            "type": "delegation_failed",
            "tool_name": "delegate_task",
            "tool_call_id": tool_call_id,
            "input": {"subagent_name": subagent_name, "task": task},
            "error": text,
            "status": "error",
        })
        logger.info("run %s delegation rejected name=%s", run["run_id"], subagent_name)
        return text

    record_step(run, {
        "type": "delegation_started",
        "tool_name": "delegate_task",
        "tool_call_id": tool_call_id,
        "subagent_name": subagent_name,
        "input": {"task": task},
        "status": "ok",
    })
    try:
        findings = run_subagent(
            subagent,
            task,
            _assigned_context(alert_context, context),
            investigation_as_of,
            skills_dir,
            run,
            delegation_tool_call_id=tool_call_id,
        )
    except Exception as exc:
        text = re.sub(r"sk-[A-Za-z0-9_\-]+", "[redacted]", str(exc))
        record_step(run, {
            "type": "delegation_failed",
            "tool_name": "delegate_task",
            "tool_call_id": tool_call_id,
            "subagent_name": subagent_name,
            "error": text,
            "status": "error",
        })
        logger.error("run %s delegation %s failed: %s", run["run_id"], tool_call_id, text)
        return text

    record_step(run, {
        "type": "delegation_completed",
        "tool_name": "delegate_task",
        "tool_call_id": tool_call_id,
        "subagent_name": subagent_name,
        "output": findings,
        "status": "ok",
    })
    logger.info("run %s delegation %s completed specialist=%s", run["run_id"], tool_call_id, subagent_name)
    return json.dumps(findings)


def _assigned_context(alert_context, supplied: str) -> dict:
    """Keep the original alert fields. Extra delegated detail may be added."""
    assigned = _context_object(supplied)
    for key in ("investigation_as_of", "cutoff", "as_of"):
        assigned.pop(key, None)
    if isinstance(alert_context, dict):
        assigned.update(alert_context)
    return assigned


def _context_object(supplied: str) -> dict:
    if not isinstance(supplied, str) or not supplied.strip():
        return {}
    try:
        data = json.loads(supplied)
    except json.JSONDecodeError:
        return {"details": supplied}
    if isinstance(data, dict):
        return data
    return {"details": supplied}


def _context(subagent: dict, task: str, alert_context: object, investigation_as_of: str, instructions: str) -> str:
    schema = {
        "subagent_name": subagent["name"],
        "findings": [{"statement": "what the evidence shows", "evidence_ids": ["exact_event_id"]}],
        "missing_evidence": ["evidence that was not retrieved"],
        "unresolved_questions": ["question the evidence does not answer"],
        "recommended_followup": ["investigation the main agent may still need"],
    }
    return "\n\n".join(
        [
            "Assigned task:\n" + task,
            "Alert context:\n" + json.dumps(alert_context, indent=2, default=str),
            "Investigation cutoff: " + investigation_as_of,
            "Skill instructions:\n" + instructions,
            (
                "Reply with one JSON object and no other text. "
                "Every finding must cite the exact evidence IDs that support it. "
                "Do not decide the overall investigation verdict.\n"
                + json.dumps(schema, indent=2)
            ),
        ]
    )


def _findings(name: str, run: dict) -> dict:
    calls = [
        event
        for event in run["trace"]
        if event["type"] == "llm_call" and event.get("subagent_name") == name
    ]
    if not calls:
        raise ValueError(f"{name} did not return findings.")
    text = calls[-1]["output"]["content"]
    if not isinstance(text, str):
        text = str(text)
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1]
        if "```" in stripped:
            stripped = stripped[: stripped.rfind("```")]
    data = json.loads(stripped.strip())
    if not isinstance(data, dict) or any(field not in data for field in FINDING_FIELDS):
        raise ValueError(f"{name} findings are missing a required field.")
    return {field: data[field] for field in FINDING_FIELDS}

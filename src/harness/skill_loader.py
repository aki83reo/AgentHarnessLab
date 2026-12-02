"""Read skill names and instructions from a directory of SKILL.md files.

The directory can belong to any domain. This module does not import an
investigation's tools or prompts.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

import yaml
from langchain_core.tools import InjectedToolCallId, tool

from observability.run_tracker import record_step

logger = logging.getLogger(__name__)


def discover_skills(skills_dir) -> list[dict]:
    """Return each skill's name and description. The instructions stay on disk."""
    root = Path(skills_dir).resolve()
    found = []
    for path in sorted(root.rglob("SKILL.md")):
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            logger.warning("skipped skill file outside %s: %s", root, resolved)
            continue
        text = resolved.read_text(encoding="utf-8")
        if not text.startswith("---"):
            raise ValueError(f"{resolved} has no YAML frontmatter.")
        _prefix, raw, _body = text.split("---", 2)
        meta = yaml.safe_load(raw)
        if (
            not isinstance(meta, dict)
            or not isinstance(meta.get("name"), str)
            or not meta["name"].strip()
            or not isinstance(meta.get("description"), str)
            or not meta["description"].strip()
        ):
            raise ValueError(f"{resolved} frontmatter needs a name and a description.")
        found.append({"name": meta["name"], "description": meta["description"]})
    found.sort(key=lambda item: item["name"])
    logger.info(
        "discovered %s skills: %s",
        len(found),
        ", ".join(item["name"] for item in found) or "(none)",
    )
    return found


def load_skill(skills_dir, skill_name: str) -> str:
    """Return the investigation instructions for one registered skill name."""
    if (
        not isinstance(skill_name, str)
        or skill_name in {"", ".", ".."}
        or Path(skill_name).name != skill_name
    ):
        raise ValueError(f"Unknown skill {skill_name!r}.")
    root = Path(skills_dir).resolve()
    instructions = None
    for path in sorted(root.rglob("SKILL.md")):
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            logger.warning("skipped skill file outside %s: %s", root, resolved)
            continue
        text = resolved.read_text(encoding="utf-8")
        if not text.startswith("---"):
            raise ValueError(f"{resolved} has no YAML frontmatter.")
        _prefix, raw, body = text.split("---", 2)
        meta = yaml.safe_load(raw)
        if not isinstance(meta, dict) or meta.get("name") != skill_name:
            continue
        if instructions is not None:
            raise ValueError(f"More than one skill is named {skill_name!r}.")
        instructions = body.strip()
    if instructions is None:
        raise ValueError(f"Unknown skill {skill_name!r}.")
    logger.info("loaded skill %s", skill_name)
    return instructions


def skill_catalog(skills: list[dict]) -> str:
    """Names and descriptions, and how to ask for one skill's instructions."""
    lines = ["Available investigation skills:"]
    for skill in skills:
        lines.append(f"- {skill['name']}: {skill['description']}")
    lines.append(
        "Call read_skill with a skill's name when that skill is relevant. "
        "It returns that skill's investigation guidance."
    )
    return "\n".join(lines)


def read_skill_tool(skills_dir, run: dict):
    """A tool the model can call to load one skill by its registered name."""

    @tool
    def read_skill(skill_name: str, tool_call_id: Annotated[str, InjectedToolCallId]) -> str:
        """Return the investigation guidance for one available skill.

        Pass the skill's registered name. The result is that skill's instructions.
        """
        try:
            instructions = load_skill(skills_dir, skill_name)
        except ValueError as exc:
            logger.info("run %s read_skill rejected name=%s", run["run_id"], skill_name)
            return str(exc)
        record_step(
            run,
            {
                "type": "skill_loaded",
                "loaded_by": "agent",
                "tool_name": "read_skill",
                "tool_call_id": tool_call_id,
                "input": {"skill_name": skill_name},
                "status": "ok",
            },
        )
        logger.info("run %s agent loaded skill %s tool_call_id=%s", run["run_id"], skill_name, tool_call_id)
        return instructions

    return read_skill


def load_selected_skills(skills_dir, selected_skills: list, run: dict) -> list[dict]:
    """Load the skills named in a plan. Other skills stay unloaded."""
    loaded = []
    for item in selected_skills:
        instructions = load_skill(skills_dir, item["name"])
        record_step(
            run,
            {
                "type": "skill_loaded",
                "loaded_by": "harness",
                "input": {"skill_name": item["name"], "reason": item["reason"]},
                "status": "ok",
            },
        )
        logger.info("run %s harness loaded skill %s", run["run_id"], item["name"])
        loaded.append(
            {"name": item["name"], "reason": item["reason"], "instructions": instructions}
        )
    return loaded

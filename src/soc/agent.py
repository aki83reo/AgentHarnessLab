"""Configuration for the SOC investigation agent.

The harness runs this dictionary. This module does not build the graph or write the run file.
"""

import logging

from harness.llm import get_llm
from soc.prompts import SOC_SYSTEM_PROMPT
from soc.tools import SOC_TOOLS

logger = logging.getLogger(__name__)


def soc_agent(llm=None) -> dict:
    """Name, model, prompt, and tools.

    Tests pass a scripted model. A normal run leaves llm empty and reads the environment.
    """
    model = get_llm() if llm is None else llm
    agent = {
        "name": "baseline",
        "llm": model,
        "system_prompt": SOC_SYSTEM_PROMPT,
        "tools": SOC_TOOLS,
    }
    model_name = getattr(model, "model_name", None) or getattr(model, "model", None) or type(model).__name__
    logger.info("agent %s initialized model=%s", agent["name"], model_name)
    logger.info("registered tools: %s", ", ".join(tool.name for tool in agent["tools"]))
    return agent

"""One ChatOpenAI model for the baseline agent.

The key is read from the environment and passed to the client. It is not
logged and it is not written into run files.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# src/harness/llm.py -> repository root.
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "gpt-4o-mini"
logger = logging.getLogger(__name__)


def get_llm(model: str | None = None) -> ChatOpenAI:
    """Build the chat model. Temperature is 0 so a repeat is as stable as the API allows.

    A caller can name the model. Otherwise the environment chooses it.
    """
    # override=False keeps a key that is already set in the process environment.
    load_dotenv(ROOT / ".env", override=False)
    chosen = model or os.environ.get("LLM_MODEL") or DEFAULT_MODEL
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
    if not api_key:
        raise RuntimeError("Set OPENAI_API_KEY in the environment. The key is not printed.")
    logger.info("model initialized name=%s", chosen)
    return ChatOpenAI(model=chosen, api_key=api_key, temperature=0)

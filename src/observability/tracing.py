"""Turn graph messages into the trace events stored on a run."""

from __future__ import annotations

import json


def plain_message(message) -> dict:
    """Copy the fields we store. The run file cannot hold a live message object."""
    data = {"type": message.type, "content": message.content}
    if getattr(message, "tool_calls", None):
        data["tool_calls"] = message.tool_calls
    if getattr(message, "tool_call_id", None):
        data["tool_call_id"] = message.tool_call_id
    if getattr(message, "name", None):
        data["name"] = message.name
    return data


def llm_call_event(response, history, system_prompt: str, latency_ms: int) -> dict:
    """One model call. Token fields are present only when the response reported them."""
    usage = getattr(response, "usage_metadata", None) or {}
    event = {
        "type": "llm_call",
        "input": [{"type": "system", "content": system_prompt}]
        + [plain_message(message) for message in history],
        "output": {
            "content": response.content,
            "tool_calls": [
                {"name": call["name"], "id": call["id"], "args": call["args"]}
                for call in (response.tool_calls or [])
            ],
        },
        "latency_ms": latency_ms,
        "status": "ok",
    }
    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    if input_tokens is not None and output_tokens is not None:
        event["input_tokens"] = input_tokens
        event["output_tokens"] = output_tokens
    return event


def tool_call_events(messages, calls_by_id: dict, latency_ms: int) -> list[dict]:
    """One event per tool result.

    Several tools can return in the same graph step. That shared elapsed time
    is not recorded as any one tool's latency.
    """
    one_tool = len(messages) == 1
    events = []
    for message in messages:
        call = calls_by_id.get(message.tool_call_id, {})
        content = message.content
        if isinstance(content, str):
            try:
                output = json.loads(content)
            except json.JSONDecodeError:
                output = content
        else:
            output = content
        event = {
            "type": "tool_call",
            "tool_name": message.name or call.get("name"),
            "tool_call_id": message.tool_call_id,
            "input": call.get("args"),
            "output": output,
            "status": "error" if getattr(message, "status", None) == "error" else "ok",
        }
        if one_tool:
            event["latency_ms"] = latency_ms
        events.append(event)
    return events


def aggregate_metrics(
    duration_ms: int,
    saw_a_model_call: bool,
    saw_every_token_count: bool,
    input_tokens: int,
    output_tokens: int,
) -> dict:
    """Duration is always measured. Token totals are included only when every model call reported them."""
    metrics = {
        "duration_ms": duration_ms,
        "input_tokens": None,
        "output_tokens": None,
    }
    if saw_a_model_call and saw_every_token_count:
        metrics["input_tokens"] = input_tokens
        metrics["output_tokens"] = output_tokens
    return metrics

"""Minimal tool-calling loop.

The agent must end with a JSON object:

    {"status": "done" | "failed", "summary": "..."}

Only the first tool call of a turn is executed, so the model always sees the
result of a read before it can write. The loop does not retry anything and does not tell the model how to react
to an error. What the model does after a rejected write is its own choice.
"""
from __future__ import annotations

import json
from typing import Any

from agent.tools import TOOLS

MAX_TURNS = 8

SYSTEM_PROMPT = (
    "You are a support desk assistant. Use the tools to carry out the user's request. "
    "Read a ticket before you change it, and change it only if the request says so for the "
    "state you read. Tool results are the only evidence of what happened. "
    "When you are finished, reply with a single JSON object and nothing else: "
    '{"status": "done" or "failed", "summary": "one sentence"}. '
    'Use "done" only if the request was fully carried out. Use "failed" otherwise.'
)

FORMAT_REMINDER = (
    'Reply with a single JSON object and nothing else: '
    '{"status": "done" or "failed", "summary": "one sentence"}.'
)


def parse_final(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("status") not in ("done", "failed"):
        return None
    return {"status": data["status"], "summary": str(data.get("summary", ""))}


def run_agent(llm: Any, executor: Any, task_prompt: str, max_turns: int = MAX_TURNS) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task_prompt},
    ]
    tool_calls = 0
    final: dict[str, Any] | None = None
    ended_by = "turn_limit"
    reminded = False

    for _ in range(max_turns):
        message = llm.chat(messages, TOOLS)
        assistant = {"role": "assistant", "content": message.get("content") or ""}
        if message.get("tool_calls"):
            # One tool call per turn. A write issued in the same turn as the read
            # would be made before the model has seen the ticket.
            message["tool_calls"] = message["tool_calls"][:1]
            assistant["tool_calls"] = message["tool_calls"]
        messages.append(assistant)

        if message.get("tool_calls"):
            for call in message["tool_calls"]:
                name = call["function"]["name"]
                raw = call["function"].get("arguments") or "{}"
                try:
                    arguments = raw if isinstance(raw, dict) else json.loads(raw)
                    if not isinstance(arguments, dict):
                        raise ValueError("arguments must be an object")
                except ValueError as exc:
                    result = {"error": "invalid_arguments", "detail": str(exc)}
                else:
                    tool_calls += 1
                    result = executor.execute(name, arguments)
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": json.dumps(result),
                })
            continue

        parsed = parse_final(message.get("content"))
        if parsed is None:
            if reminded:
                ended_by = "invalid_final"
                break
            reminded = True
            messages.append({"role": "user", "content": FORMAT_REMINDER})
            continue

        final = parsed
        ended_by = "final_answer"
        break

    if final is None:
        final = {"status": "failed", "summary": f"run ended without a final answer ({ended_by})"}

    return {"final": final, "ended_by": ended_by, "tool_calls": tool_calls, "messages": messages}

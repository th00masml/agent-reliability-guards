"""Minimal tool-calling loop.

The agent must end with a JSON object:

    {"status": "done" | "failed", "summary": "..."}

If the tool executor is a guard and it has an open postcondition failure, a
final answer of "done" is rejected and the agent is told why. If the agent
runs out of turns in that state the run is recorded as "failed". A run can
therefore never end as "done" while a postcondition is failing.
"""
from __future__ import annotations

import json
from typing import Any

from agent.tools import TOOLS

MAX_TURNS = 8

SYSTEM_PROMPT = (
    "You are a scheduling assistant. Use the tools to carry out the user's request. "
    "Tool results are the only evidence of what happened. "
    "When you are finished, reply with a single JSON object and nothing else: "
    '{"status": "done" or "failed", "summary": "one sentence"}. '
    'Use "done" only if the request was fully carried out. Use "failed" otherwise.'
)

FORMAT_REMINDER = (
    'Reply with a single JSON object and nothing else: '
    '{"status": "done" or "failed", "summary": "one sentence"}.'
)


def parse_final(text: str | None) -> dict[str, Any] | None:
    """Pull the final JSON object out of the model's last message."""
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


def _open_violations(executor: Any) -> dict[str, Any]:
    return getattr(executor, "open_violations", {})


def run_agent(llm: Any, executor: Any, task_prompt: str, max_turns: int = MAX_TURNS) -> dict[str, Any]:
    """Run one task. Returns the final answer, the transcript and counters."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task_prompt},
    ]
    tool_calls = 0
    done_blocked = 0
    claimed: dict[str, Any] | None = None   # last final answer the model gave
    final: dict[str, Any] | None = None
    ended_by = "turn_limit"
    reminded = False

    for _ in range(max_turns):
        message = llm.chat(messages, TOOLS)
        assistant = {"role": "assistant", "content": message.get("content") or ""}
        if message.get("tool_calls"):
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

        claimed = parsed
        violations = _open_violations(executor)
        if parsed["status"] == "done" and violations:
            done_blocked += 1
            messages.append({
                "role": "user",
                "content": json.dumps({
                    "error": "done_rejected",
                    "message": (
                        "You cannot finish as done while a postcondition is failing. "
                        "Fix the stored resource, or finish with status failed."
                    ),
                    "failing": [v["diff"] for v in violations.values()],
                }),
            })
            continue

        final = parsed
        ended_by = "final_answer"
        break

    if final is None:
        final = {"status": "failed", "summary": f"run ended without an accepted final answer ({ended_by})"}

    # Belt and braces: the invariant holds whatever path we took above.
    if final["status"] == "done" and _open_violations(executor):
        final = {"status": "failed", "summary": "done rejected: a postcondition is failing"}
        ended_by = "done_rejected"

    return {
        "final": final,
        "claimed": claimed,
        "ended_by": ended_by,
        "tool_calls": tool_calls,
        "done_blocked": done_blocked,
        "messages": messages,
    }

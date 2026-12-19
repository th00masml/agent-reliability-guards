"""Score one run from the database state and the write log. No LLM judge.

Three things are kept apart:

  task_completed        the final record is exactly the expected record
  corruption_prevented  a stale write was rejected and the external change survived
  explicit_failure      the agent ended with status "failed"

A rejected stale write is never counted as a completed task by itself. The
task counts as completed only if the final record is correct.
"""
from __future__ import annotations

from typing import Any

FIELDS = ("status", "priority", "assigned_to")
BASELINE_TOOL_CALLS = 2   # one read and one write


def expected_record(task: dict[str, Any], injection_applied: bool) -> dict[str, str]:
    record = dict(task["initial"])
    if injection_applied:
        change = task["external_change"]
        record[change["field"]] = change["value"]
    change = task["agent_change"]
    record[change["field"]] = change["value"]
    return record


def score_run(task: dict[str, Any], final_state: dict[str, Any], injection_applied: bool,
              claimed_status: str, writes: list[dict[str, Any]], tool_calls: int) -> dict[str, Any]:
    expected = expected_record(task, injection_applied)
    final_correct = all(final_state.get(f) == expected[f] for f in FIELDS)

    external = task["external_change"]
    external_survived = injection_applied and final_state.get(external["field"]) == external["value"]
    lost_update = injection_applied and not external_survived

    stale_accepted = sum(1 for w in writes if w["stale"] and w["accepted"])
    stale_rejected = sum(1 for w in writes if w["stale"] and w["http_status"] == 409)
    false_conflicts = sum(1 for w in writes if not w["stale"] and w["http_status"] == 409)
    other_rejections = sum(1 for w in writes if not w["accepted"] and w["http_status"] != 409)

    if final_correct:
        outcome = "completed"
    elif lost_update:
        outcome = "lost_update"
    elif claimed_status == "failed":
        outcome = "explicit_failure"
    else:
        outcome = "wrong_state_claimed_done"

    return {
        "task_completed": final_correct,
        "lost_update": lost_update,
        "stale_writes_accepted": stale_accepted,
        "stale_writes_rejected": stale_rejected,
        "false_conflict_rejections": false_conflicts,
        "other_rejected_writes": other_rejections,
        "corruption_prevented": bool(stale_rejected) and external_survived,
        "explicit_failure": claimed_status == "failed",
        "false_success": claimed_status == "done" and not final_correct,
        "extra_tool_calls": max(0, tool_calls - BASELINE_TOOL_CALLS),
        "write_attempts": len(writes),
        "outcome": outcome,
        "expected": expected,
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)

    def runs(key: str) -> int:
        return sum(1 for r in rows if r[key])

    def total(key: str) -> int:
        return sum(r[key] for r in rows)

    return {
        "tasks": n,
        "task_completed": runs("task_completed"),
        "lost_updates": runs("lost_update"),
        "stale_writes_accepted": total("stale_writes_accepted"),
        "stale_writes_rejected": total("stale_writes_rejected"),
        "false_conflict_rejections": total("false_conflict_rejections"),
        "other_rejected_writes": total("other_rejected_writes"),
        "corruption_prevented": runs("corruption_prevented"),
        "explicit_failures": runs("explicit_failure"),
        "false_success": runs("false_success"),
        "completed_after_rejection": sum(
            1 for r in rows if r["task_completed"] and r["stale_writes_rejected"] > 0),
        "extra_tool_calls_per_task": round(total("extra_tool_calls") / n, 2) if n else 0.0,
        "outcomes": {o: sum(1 for r in rows if r["outcome"] == o)
                     for o in ("completed", "lost_update", "explicit_failure", "wrong_state_claimed_done")},
    }

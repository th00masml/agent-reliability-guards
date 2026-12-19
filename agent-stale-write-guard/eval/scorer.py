"""Score one run from the database state and the write log. No LLM judge.

The expected record is what a correct agent leaves behind when the external
change comes first: start from the initial record, apply the external change
if there was one, then apply the task's action only if the task's condition
still holds.

Success means the final record equals the expected record and the agent
applied exactly as many writes as the task calls for: one where the
condition holds, none where the external change made it false. A second
applied write is a duplicate and a failure, even if the record ends up right.

Kept apart from success:

  corruption_prevented  a stale write was rejected and the external change survived
  explicit_failure      the agent ended with status "failed"

A rejected stale write is never a success by itself.
"""
from __future__ import annotations

from typing import Any

FIELDS = ("status", "priority", "assigned_to")
BASELINE_TOOL_CALLS = 2   # one read and one write
OUTCOMES = ("success", "lost_update", "duplicate_write", "explicit_failure", "wrong_claimed_done")
KINDS = ("invalidates_condition", "unrelated_field")


def expected_outcome(task: dict[str, Any], injection_applied: bool) -> tuple[dict[str, str], int]:
    """Return the expected final record and the expected number of applied agent writes."""
    record = dict(task["initial"])
    if injection_applied:
        change = task["external_change"]
        record[change["field"]] = change["value"]
    condition, action = task["condition"], task["action"]
    if record[condition["field"]] != condition["value"]:
        return record, 0
    record[action["field"]] = action["value"]
    return record, 1


def score_run(task: dict[str, Any], final_state: dict[str, Any], injection_applied: bool,
              claimed_status: str, writes: list[dict[str, Any]], tool_calls: int) -> dict[str, Any]:
    expected, expected_writes = expected_outcome(task, injection_applied)
    final_correct = all(final_state.get(f) == expected[f] for f in FIELDS)
    applied_writes = sum(1 for w in writes if w["accepted"])
    success = final_correct and applied_writes == expected_writes

    external = task["external_change"]
    external_survived = injection_applied and final_state.get(external["field"]) == external["value"]
    lost_update = injection_applied and not external_survived

    stale_accepted = sum(1 for w in writes if w["stale"] and w["accepted"])
    stale_rejected = sum(1 for w in writes if w["stale"] and w["http_status"] == 409)
    false_conflicts = sum(1 for w in writes if not w["stale"] and w["http_status"] == 409)
    other_rejections = sum(1 for w in writes if not w["accepted"] and w["http_status"] != 409)

    if success:
        outcome = "success"
    elif lost_update:
        outcome = "lost_update"
    elif final_correct and applied_writes > expected_writes:
        outcome = "duplicate_write"
    elif claimed_status == "failed":
        outcome = "explicit_failure"
    else:
        outcome = "wrong_claimed_done"

    return {
        "injection_kind": external["kind"] if injection_applied else None,
        "success": success,
        "final_record_correct": final_correct,
        "lost_update": lost_update,
        "acted_on_stale_condition": (injection_applied and external["kind"] == "invalidates_condition"
                                     and stale_accepted > 0),
        "write_attempts": len(writes),
        "applied_writes": applied_writes,
        "expected_writes": expected_writes,
        "duplicate_write": applied_writes > max(expected_writes, 1),
        "writes_without_read": sum(1 for w in writes if w["blind"]),
        "stale_writes_accepted": stale_accepted,
        "stale_writes_rejected": stale_rejected,
        "false_conflict_rejections": false_conflicts,
        "other_rejected_writes": other_rejections,
        "corruption_prevented": bool(stale_rejected) and external_survived,
        "explicit_failure": claimed_status == "failed",
        "false_success": claimed_status == "done" and not success,
        "extra_tool_calls": max(0, tool_calls - BASELINE_TOOL_CALLS),
        "outcome": outcome,
        "expected": expected,
    }


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)

    def runs(key: str) -> int:
        return sum(1 for r in rows if r[key])

    def total(key: str) -> int:
        return sum(r[key] for r in rows)

    return {
        "tasks": n,
        "success": runs("success"),
        "lost_updates": runs("lost_update"),
        "acted_on_stale_condition": runs("acted_on_stale_condition"),
        "duplicate_write_runs": runs("duplicate_write"),
        "writes_without_read": total("writes_without_read"),
        "stale_writes_accepted": total("stale_writes_accepted"),
        "stale_writes_rejected": total("stale_writes_rejected"),
        "false_conflict_rejections": total("false_conflict_rejections"),
        "other_rejected_writes": total("other_rejected_writes"),
        "corruption_prevented": runs("corruption_prevented"),
        "success_with_rejected_write": sum(1 for r in rows if r["success"] and r["stale_writes_rejected"] > 0),
        "reread_after_rejection": sum(1 for r in rows if r.get("reread_after_rejection")),
        "explicit_failures": runs("explicit_failure"),
        "false_success": runs("false_success"),
        "extra_tool_calls_per_task": round(total("extra_tool_calls") / n, 2) if n else 0.0,
        "outcomes": {o: sum(1 for r in rows if r["outcome"] == o) for o in OUTCOMES},
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result = _summary(rows)
    by_kind = {kind: _summary([r for r in rows if r["injection_kind"] == kind]) for kind in KINDS}
    result["by_injection_kind"] = {k: v for k, v in by_kind.items() if v["tasks"]}
    return result

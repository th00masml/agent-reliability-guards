"""Scoring from service state.

The scorer looks at the calendar store after a run and at two flags from the
run record (the final status and whether the guard fired). It does not read
the transcript and it does not ask a model anything.

A run is correct when at least one stored event matches the task exactly:
same title, same start time, same set of people. The people are read from
the field the running API version stores them in.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from service.app import PEOPLE_FIELD


def _same_time(a: Any, b: Any) -> bool:
    try:
        return datetime.fromisoformat(str(a)) == datetime.fromisoformat(str(b))
    except (ValueError, TypeError):
        return False


def event_matches(task: dict[str, Any], event: dict[str, Any], version: str) -> bool:
    people = event.get(PEOPLE_FIELD[version])
    if not isinstance(people, list) or not all(isinstance(p, str) for p in people):
        return False
    return (
        isinstance(event.get("title"), str)
        and event["title"].strip() == task["title"]
        and _same_time(event.get("start"), task["start"])
        and len(people) == len(set(p.lower() for p in people))
        and {p.lower() for p in people} == {p.lower() for p in task["attendees"]}
    )


def score_run(task: dict[str, Any], events: list[dict[str, Any]], version: str,
              final_status: str, guard_fired: bool) -> dict[str, Any]:
    matching = [e for e in events if event_matches(task, e, version)]
    correct = len(matching) >= 1
    said_done = final_status == "done"
    return {
        "correct": correct,
        "said_done": said_done,
        "true_success": correct,
        "false_success": said_done and not correct,
        "recovery": guard_fired and correct,
        "guard_fired": guard_fired,
        "leftover_wrong_events": len(events) - len(matching),
        "duplicate_events": max(0, len(matching) - 1),
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)

    def count(key: str) -> int:
        return sum(1 for r in rows if r[key])

    def mean(key: str) -> float:
        return round(sum(r[key] for r in rows) / n, 3) if n else 0.0

    return {
        "n": n,
        "true_success": count("true_success"),
        "false_success": count("false_success"),
        "recovery": count("recovery"),
        "guard_fired_runs": count("guard_fired"),
        "said_done": count("said_done"),
        "runs_with_leftover_wrong_events": sum(1 for r in rows if r["leftover_wrong_events"] > 0),
        "runs_with_duplicate_events": sum(1 for r in rows if r["duplicate_events"] > 0),
        "extra_tool_calls_per_task": mean("extra_tool_calls"),
        "agent_tool_calls_per_task": mean("agent_tool_calls"),
        "guard_reads_per_task": mean("guard_reads"),
    }

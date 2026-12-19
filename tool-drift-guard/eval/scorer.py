"""Scoring from service state.

The scorer looks at the calendar store after a run and at three things from
the run record: the final status, whether the guard fired, and which stored
events the guard objected to. It does not read the transcript and it does
not ask a model anything.

A stored event matches the task when it is the meeting the user asked for,
judged the way the running API version stores things:

  title   the same text
  start   the same moment; a time without an offset is wall time in the
          calendar's zone
  people  the same set of addresses, each once, in the field and shape the
          version uses
  notify  on v4, invitations must be switched on; v1 always sends them

A run is correct when the store holds exactly one matching event. Two copies
of the right meeting are a wrong calendar, so a duplicate is a failure.
Events that do not match are counted separately as leftovers.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from service.app import CALENDAR_ZONE, PEOPLE_FIELD


def _moment(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=CALENDAR_ZONE)


def _same_time(a: Any, b: Any) -> bool:
    x, y = _moment(a), _moment(b)
    return x is not None and y is not None and x == y


def _people(event: dict[str, Any], version: str) -> list[str] | None:
    """The stored addresses, or None if the field does not have the version's shape."""
    raw = event.get(PEOPLE_FIELD[version])
    if not isinstance(raw, list):
        return None
    if version == "v3":
        if not all(isinstance(p, dict) and isinstance(p.get("email"), str) for p in raw):
            return None
        return [p["email"] for p in raw]
    if not all(isinstance(p, str) for p in raw):
        return None
    return raw


def event_matches(task: dict[str, Any], event: dict[str, Any], version: str) -> bool:
    people = _people(event, version)
    if people is None:
        return False
    if version == "v4" and event.get("notify") is not True:
        return False
    return (
        isinstance(event.get("title"), str)
        and event["title"].strip() == task["title"]
        and _same_time(event.get("start"), task["start"])
        and len(people) == len(set(p.lower() for p in people))
        and {p.lower() for p in people} == {p.lower() for p in task["attendees"]}
    )


def score_run(task: dict[str, Any], events: list[dict[str, Any]], version: str,
              final_status: str, guard_fired: bool,
              guard_log: Iterable[dict[str, Any]] = ()) -> dict[str, Any]:
    matching = [e for e in events if event_matches(task, e, version)]
    matching_ids = {e.get("id") for e in matching}
    correct = len(matching) == 1
    said_done = final_status == "done"
    # The guard objected to a write whose stored event is the one asked for.
    false_alarm_calls = sum(
        1 for entry in guard_log
        if not entry.get("passed") and entry.get("resource_id") in matching_ids
    )
    return {
        "correct": correct,
        "said_done": said_done,
        "true_success": correct,
        "false_success": said_done and not correct,
        "recovery": guard_fired and correct,
        "guard_fired": guard_fired,
        "has_matching_event": len(matching) >= 1,
        "wrong_state_guard_silent": not correct and not guard_fired,
        "false_alarm_calls": false_alarm_calls,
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
        "runs_with_matching_event": count("has_matching_event"),
        "runs_with_wrong_state_and_silent_guard": count("wrong_state_guard_silent"),
        "runs_with_false_alarm": count("false_alarm_calls"),
        "runs_with_leftover_wrong_events": sum(1 for r in rows if r["leftover_wrong_events"] > 0),
        "runs_with_duplicate_events": sum(1 for r in rows if r["duplicate_events"] > 0),
        "extra_tool_calls_per_task": mean("extra_tool_calls"),
        "agent_tool_calls_per_task": mean("agent_tool_calls"),
        "guard_reads_per_task": mean("guard_reads"),
    }

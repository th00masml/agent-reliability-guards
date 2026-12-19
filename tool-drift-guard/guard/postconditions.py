"""Postcondition format.

A mutating tool declares what must be true of the stored resource after the
call returns. Each postcondition has two halves:

  expected(arguments)  what the caller asked for, taken from the tool call
  observed(resource)   what the service actually stored, taken from a read-back

The guard compares the two. Nothing here is told what the service calls its
fields beyond what the frozen tool schema already knows. The people check
works by value: every email address found anywhere in the call arguments must
be found somewhere in the stored record, and nothing else. That keeps the
guard independent of the field name on both sides, and it means the guard has
no correct field name it could leak.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Literal

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

Expected = Callable[[dict[str, Any]], Any]
Observed = Callable[[dict[str, Any]], Any]


@dataclass(frozen=True)
class Postcondition:
    name: str                               # role name shown to the agent
    expected: Expected                      # from the call arguments
    observed: Observed                      # from the read-back resource
    compare: Literal["equal", "set_equal"] = "equal"


@dataclass(frozen=True)
class GuardedTool:
    read_back: Callable[[dict[str, Any]], tuple[str, str] | None]  # result body -> (method, path)
    postconditions: tuple[Postcondition, ...]


def arg(name: str) -> Expected:
    return lambda arguments: arguments.get(name)


def field(name: str) -> Observed:
    return lambda resource: resource.get(name)


def _emails(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, str):
        found.update(m.lower() for m in EMAIL.findall(value))
    elif isinstance(value, dict):
        for item in value.values():
            found |= _emails(item)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            found |= _emails(item)
    return found


def emails_in_args(arguments: dict[str, Any]) -> list[str]:
    return sorted(_emails(arguments))


def emails_in_resource(resource: dict[str, Any]) -> list[str]:
    return sorted(_emails(resource))


def _event_path(result_body: dict[str, Any]) -> tuple[str, str] | None:
    event_id = result_body.get("id") if isinstance(result_body, dict) else None
    return ("GET", f"/events/{event_id}") if event_id else None


GUARDED_TOOLS: dict[str, GuardedTool] = {
    "create_event": GuardedTool(
        read_back=_event_path,
        postconditions=(
            Postcondition("title", expected=arg("title"), observed=field("title")),
            Postcondition("start", expected=arg("start"), observed=field("start")),
            Postcondition(
                "invited_people",
                expected=emails_in_args,
                observed=emails_in_resource,
                compare="set_equal",
            ),
        ),
    ),
}

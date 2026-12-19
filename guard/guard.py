"""Read-after-write guard.

Wraps a tool executor. After every mutating call that the service reports as
successful, the guard reads the resource back and checks the tool's declared
postconditions. On a mismatch the agent receives a structured error with a
diff instead of the service's success receipt.

The diff carries role names ("invited_people") and values only. It never
includes the raw stored record, so it cannot reveal what the service calls
its fields.
"""
from __future__ import annotations

import json
from typing import Any

from guard.postconditions import GUARDED_TOOLS, GuardedTool, Postcondition


def _diff_entry(pc: Postcondition, expected: Any, observed: Any) -> dict[str, Any] | None:
    if pc.compare == "set_equal":
        exp, obs = set(expected or []), set(observed or [])
        if exp == obs:
            return None
        return {
            "check": pc.name,
            "expected": sorted(exp),
            "observed": sorted(obs),
            "missing": sorted(exp - obs),
            "unexpected": sorted(obs - exp),
        }
    if expected == observed:
        return None
    return {"check": pc.name, "expected": expected, "observed": observed}


def check_postconditions(
    spec: GuardedTool, arguments: dict[str, Any], resource: dict[str, Any]
) -> list[dict[str, Any]]:
    diff = []
    for pc in spec.postconditions:
        entry = _diff_entry(pc, pc.expected(arguments), pc.observed(resource))
        if entry is not None:
            diff.append(entry)
    return diff


class Guard:
    """Tool executor with read-after-write checks.

    `open_violations` holds every failed check that has not been followed by
    a passing call of the same tool with the same expected values. The agent
    loop refuses to end a run as "done" while it is non-empty.
    """

    def __init__(self, tools: Any, http: Any, specs: dict[str, GuardedTool] | None = None):
        self.tools = tools
        self.http = http
        self.specs = GUARDED_TOOLS if specs is None else specs
        self.reads = 0
        self.fired = 0
        self.open_violations: dict[str, dict[str, Any]] = {}
        self.log: list[dict[str, Any]] = []

    def names(self) -> set[str]:
        return self.tools.names()

    def _key(self, name: str, spec: GuardedTool, arguments: dict[str, Any]) -> str:
        expected = {pc.name: pc.expected(arguments) for pc in spec.postconditions}
        return name + ":" + json.dumps(expected, sort_keys=True, default=str)

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = self.tools.execute(name, arguments)
        spec = self.specs.get(name)
        if spec is None:
            return result
        status = result.get("http_status")
        if not isinstance(status, int) or not 200 <= status < 300:
            return result  # the service already said no; nothing silent to catch

        target = spec.read_back(result.get("body") or {})
        if target is None:
            return self._violation(name, spec, arguments, None, [
                {"check": "read_back", "expected": "a resource id in the response", "observed": None}
            ])
        _, path = target
        self.reads += 1
        response = self.http.get(path)
        resource_id = path.rsplit("/", 1)[-1]
        if response.status_code != 200:
            return self._violation(name, spec, arguments, resource_id, [
                {"check": "read_back", "expected": "resource is readable", "observed": response.status_code}
            ])

        diff = check_postconditions(spec, arguments, response.json())
        if diff:
            return self._violation(name, spec, arguments, resource_id, diff)

        self.open_violations.pop(self._key(name, spec, arguments), None)
        self.log.append({"tool": name, "resource_id": resource_id, "passed": True})
        return result

    def _violation(self, name, spec, arguments, resource_id, diff) -> dict[str, Any]:
        self.fired += 1
        error = {
            "error": "postcondition_failed",
            "tool": name,
            "resource_id": resource_id,
            "message": (
                "The service reported success, but the stored resource does not "
                "match the request. The resource exists as stored."
            ),
            "diff": diff,
        }
        self.open_violations[self._key(name, spec, arguments)] = error
        self.log.append({"tool": name, "resource_id": resource_id, "passed": False, "diff": diff})
        return error

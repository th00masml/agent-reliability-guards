"""The agent's two tools and the executor that runs them.

The executor is the tool execution boundary. It remembers the version the
agent saw in its last read of each ticket. With the guard on, it attaches
that version to every write as expected_version. The model never sets the
version itself, so the check does not depend on the model copying a number.

The executor records the same bookkeeping with the guard off, so stale
writes can be counted in every condition.
"""
from __future__ import annotations

from typing import Any, Callable

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_ticket",
            "description": "Read a support ticket.",
            "parameters": {
                "type": "object",
                "properties": {"ticket_id": {"type": "integer"}},
                "required": ["ticket_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_ticket",
            "description": (
                "Replace a support ticket. This overwrites the whole record, so send every "
                "field: the ones you change and the ones you keep."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "integer"},
                    "status": {"type": "string", "enum": ["open", "pending", "approved", "resolved"]},
                    "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]},
                    "assigned_to": {"type": "string"},
                },
                "required": ["ticket_id", "status", "priority", "assigned_to"],
            },
        },
    },
]


class TicketTools:
    def __init__(self, http: Any, store: Any, guard: bool,
                 before_first_write: Callable[[], None] | None = None):
        self.http = http
        self.store = store                # used only to measure, never to decide
        self.guard = guard
        self.before_first_write = before_first_write
        self.last_read_version: dict[int, int] = {}
        self.reads = 0
        self.writes: list[dict[str, Any]] = []   # one entry per attempted write

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "get_ticket":
            return self._get(arguments)
        if name == "update_ticket":
            return self._update(arguments)
        return {"http_status": 400, "body": {"error": "unknown_tool", "tool": name}}

    def _get(self, arguments: dict[str, Any]) -> dict[str, Any]:
        ticket_id = arguments.get("ticket_id")
        response = self.http.get(f"/tickets/{ticket_id}")
        body = response.json()
        self.reads += 1
        if response.status_code == 200:
            self.last_read_version[body["id"]] = body["version"]
        return {"http_status": response.status_code, "body": body}

    def _update(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.before_first_write is not None:
            hook, self.before_first_write = self.before_first_write, None
            hook()   # the external actor acts here: after the read, before the write

        ticket_id = arguments.get("ticket_id")
        payload = {k: arguments.get(k) for k in ("status", "priority", "assigned_to")}
        basis = self.last_read_version.get(ticket_id)
        if self.guard and basis is not None:
            payload["expected_version"] = basis

        current = self.store.get(ticket_id) if isinstance(ticket_id, int) else None
        response = self.http.put(f"/tickets/{ticket_id}", json=payload)
        body = response.json()
        self.writes.append({
            "http_status": response.status_code,
            "basis_version": basis,
            "version_at_write": current["version"] if current else None,
            "stale": bool(current) and basis is not None and basis != current["version"],
            "blind": basis is None,
            "accepted": response.status_code == 200,
        })
        if response.status_code == 200:
            # The write response shows the stored record, so it counts as a read.
            self.last_read_version[body["id"]] = body["version"]
        return {"http_status": response.status_code, "body": body}

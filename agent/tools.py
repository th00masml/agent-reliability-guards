"""Tools the agent can call.

The schema below was written against v1 of the calendar API and is never
updated. That is the point of the repo: when the service moves to v2 the
agent keeps sending `attendees`.
"""
from __future__ import annotations

from typing import Any, Protocol

TOOL_SCHEMA_VERSION = "v1"

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "create_event",
            "description": "Create a calendar event and invite people to it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Event title."},
                    "start": {
                        "type": "string",
                        "description": "Start time, ISO 8601, for example 2025-03-14T10:30:00.",
                    },
                    "attendees": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Email addresses of the people to invite.",
                    },
                },
                "required": ["title", "start", "attendees"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_event",
            "description": "Fetch a stored calendar event by id.",
            "parameters": {
                "type": "object",
                "properties": {"event_id": {"type": "string"}},
                "required": ["event_id"],
            },
        },
    },
]

MUTATING_TOOLS = frozenset({"create_event"})


class HttpClient(Protocol):
    def get(self, url: str, **kwargs: Any) -> Any: ...
    def post(self, url: str, **kwargs: Any) -> Any: ...


class ToolResult(dict):
    """A tool result as the agent sees it. Plain dict, JSON serialisable."""


class CalendarTools:
    """Executes tool calls against the calendar service over HTTP.

    Arguments are forwarded as the model wrote them. Nothing here maps or
    renames fields, so whatever the model sends is what the service receives.
    """

    def __init__(self, http: HttpClient):
        self.http = http
        self.calls = 0

    def names(self) -> set[str]:
        return {t["function"]["name"] for t in TOOLS}

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        if name == "create_event":
            response = self.http.post("/events", json=arguments)
        elif name == "get_event":
            response = self.http.get(f"/events/{arguments.get('event_id', '')}")
        else:
            return {"error": "unknown_tool", "tool": name}
        try:
            body = response.json()
        except ValueError:
            body = {"raw": response.text}
        return {"http_status": response.status_code, "body": body}

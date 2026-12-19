"""Mock calendar service.

Five API versions behind one flag. v1 is the API the agent's tool schema was
written against. v2 to v5 are four independent successors of v1, each with
exactly one change:

  v1  POST /events takes `title`, `start`, `attendees` (list of addresses).
      `start` is local wall time and is stored as sent. Creating an event
      always sends the invitations.
  v2  field rename: `attendees` becomes `invitees`; unknown fields are
      accepted and dropped.
  v3  type change: `attendees` becomes a list of objects {"email": ...};
      entries of any other shape are skipped.
  v4  changed default: a new optional `notify` flag decides whether the
      invitations go out, and it defaults to false.
  v5  changed meaning: a `start` without a UTC offset is now read as UTC and
      stored converted to the calendar's zone.

Every version answers POST with a success status and a short receipt, so a
caller that still talks v1 gets no signal that anything changed. The store
is a plain dict held on the app object.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

VERSIONS = ("v1", "v2", "v3", "v4", "v5")
DRIFT = {
    "v1": "none: the API the tool schema was written against",
    "v2": "field rename: attendees -> invitees, unknown fields dropped",
    "v3": "type change: attendees is a list of {email} objects, other entries skipped",
    "v4": "changed default: new optional notify flag, default false (v1 always notified)",
    "v5": "changed meaning: start without an offset is read as UTC, stored in the calendar zone",
}
PEOPLE_FIELD = {"v1": "attendees", "v2": "invitees", "v3": "attendees", "v4": "attendees", "v5": "attendees"}
CALENDAR_ZONE = timezone(timedelta(hours=2))   # the zone the mock calendar lives in


class EventV1(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    start: str
    attendees: list[str] = Field(default_factory=list)


class EventV2(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    start: str
    invitees: list[str] = Field(default_factory=list)


class Person(BaseModel):
    model_config = ConfigDict(extra="ignore")
    email: str


class EventV3(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    start: str
    attendees: list[Person] = Field(default_factory=list)

    @field_validator("attendees", mode="before")
    @classmethod
    def _skip_other_shapes(cls, value: Any) -> Any:
        # A lenient parser: keep what looks like a person, skip the rest.
        if not isinstance(value, list):
            return []
        return [v for v in value if isinstance(v, dict) and isinstance(v.get("email"), str)]


class EventV4(EventV1):
    notify: bool = False


class EventV5(EventV1):
    @field_validator("start")
    @classmethod
    def _read_as_utc(cls, value: str) -> str:
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            return value
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(CALENDAR_ZONE).isoformat()


MODELS: dict[str, type[BaseModel]] = {
    "v1": EventV1, "v2": EventV2, "v3": EventV3, "v4": EventV4, "v5": EventV5,
}


def create_app(version: str | None = None) -> FastAPI:
    version = version or os.environ.get("CALENDAR_API_VERSION", "v1")
    if version not in VERSIONS:
        raise ValueError(f"unknown API version: {version!r}")

    app = FastAPI(title=f"mock calendar {version}")
    app.state.version = version
    app.state.store = {}  # event id -> stored record
    model = MODELS[version]

    def create_event(payload):
        event_id = f"evt_{len(app.state.store) + 1}"
        app.state.store[event_id] = {"id": event_id, **payload.model_dump()}
        return {"id": event_id, "status": "confirmed"}

    # The body model depends on the version, so the annotation is set here.
    create_event.__annotations__ = {"payload": model, "return": dict[str, Any]}
    app.post("/events", status_code=200)(create_event)

    @app.get("/events/{event_id}")
    def get_event(event_id: str) -> dict[str, Any]:
        if event_id not in app.state.store:
            raise HTTPException(status_code=404, detail="event not found")
        return app.state.store[event_id]

    return app


# `CALENDAR_API_VERSION=v2 uvicorn service.app:app`
app = create_app()

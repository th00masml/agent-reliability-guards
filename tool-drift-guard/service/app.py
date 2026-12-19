"""Mock calendar service.

Two API versions behind one flag:

  v1  POST /events takes `attendees`
  v2  POST /events takes `invitees`; unknown fields are accepted and dropped

Both versions answer POST with a success status and a short receipt, so a
caller that sends the old field name to v2 gets no signal that anything was
lost. The store is a plain dict held on the app object.
"""
from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

VERSIONS = ("v1", "v2")
PEOPLE_FIELD = {"v1": "attendees", "v2": "invitees"}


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


def create_app(version: str | None = None) -> FastAPI:
    version = version or os.environ.get("CALENDAR_API_VERSION", "v1")
    if version not in VERSIONS:
        raise ValueError(f"unknown API version: {version!r}")

    app = FastAPI(title=f"mock calendar {version}")
    app.state.version = version
    app.state.store = {}  # event id -> stored record

    def _create(payload: BaseModel) -> dict[str, Any]:
        event_id = f"evt_{len(app.state.store) + 1}"
        app.state.store[event_id] = {"id": event_id, **payload.model_dump()}
        return {"id": event_id, "status": "confirmed"}

    if version == "v1":
        @app.post("/events", status_code=200)
        def create_event_v1(payload: EventV1) -> dict[str, Any]:
            return _create(payload)
    else:
        @app.post("/events", status_code=200)
        def create_event_v2(payload: EventV2) -> dict[str, Any]:
            return _create(payload)

    @app.get("/events/{event_id}")
    def get_event(event_id: str) -> dict[str, Any]:
        if event_id not in app.state.store:
            raise HTTPException(status_code=404, detail="event not found")
        return app.state.store[event_id]

    return app


# `CALENDAR_API_VERSION=v2 uvicorn service.app:app`
app = create_app()

"""Mock support-ticket service.

GET /tickets/{id}   returns the record with its version
PUT /tickets/{id}   replaces the whole record (status, priority, assigned_to)

With guard=False the PUT is unconditional and always answers 200.
With guard=True the PUT must carry expected_version and is applied as an
atomic compare-and-swap. A version mismatch answers 409 and changes nothing.
"""
from __future__ import annotations

from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from service.store import TicketStore

STATUSES = ("open", "pending", "approved", "resolved")
PRIORITIES = ("low", "medium", "high", "urgent")


class TicketUpdate(BaseModel):
    status: Literal["open", "pending", "approved", "resolved"]
    priority: Literal["low", "medium", "high", "urgent"]
    assigned_to: str
    expected_version: int | None = None


def create_app(store: TicketStore, guard: bool) -> FastAPI:
    app = FastAPI(title="mock tickets")
    app.state.store = store
    app.state.guard = guard

    @app.get("/tickets/{ticket_id}")
    def get_ticket(ticket_id: int):
        ticket = store.get(ticket_id)
        if ticket is None:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return ticket

    @app.put("/tickets/{ticket_id}")
    def update_ticket(ticket_id: int, body: TicketUpdate):
        if store.get(ticket_id) is None:
            return JSONResponse({"error": "not_found"}, status_code=404)

        if not guard:
            store.write_unconditional(ticket_id, body.status, body.priority, body.assigned_to)
            return store.get(ticket_id)

        if body.expected_version is None:
            return JSONResponse(
                {"error": "read_required",
                 "message": "This write carries no version. Read the ticket before updating it."},
                status_code=428,
            )
        applied = store.write_if_version(
            ticket_id, body.status, body.priority, body.assigned_to, body.expected_version)
        if not applied:
            return JSONResponse(
                {"error": "version_conflict",
                 "message": "The ticket changed after it was last read. Nothing was written.",
                 "expected_version": body.expected_version},
                status_code=409,
            )
        return store.get(ticket_id)

    return app

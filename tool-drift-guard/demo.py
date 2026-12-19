"""See the failure and the guard in a few seconds, with no model.

    python demo.py

A model is not needed to see the mechanism. The agent's part is one tool call
written against the old schema, so this script sends that call itself: once
straight to the service and once through the guard, for every API version.
The verdict on the stored event comes from the same scorer the evaluation uses.
"""
from __future__ import annotations

import json
import warnings

# Newer Starlette releases warn about their own test client on import. Not this script's news.
warnings.filterwarnings("ignore", message=".*starlette.testclient.*")

from fastapi.testclient import TestClient

from agent.tools import CalendarTools
from eval.scorer import event_matches
from guard.guard import Guard
from service.app import DRIFT, VERSIONS, create_app

TASK = {
    "title": "Hiring sync",
    "start": "2025-05-05T09:30:00",
    "attendees": ["ines.moreau@example.org", "oskar.lind@example.org"],
}


def one(version: str, guarded: bool) -> tuple[dict, dict | None]:
    """Send the old-schema call. Return what the caller gets back and what is stored."""
    app = create_app(version)
    with TestClient(app) as http:
        tools = CalendarTools(http)
        executor = Guard(tools, http) if guarded else tools
        answer = executor.execute("create_event", dict(TASK))
        stored = next(iter(app.state.store.values()), None)
    return answer, stored


def main() -> None:
    print("The call, written against the old schema:")
    print("  create_event(" + json.dumps(TASK) + ")\n")
    for version in VERSIONS:
        plain, stored = one(version, guarded=False)
        guarded, _ = one(version, guarded=True)
        right = stored is not None and event_matches(TASK, stored, version)
        fired = guarded.get("error") == "postcondition_failed"
        print(f"{version}: {DRIFT[version]}")
        print(f"  service answers   HTTP {plain.get('http_status')}")
        print(f"  service stores    {json.dumps(stored)}")
        print(f"  stored event is   {'what was asked for' if right else 'WRONG'}")
        if fired:
            checks = ", ".join(str(d.get("check")) for d in guarded["diff"])
            print(f"  guard             fires, failed checks: {checks}")
        else:
            print("  guard             stays silent")
        if right and not fired:
            verdict = "nothing to catch"
        elif right and fired:
            verdict = "false alarm"
        elif fired:
            verdict = "silent failure, reported by the guard"
        else:
            verdict = "silent failure, MISSED by the guard"
        print(f"  => {verdict}\n")


if __name__ == "__main__":
    main()

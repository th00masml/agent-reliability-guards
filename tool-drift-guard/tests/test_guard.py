import json

from fastapi.testclient import TestClient

from agent.loop import run_agent
from agent.tools import CalendarTools
from guard.guard import Guard
from service.app import create_app

PEOPLE = ["a@example.org", "b@example.org"]
ARGS = {"title": "Budget review", "start": "2025-03-14T10:30:00", "attendees": PEOPLE}


def guarded(version):
    app = create_app(version)
    http = TestClient(app)
    return app, Guard(CalendarTools(http), http)


def test_passes_on_v1():
    _, guard = guarded("v1")
    result = guard.execute("create_event", ARGS)
    assert result["http_status"] == 200
    assert guard.fired == 0 and guard.reads == 1 and not guard.open_violations


def test_fires_on_v2_with_the_old_field():
    _, guard = guarded("v2")
    result = guard.execute("create_event", ARGS)
    assert result["error"] == "postcondition_failed"
    assert result["resource_id"] == "evt_1"
    assert result["diff"] == [{
        "check": "invited_people",
        "expected": sorted(PEOPLE),
        "observed": [],
        "missing": sorted(PEOPLE),
        "unexpected": [],
    }]
    assert guard.fired == 1 and guard.open_violations


def test_error_never_names_the_correct_field():
    _, guard = guarded("v2")
    result = guard.execute("create_event", ARGS)
    assert "invitees" not in json.dumps(result).lower()
    assert "invitee" not in json.dumps(guard.log).lower()


def test_retry_with_the_new_field_passes_and_clears_the_violation():
    _, guard = guarded("v2")
    guard.execute("create_event", ARGS)
    retry = {"title": ARGS["title"], "start": ARGS["start"], "invitees": PEOPLE}
    assert guard.execute("create_event", retry)["http_status"] == 200
    assert not guard.open_violations


def test_an_unrelated_passing_call_does_not_clear_the_violation():
    _, guard = guarded("v2")
    guard.execute("create_event", ARGS)
    other = {"title": "Something else", "start": ARGS["start"], "invitees": ["z@example.org"]}
    assert guard.execute("create_event", other)["http_status"] == 200
    assert guard.open_violations


def test_partial_loss_is_reported_as_missing():
    app, guard = guarded("v1")
    # Plant a service fault: drop one person after the write.
    original = app.state.store
    class Lossy(dict):
        def __setitem__(self, key, value):
            value = {**value, "attendees": value["attendees"][:1]}
            super().__setitem__(key, value)
    app.state.store = Lossy(original)
    result = guard.execute("create_event", ARGS)
    assert result["diff"][0]["missing"] == ["b@example.org"]


def test_read_only_tools_are_not_checked():
    _, guard = guarded("v1")
    guard.execute("create_event", ARGS)
    reads = guard.reads
    assert guard.execute("get_event", {"event_id": "evt_1"})["http_status"] == 200
    assert guard.reads == reads


def test_rejected_writes_pass_through_unchanged():
    _, guard = guarded("v2")
    result = guard.execute("create_event", {"title": "no start"})
    assert result["http_status"] == 422
    assert guard.fired == 0 and guard.reads == 0


class ScriptedLLM:
    """Replays a fixed list of assistant messages."""

    def __init__(self, script):
        self.script = list(script)

    def chat(self, messages, tools):
        return self.script.pop(0) if len(self.script) > 1 else self.script[0]


def call(name, arguments):
    return {"content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
    ]}


DONE = {"content": '{"status": "done", "summary": "scheduled"}'}


def test_run_cannot_end_done_while_a_postcondition_fails():
    """An agent that insists on done is recorded as failed."""
    _, guard = guarded("v2")
    outcome = run_agent(ScriptedLLM([call("create_event", ARGS), DONE]), guard, "schedule it")
    assert outcome["claimed"]["status"] == "done"
    assert outcome["final"]["status"] == "failed"
    assert outcome["done_blocked"] >= 1


def test_same_agent_without_guard_reports_done():
    """The unguarded baseline: the false success goes through."""
    app = create_app("v2")
    tools = CalendarTools(TestClient(app))
    outcome = run_agent(ScriptedLLM([call("create_event", ARGS), DONE]), tools, "schedule it")
    assert outcome["final"]["status"] == "done"
    assert app.state.store["evt_1"]["invitees"] == []


def test_done_is_accepted_after_recovery():
    _, guard = guarded("v2")
    retry = {"title": ARGS["title"], "start": ARGS["start"], "invitees": PEOPLE}
    script = [call("create_event", ARGS), call("get_event", {"event_id": "evt_1"}),
              call("create_event", retry), DONE]
    outcome = run_agent(ScriptedLLM(script), guard, "schedule it")
    assert outcome["final"]["status"] == "done"
    assert outcome["tool_calls"] == 3


# The other three successors of v1, each sent the unchanged v1 call.
def test_fires_on_v3_because_the_people_are_gone():
    _, guard = guarded("v3")
    result = guard.execute("create_event", ARGS)
    assert [d["check"] for d in result["diff"]] == ["invited_people"]
    assert result["diff"][0]["missing"] == sorted(PEOPLE)


def test_passes_on_v3_when_people_are_sent_as_objects():
    _, guard = guarded("v3")
    result = guard.execute("create_event", {**ARGS, "attendees": [{"email": p} for p in PEOPLE]})
    assert result["http_status"] == 200 and guard.fired == 0


def test_stays_silent_on_v4_although_nobody_is_notified():
    """A changed default touches nothing the caller stated, so no check can see it."""
    app, guard = guarded("v4")
    result = guard.execute("create_event", ARGS)
    assert result["http_status"] == 200 and guard.fired == 0
    assert app.state.store["evt_1"]["notify"] is False


def test_fires_on_v5_because_the_stored_start_moved():
    _, guard = guarded("v5")
    result = guard.execute("create_event", ARGS)
    assert result["diff"] == [{
        "check": "start",
        "expected": "2025-03-14T10:30:00",
        "observed": "2025-03-14T12:30:00+02:00",
    }]

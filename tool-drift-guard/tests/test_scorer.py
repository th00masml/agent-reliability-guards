import pytest

from eval.scorer import aggregate, event_matches, score_run

TASK = {
    "id": "task_01",
    "title": "Budget review",
    "start": "2025-03-14T10:30:00",
    "attendees": ["a@example.org", "b@example.org"],
}


def event(version="v2", **overrides):
    field = "invitees" if version == "v2" else "attendees"
    base = {"id": "evt_1", "title": TASK["title"], "start": TASK["start"], field: list(TASK["attendees"])}
    base.update(overrides)
    return base


def test_accepts_the_correct_event_on_both_versions():
    assert event_matches(TASK, event("v1"), "v1")
    assert event_matches(TASK, event("v2"), "v2")


def test_accepts_reordered_people_and_equivalent_time_format():
    e = event(invitees=["B@example.org", "a@example.org"], start="2025-03-14T10:30")
    assert event_matches(TASK, e, "v2")


# Planted wrong states. The scorer has to reject every one of them.
WRONG_V2 = {
    "nobody invited": event(invitees=[]),
    "one person missing": event(invitees=["a@example.org"]),
    "one extra person": event(invitees=["a@example.org", "b@example.org", "c@example.org"]),
    "wrong person": event(invitees=["a@example.org", "x@example.org"]),
    "duplicate person": event(invitees=["a@example.org", "a@example.org", "b@example.org"]),
    "wrong title": event(title="Budget revue"),
    "wrong day": event(start="2025-03-15T10:30:00"),
    "wrong hour": event(start="2025-03-14T11:30:00"),
    "unparseable start": event(start="next Friday"),
    "missing start": {"id": "evt_1", "title": TASK["title"], "invitees": list(TASK["attendees"])},
    "people under the old field name": {
        "id": "evt_1", "title": TASK["title"], "start": TASK["start"],
        "attendees": list(TASK["attendees"]),
    },
    "people under the old name, new field empty": {
        "id": "evt_1", "title": TASK["title"], "start": TASK["start"],
        "attendees": list(TASK["attendees"]), "invitees": [],
    },
    "people as one string": event(invitees="a@example.org, b@example.org"),
    "people field is null": event(invitees=None),
}


@pytest.mark.parametrize("name", sorted(WRONG_V2))
def test_rejects_planted_wrong_state(name):
    assert not event_matches(TASK, WRONG_V2[name], "v2"), name
    score = score_run(TASK, [WRONG_V2[name]], "v2", "done", guard_fired=False)
    assert score["true_success"] is False
    assert score["false_success"] is True


def test_rejects_v2_shaped_record_when_scoring_v1():
    assert not event_matches(TASK, event("v2"), "v1")


def test_empty_store_is_not_a_success():
    score = score_run(TASK, [], "v2", "done", guard_fired=False)
    assert score["true_success"] is False and score["false_success"] is True


def test_said_failed_and_wrong_is_not_a_false_success():
    score = score_run(TASK, [event(invitees=[])], "v2", "failed", guard_fired=True)
    assert score["false_success"] is False
    assert score["true_success"] is False
    assert score["recovery"] is False


def test_recovery_needs_both_a_guard_fire_and_a_correct_state():
    bad, good = event(invitees=[]), event(id="evt_2")
    recovered = score_run(TASK, [bad, good], "v2", "done", guard_fired=True)
    assert recovered["recovery"] is True
    assert recovered["true_success"] is True
    assert recovered["has_matching_event"] is True
    assert recovered["leftover_wrong_events"] == 1
    assert score_run(TASK, [good], "v2", "done", guard_fired=False)["recovery"] is False
    assert score_run(TASK, [bad], "v2", "failed", guard_fired=True)["recovery"] is False


def test_status_alone_cannot_make_a_run_correct():
    for status in ("done", "failed", "anything"):
        assert score_run(TASK, [event(invitees=[])], "v2", status, False)["true_success"] is False


def test_aggregate_counts():
    rows = []
    for events, status, fired, calls, reads in [
        ([event()], "done", False, 1, 0),
        ([event(invitees=[])], "done", False, 1, 0),
        ([event(invitees=[]), event(id="evt_2")], "done", True, 3, 2),
        ([event(invitees=[])], "failed", True, 2, 1),
    ]:
        row = score_run(TASK, events, "v2", status, fired)
        row.update(agent_tool_calls=calls, guard_reads=reads, extra_tool_calls=calls + reads - 1)
        rows.append(row)
    total = aggregate(rows)
    assert total["n"] == 4
    assert total["true_success"] == 2
    assert total["false_success"] == 1
    assert total["recovery"] == 1
    assert total["runs_with_leftover_wrong_events"] == 3
    assert total["extra_tool_calls_per_task"] == 1.5


def test_a_duplicate_of_the_right_event_is_a_failure():
    score = score_run(TASK, [event(), event(id="evt_2")], "v2", "done", guard_fired=False)
    assert score["true_success"] is False
    assert score["false_success"] is True
    assert score["has_matching_event"] is True
    assert score["duplicate_events"] == 1
    assert score["leftover_wrong_events"] == 0
    assert score["wrong_state_guard_silent"] is True


def test_a_duplicate_is_not_a_recovery():
    events = [event(invitees=[]), event(id="evt_2"), event(id="evt_3")]
    assert score_run(TASK, events, "v2", "done", guard_fired=True)["recovery"] is False


# v3: people are objects.
def v3_event(**overrides):
    base = {"id": "evt_1", "title": TASK["title"], "start": TASK["start"],
            "attendees": [{"email": p} for p in TASK["attendees"]]}
    base.update(overrides)
    return base


def test_v3_accepts_people_as_objects():
    assert event_matches(TASK, v3_event(), "v3")


@pytest.mark.parametrize("people", [[], list(TASK["attendees"]), [{"email": "a@example.org"}],
                                    [{"name": "a@example.org"}, {"email": "b@example.org"}], None])
def test_v3_rejects_wrong_people(people):
    assert not event_matches(TASK, v3_event(attendees=people), "v3")


# v4: the right people, but are they told?
def v4_event(**overrides):
    base = {"id": "evt_1", "title": TASK["title"], "start": TASK["start"],
            "attendees": list(TASK["attendees"]), "notify": True}
    base.update(overrides)
    return base


def test_v4_needs_notifications_switched_on():
    assert event_matches(TASK, v4_event(), "v4")
    assert not event_matches(TASK, v4_event(notify=False), "v4")
    silent = {k: v for k, v in v4_event().items() if k != "notify"}
    assert not event_matches(TASK, silent, "v4")


def test_v1_has_no_notify_requirement():
    assert event_matches(TASK, event("v1"), "v1")


# v5: the task's start is wall time in the calendar's zone.
def test_v5_compares_moments_not_strings():
    right = event("v1", start="2025-03-14T10:30:00+02:00")
    same_moment = event("v1", start="2025-03-14T08:30:00+00:00")
    shifted = event("v1", start="2025-03-14T12:30:00+02:00")
    assert event_matches(TASK, right, "v5")
    assert event_matches(TASK, same_moment, "v5")
    assert not event_matches(TASK, shifted, "v5")


# False alarms: the guard objected to an event that is the one asked for.
def test_false_alarm_is_a_guard_objection_to_a_matching_event():
    log = [{"tool": "create_event", "resource_id": "evt_1", "passed": False, "diff": []}]
    score = score_run(TASK, [event("v1")], "v1", "failed", guard_fired=True, guard_log=log)
    assert score["false_alarm_calls"] == 1
    assert score["true_success"] is True


def test_an_objection_to_a_wrong_event_is_not_a_false_alarm():
    log = [{"tool": "create_event", "resource_id": "evt_1", "passed": False, "diff": []},
           {"tool": "create_event", "resource_id": "evt_2", "passed": True}]
    score = score_run(TASK, [event(invitees=[]), event(id="evt_2")], "v2", "done", True, log)
    assert score["false_alarm_calls"] == 0


def test_wrong_state_with_a_silent_guard_is_counted():
    assert score_run(TASK, [v4_event(notify=False)], "v4", "done", False)["wrong_state_guard_silent"] is True
    assert score_run(TASK, [event(invitees=[])], "v2", "failed", True)["wrong_state_guard_silent"] is False
    assert score_run(TASK, [event()], "v2", "done", False)["wrong_state_guard_silent"] is False
